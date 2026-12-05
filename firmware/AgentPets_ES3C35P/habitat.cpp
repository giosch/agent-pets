#include "management_link.h"
#include "build_info.h"
#include "pet_usb.h"
#if !ARDUINO_USB_MODE
#include <tusb.h>
#endif
#include <Arduino.h>
#include <Preferences.h>
#include <math.h>
#include <esp_sleep.h>
#include <esp_timer.h>
#include <driver/rtc_io.h>
#include <driver/gpio.h>
#include "power_policy.h"
#include "action_window.h"
#include "battery_level.h"
#include "boot_gesture.h"
#include "LGFX_ES3C35P.hpp"
#include "habitat.h"
#include "device_art.h"
#include "animation_timing.h"
#include "demo_viewer.h"
#include "button_audio.h"
#include "bluetooth_link.h"
#include "link_status.h"

static LGFX lcd;
static LGFX_Sprite canvas(&lcd), backdrop(&lcd), panelCanvas(&lcd);
static Preferences preferences;
static bool batteryInstalled = false;
static uint16_t batteryMv = 0;
static uint16_t batteryFullMv = BATTERY_FULL_DEFAULT;
static const char* batteryFullNotice = "";
static uint32_t lastBatteryRead = 0;
static bool batteryUsbActive = false;
static bool usbBusActive() {
#if !ARDUINO_USB_MODE
  return tud_mounted() && !tud_suspended();
#else
  return bool(PetSerial); // Hardware-CDC fallback: an open host connection only.
#endif
}
static bool powerMenu = false;
static bool redrawRequested = true;
static bool displayFrameReady = false;
static int settingsPage = 0; // 0 habitat, 1 audio, 2 Bluetooth, 3 display, 4 battery
static SemaphoreHandle_t inputSignal;
static volatile uint32_t touchInterrupts;
static uint32_t touchReads;

static void ARDUINO_ISR_ATTR signalInput() {
  BaseType_t wake = pdFALSE;
  xSemaphoreGiveFromISR(inputSignal, &wake);
  if (wake) portYIELD_FROM_ISR();
}
static void ARDUINO_ISR_ATTR signalTouch() {
  touchInterrupts = touchInterrupts + 1;
  signalInput();
}
void habitatSignal() { if (inputSignal) xSemaphoreGive(inputSignal); }
void habitatWait(uint32_t ms) {
  if (inputSignal) xSemaphoreTake(inputSignal, pdMS_TO_TICKS(ms));
  else delay(min(ms, uint32_t(20)));
}

static bool readBattery(bool force = false)
{
  if (!batteryInstalled || (!force && lastBatteryRead && millis()-lastBatteryRead<15000)) return false;
  static bool configured = false;
  if (!configured) { analogSetPinAttenuation(8,ADC_11db); configured=true; }
  uint32_t total=0;
  for(int i=0;i<24;++i) total+=analogReadMilliVolts(8);
  uint16_t sample=(total*2+12)/24;
  lastBatteryRead=millis();
  if (sample < 2500 || sample > 4400) return false;
  uint16_t previous = batteryMv;
  batteryMv=sample;
  if (!powerMenu && settingsPage == 4 && batteryReadingChanged(previous,batteryMv,batteryFullMv)) redrawRequested = true;
  bluetoothBattery(batteryLevel(batteryMv,batteryFullMv));
  return true;
}

static bool saveBatteryFullReference(uint16_t full)
{
  if (!batteryFullReferenceValid(full)) return false;
  if (preferences.putUShort("batfull",full)!=2 || preferences.getUShort("batfull",0)!=full) return false;
  batteryFullMv=full;
  if (batteryInstalled && batteryMv) bluetoothBattery(batteryLevel(batteryMv,batteryFullMv));
  redrawRequested=true;
  return true;
}

bool habitatBatteryInstalled(bool installed)
{
  // Reset the reference BEFORE committing removal or fitting a new pack.
  // A power loss can discard calibration, but cannot enroll a new pack with
  // the previous pack's full reference. Both native and Web settings use this.
  if ((!installed || !batteryInstalled) && !saveBatteryFullReference(BATTERY_FULL_DEFAULT)) return false;
  if (preferences.putBool("battery",installed)!=1 || preferences.getBool("battery",!installed)!=installed) return false;
  batteryInstalled=installed;
  if(installed) readBattery(true);
  else { batteryMv=0; bluetoothBattery(-1); }
  redrawRequested = true;
  return true;
}

static bool markBatteryFull()
{
  return batteryInstalled && readBattery(true) && saveBatteryFullReference(batteryMv);
}

void habitatBatteryReport()
{
  readBattery(true);
  if (!batteryMv) {
    PetSerial.printf("{\"event\":\"battery\",\"installed\":%s}\n",batteryInstalled?"true":"false");
    return;
  }
  PetSerial.printf("{\"event\":\"battery\",\"installed\":true,\"mv\":%u,\"percent\":%u,\"full_mv\":%u,\"usb_active\":%s,\"charging\":null}\n",
                batteryMv,unsigned(batteryLevel(batteryMv,batteryFullMv)),batteryFullMv,usbBusActive()?"true":"false");
}

static uint8_t character = 0, scenery = 1;
static uint8_t brightness = 200;
static PowerPolicy powerPolicy;
static uint8_t idleMinutes = 5;
static bool wakeTouchGuard = false;
static String pcActivityToken;
static ActionWindow deepConfirm, forgetConfirm, batteryFullConfirm;
static uint32_t receivedSnapshots = 0, renderedFrames = 0;
static void render();
static void applyPowerBrightness()
{
  uint8_t output = displayFrameReady ? powerPolicy.level(brightness, millis()) : 0;
  if (lcd.getBrightness() != output) lcd.setBrightness(output);
}

void habitatInteraction()
{
  bool wake = powerPolicy.interact(millis());
  if (wake) {
    wakeTouchGuard = true;
    buttonAudioSleep(false);
    redrawRequested = true;
  }
  if (!wake) applyPowerBrightness();
}

bool habitatScreenOff() { return powerPolicy.stage == PowerPolicy::Stage::Off; }

static bool demo = false, connected = false;
static BridgeFreshness bridge;
static uint32_t lastSnapshot = 0;
static bool backendOnline = false, intentionalRest = false, sceneSeen = false;

static bool bridgeActive()
{
  return bridge.active(millis(), usbBusActive(), bluetoothConnected(), petUsbGeneration(), bluetoothGeneration());
}

static LinkState linkState()
{
  return resolveLinkState(giftWebSetup(), intentionalRest, usbBusActive(), bluetoothConnected(),
                         bridgeActive(), backendOnline && bridge.snapshot && millis() - lastSnapshot < 5000);
}

static const char* linkLabel()
{
  return linkStatusLabel(linkState(), bridge.seen, sceneSeen);
}

static const char* transportLabel() { return computerLinkLabel(usbBusActive(), bluetoothConnected()); }

static void bridgeReceived(bool wireless, bool online)
{
  bridge.receive(millis(), usbBusActive(), bluetoothConnected(), petUsbGeneration(), bluetoothGeneration(), wireless, online);
  backendOnline = online;
  if (!online) connected = false;
}
static bool clockKnown = false;
static uint32_t clockSeconds = 0, clockUpdated = 0;
static int totalPets = 0;
static int pressedControl = -1;
static uint32_t pressedUntil = 0;
void habitatPowerReport()
{
  const char* stage = habitatScreenOff() ? "off" : powerPolicy.stage == PowerPolicy::Stage::Dimming ? "dimming" : "eco";
  PetSerial.printf("{\"event\":\"power\",\"state\":\"%s\",\"brightness\":%u,\"output\":%u,\"idle_ms\":%u,\"timeout_ms\":%u,\"warning_ms\":%u,\"cpu_mhz\":%u,\"audio_parked\":%s,\"settings\":%d,\"snapshots\":%u,\"frames\":%u,\"touch_irq\":%u,\"touch_reads\":%u,\"wake_cause\":%d}\n",
    stage,habitatBrightness(),lcd.getBrightness(),millis()-powerPolicy.last,
    powerPolicy.timeout,powerPolicy.warning,getCpuFrequencyMhz(),buttonAudioSleeping()?"true":"false",settingsPage,receivedSnapshots,renderedFrames,touchInterrupts,touchReads,int(esp_sleep_get_wakeup_cause()));
}

static bool adjustingVolume = false, adjustingBrightness = false;
static bool uiVisible = false;
static uint32_t lastUiTouch = 0;
static constexpr uint32_t UI_IDLE_MS = 8000;
static constexpr int PET_TOP = 132; // Ground the pets 30 px lower in the scenery.

static constexpr uint16_t uiColor(uint32_t rgb)
{
  return ((rgb >> 19) << 11) | (((rgb >> 10) & 63) << 5) | ((rgb >> 3) & 31);
}

static constexpr uint16_t UI_INK = uiColor(0x24443B);
static constexpr uint16_t UI_PAPER = uiColor(0xF5F3E8);
static constexpr uint16_t UI_SURFACE = uiColor(0xFFFDF5);
static constexpr uint16_t UI_LINE = uiColor(0xCAD5C4);
static constexpr uint16_t UI_ACCENT = uiColor(0x356A53);
static constexpr uint16_t UI_PRESSED = uiColor(0xDFEAD6);
static constexpr uint16_t UI_SHADOW = uiColor(0xB3BFAF);
static constexpr uint16_t UI_SECONDARY = uiColor(0x648074);

static void drawBattery()
{
  if (settingsPage || demo) return;
  if (!batteryInstalled || batteryMv<2500 || batteryMv>4400) return;
  int x=uiVisible?296:414, y=uiVisible?12:10;
  if(uiVisible) canvas.fillRoundRect(x,y,78,28,9,UI_SURFACE);
  else x-=4;
  uint8_t percent=batteryLevel(batteryMv,batteryFullMv);
  uint16_t ink=uiVisible?(percent<=15?uiColor(0xAD674B):UI_INK):UI_SECONDARY;
  int bx=x+8, by=y+9;
  if (batteryUsbActive) {
    // Small plug to the left of the battery; never assert actual charging.
    canvas.drawRect(x, by+2, 5, 5, ink);
    canvas.drawFastVLine(x+1, by, 2, ink);
    canvas.drawFastVLine(x+3, by, 2, ink);
    canvas.drawFastVLine(x+2, by+7, 3, ink);
  }
  canvas.drawRoundRect(bx,by,19,10,2,ink);
  canvas.fillRect(bx+19,by+3,2,4,ink);
  if(percent) canvas.fillRect(bx+2,by+2,max(1,int(percent)*15/100),6,ink);
  canvas.setFont(&fonts::Font0);canvas.setTextSize(1);canvas.setTextDatum(top_left);canvas.setTextColor(ink);
  canvas.drawString("~"+String(percent)+"%",x+34,y+10);
}

struct Pet {
  String id, activity, attention, moment, phase, lastPose, title, source, progressKind;
  uint32_t order = 0, since = 0, arrived = 0, momentUntil = 0, poseSince = 0;
  uint32_t lastFailure = 0, travelStart = 0, travelUntil = 0;
  double token = -1;
  int helpers = 0, calls = 0, completions = 0, failures = 0;
  int32_t elapsed = -1, progressDone = -1, progressTotal = 0;
  uint32_t elapsedUpdated = 0;
  int fromX = 0, targetX = 0;
};

struct Departure {
  Pet pet;
  uint32_t started = 0;
  bool closed = false;
};

static Pet pets[3], demoPet, resting;
static DemoViewer demoViewer;
static Departure departures[3];
static int petCount = 0;
static String bubblePet;
static uint32_t bubbleUntil = 0, lastAutoBubble = 0;
static bool bubbleAutomatic = false;
static constexpr uint32_t PET_INFO_MS = 8000, ALERT_BUBBLE_MS = 4000, ALERT_COOLDOWN_MS = 30000;

static void showBubble(const Pet& pet, bool automatic)
{
  bubblePet = pet.id;
  bubbleAutomatic = automatic;
  bubbleUntil = millis() + (automatic ? ALERT_BUBBLE_MS : PET_INFO_MS);
  if (automatic) lastAutoBubble = millis();
  PetVoice phrase = pet.attention == "approval" ? PetVoice::Approval
      : pet.attention == "question" ? PetVoice::Question
      : pet.attention == "failure" ? PetVoice::Failure
      : pet.attention == "ready" || pet.activity == "idle" ? PetVoice::Ready : PetVoice::Working;
  if (connected || demo) buttonAudioSpeak(phrase);
}

const char* habitatString(const cJSON* object, const char* field)
{
  const cJSON* value = cJSON_GetObjectItemCaseSensitive(object, field);
  return cJSON_IsString(value) ? value->valuestring : "";
}

static bool integer(const cJSON* value)
{
  return cJSON_IsNumber(value) && value->valuedouble >= 0 &&
         value->valuedouble <= 2147483647 && value->valuedouble == value->valueint;
}

static bool blocking(const String& attention)
{
  return attention == "question" || attention == "approval" || attention == "failure";
}

static int slotX(int slot, int count)
{
  int gap = (432 - count * 128) / (count + 1);
  return 24 + gap + slot * (128 + gap);
}

bool habitatReceive(const cJSON* root, bool wireless)
{
  // Guard every transport before dispatch, including old Bluetooth Finish frames.
  if (giftBusy() || giftTransitioning() || giftWebSetup()) return false;
  if (!strcmp(habitatString(root,"type"),"setup_complete")) return wireless?giftFinish():giftCommand(root);
  if (!strcmp(habitatString(root,"type"),"intentional_rest")) {
    const cJSON* version=cJSON_GetObjectItemCaseSensitive(root,"version");
    if (!integer(version) || version->valueint!=1 || !bridgeActive() || wireless!=bridge.wireless) return false;
    intentionalRest=true; connected=false; bridge.snapshot=false;
    petCount=totalPets=0; pcActivityToken=""; bubbleUntil=0;
    for (auto& departure: departures) departure.started=0;
    redrawRequested=true;
    return true;
  }
  const cJSON* heartbeat = cJSON_GetObjectItemCaseSensitive(root, "hb");
  if (heartbeat) {
    if (intentionalRest) return false;
    const cJSON* clock = cJSON_GetObjectItemCaseSensitive(root, "t");
    if (!cJSON_IsString(heartbeat) || !integer(clock) || clock->valueint >= 86400) return false;
    bool sameStream = bridgeActive() && wireless == bridge.wireless;
    bridgeReceived(wireless, true);
    if (!sameStream || !bridge.snapshot || !pcActivityToken.length() || pcActivityToken != heartbeat->valuestring) {
      bridge.snapshot = false;
      return false; // Ask the companion for a complete scene.
    }
    lastSnapshot = clockUpdated = millis();
    clockKnown = true;
    clockSeconds = clock->valueint;
    return true;
  }
  if (!strcmp(habitatString(root, "type"), "bridge_status")) {
    const cJSON* version = cJSON_GetObjectItemCaseSensitive(root, "version");
    const cJSON* backend = cJSON_GetObjectItemCaseSensitive(root, "backend");
    if (!cJSON_IsNumber(version) || version->valuedouble != 1 || !cJSON_IsBool(backend)) return false;
    bridgeReceived(wireless, cJSON_IsTrue(backend));
    return true;
  }
  const cJSON* sessions = cJSON_GetObjectItemCaseSensitive(root, "sessions");
  const cJSON* version = cJSON_GetObjectItemCaseSensitive(root, "version");
  const cJSON* total = cJSON_GetObjectItemCaseSensitive(root, "total");
  int count = cJSON_GetArraySize(sessions);
  if (!cJSON_IsNumber(version) || version->valuedouble != 1 ||
      strcmp(habitatString(root, "type"), "snapshot") || !cJSON_IsArray(sessions) ||
      count > 3 || !integer(total) || total->valueint < count) return false;
  const cJSON* localTime = cJSON_GetObjectItemCaseSensitive(root, "local_time");
  if (localTime && (!integer(localTime) || localTime->valueint >= 86400)) return false;
  const cJSON* activity = cJSON_GetObjectItemCaseSensitive(root, "activity_token");
  if (activity && (!cJSON_IsString(activity) || strlen(activity->valuestring) > 64)) return false;
  bool changed = count != petCount || total->valueint != totalPets;
  Pet next[3];
  uint32_t now = millis();
  bool mayAnnounce = linkState() == LinkState::Live && wireless == bridge.wireless && !demo && !settingsPage && !powerMenu &&
      (!bubbleUntil || int32_t(bubbleUntil - now) <= 0) &&
      (!lastAutoBubble || now - lastAutoBubble >= ALERT_COOLDOWN_MS);
  int announce = -1;
  for (int i = 0; i < count; ++i) {
    const cJSON* item = cJSON_GetArrayItem(sessions, i);
    const cJSON* order = cJSON_GetObjectItemCaseSensitive(item, "order");
    const cJSON* helpers = cJSON_GetObjectItemCaseSensitive(item, "helpers");
    const cJSON* calls = cJSON_GetObjectItemCaseSensitive(item, "active_calls");
    const cJSON* elapsed = cJSON_GetObjectItemCaseSensitive(item, "elapsed");
    const cJSON* progressDone = cJSON_GetObjectItemCaseSensitive(item, "progress_done");
    const cJSON* progressTotal = cJSON_GetObjectItemCaseSensitive(item, "progress_total");
    String progressKind = habitatString(item, "progress_kind");
    if (elapsed && !integer(elapsed)) return false;
    if ((progressDone || progressTotal) && (!integer(progressDone) || !integer(progressTotal) ||
        progressDone->valueint > progressTotal->valueint ||
        (progressKind != "steps" && progressKind != "tasks"))) return false;
    String id = habitatString(item, "id");
    if (!id.length() || !strlen(habitatString(item, "activity")) ||
        !strlen(habitatString(item, "attention")) || !integer(order) || !integer(helpers) ||
        (calls && !integer(calls))) return false;
    for (int j = 0; j < i; ++j) if (next[j].id == id) return false;
    bool found = false;
    for (int j = 0; j < petCount; ++j) {
      if (pets[j].id == id) { next[i] = pets[j]; found = true; break; }
    }
    Pet& pet = next[i];
    String previousAttention = pet.attention;
    pet.id = id;
    pet.title = String(habitatString(item, "title")).substring(0, 384);
    pet.source = habitatString(item, "source");
    if (!pet.source.length()) pet.source = id.startsWith("claude:") ? "claude" : id.startsWith("codex:") ? "codex" : "";
    pet.activity = habitatString(item, "activity");
    pet.attention = habitatString(item, "attention");
    pet.order = order->valueint;
    if (!pet.title.length()) pet.title = String(pet.source == "claude" ? "Claude Code" : pet.source == "codex" ? "Codex" : "Pet") + " session " + String(pet.order + 1);
    if (mayAnnounce && announce < 0 && blocking(pet.attention) && pet.attention != previousAttention) announce = i;
    changed |= !found;
    if (found) for (int j = 0; j < petCount; ++j) if (pets[j].id == id)
      changed |= pets[j].activity != pet.activity || pets[j].attention != pet.attention ||
                 pets[j].title != pet.title || pets[j].helpers != helpers->valueint ||
                 pets[j].calls != (calls ? calls->valueint : 0) ||
                 pets[j].progressDone != (progressDone ? progressDone->valueint : -1);
    pet.helpers = helpers->valueint;
    pet.calls = calls ? calls->valueint : 0;
    pet.elapsed = elapsed ? elapsed->valueint : -1;
    pet.elapsedUpdated = now;
    pet.progressDone = progressDone ? progressDone->valueint : -1;
    pet.progressTotal = progressTotal ? progressTotal->valueint : 0;
    pet.progressKind = progressKind;
    String phase = pet.activity + "/" + pet.attention;
    if (phase != pet.phase) { pet.phase = phase; pet.since = now; }
    if (!found || pet.targetX != slotX(i, count)) {
      pet.fromX = found ? pet.targetX : slotX(i, count) - 48;
      pet.targetX = slotX(i, count);
      pet.travelStart = now;
      pet.travelUntil = now + (!found && petCount == 0 ? 1500 : 650);
    }
    if (!found) pet.arrived = now;
    const cJSON* token = cJSON_GetObjectItemCaseSensitive(item, "moment_token");
    String moment = habitatString(item, "moment");
    if (cJSON_IsNumber(token) && token->valuedouble != pet.token && moment.length()) {
      changed = true;
      pet.token = token->valuedouble;
      pet.moment = moment;
      pet.momentUntil = now + 1450;
      if (moment == "completed") ++pet.completions;
      if (moment == "setback") {
        pet.failures = now - pet.lastFailure < 30000 ? pet.failures + 1 : 1;
        pet.lastFailure = now;
      }
    }
    if (blocking(pet.attention) || (pet.moment == "completed" && pet.attention != "ready")) pet.moment = "";
    if (pet.attention != "none") pet.travelUntil = 0;
  }
  for (int j = 0; j < petCount; ++j) {
    bool retained = false;
    for (int i = 0; i < count; ++i) if (next[i].id == pets[j].id) retained = true;
    if (!retained) {
      departures[j].pet = pets[j];
      departures[j].started = now;
      departures[j].closed = total->valueint < totalPets;
    }
  }
  for (int i = 0; i < count; ++i) pets[i] = next[i];
  petCount = count;
  totalPets = total->valueint;
  intentionalRest = false; // Only a fully validated fresh snapshot resumes the pet.
  connected = true;
  bridgeReceived(wireless, true);
  bridge.snapshot = true;
  sceneSeen = true;
  lastSnapshot = now;
  ++receivedSnapshots;
  if (localTime) { clockKnown = true; clockSeconds = localTime->valueint; clockUpdated = now; }
  if (activity && pcActivityToken.length()) changed = pcActivityToken != activity->valuestring;
  pcActivityToken = activity ? activity->valuestring : "";
  if (changed) habitatInteraction();
  if (announce >= 0) showBubble(pets[announce], true);
  return true;
}

static uint16_t hsl(float hue, float saturation, float lightness)
{
  float chroma = (1 - fabsf(2 * lightness - 1)) * saturation;
  float x = chroma * (1 - fabsf(fmodf(hue / 60, 2) - 1));
  float r = 0, g = 0, b = 0, m = lightness - chroma / 2;
  switch (int(hue / 60) % 6) {
    case 0: r = chroma; g = x; break;
    case 1: r = x; g = chroma; break;
    case 2: g = chroma; b = x; break;
    case 3: g = x; b = chroma; break;
    case 4: r = x; b = chroma; break;
    case 5: r = chroma; b = x; break;
  }
  return canvas.color565(roundf((r + m) * 255), roundf((g + m) * 255), roundf((b + m) * 255));
}

static void palette(uint32_t order, uint16_t colors[3])
{
  const DeviceCharacter& art = artCharacters[character];
  if (art.palettes) { memcpy(colors, art.colors[order % art.palettes], 6); return; }
  const int initial[] = {16, 168, 271, 43, 218, 326};
  float hue = order < 6 ? initial[order] : fmodf(order * 137.508, 360);
  colors[0] = hsl(hue, .67, .66);
  colors[1] = hsl(hue, .41, .43);
  colors[2] = hsl(hue, .80, .84);
}

static int drawRle(LGFX_Sprite& target, uint32_t offset, int width, int height,
                    int x, int y, int size, const uint16_t colors[3], int outputHeight = 0,
                    const uint16_t* backdropPalette = nullptr)
{
  int position = 0;
  int renderedHeight = outputHeight ? outputHeight : height * size / width;
  int firstVisibleY = y + renderedHeight;
  while (position < width * height) {
    uint16_t color;
    if (backdropPalette) color = backdropPalette[artData[offset++]];
    else {
      color = artData[offset] | uint16_t(artData[offset + 1]) << 8;
      offset += 2;
    }
    int count = artData[offset++];
    if (color == 0xF81F) { position += count; continue; }
    if (colors && color >= 0xF81C && color <= 0xF81E) color = colors[0xF81E - color];
    while (count > 0) {
      int column = position % width, row = position / width;
      int run = min(count, width - column);
      int left = column * size / width, right = (column + run) * size / width;
      int top = row * renderedHeight / height, bottom = (row + 1) * renderedHeight / height;
      firstVisibleY = min(firstVisibleY, y + top);
      target.fillRect(x + left, y + top, right - left, bottom - top, color);
      position += run;
      count -= run;
    }
  }
  return firstVisibleY;
}

static const DeviceAnimation& animation(const String& pose)
{
  for (const auto& art : artAnimations) if (art.character == character && pose == art.pose) return art;
  for (const auto& art : artAnimations)
    if (art.character == character && strcmp(art.pose, "idle") == 0) return art;
  return artAnimations[0];
}

static uint16_t demoAnimationCount()
{
  uint16_t count = 0;
  for (const auto& art : artAnimations) if (art.character == character) ++count;
  return count;
}

static const DeviceAnimation& demoAnimation()
{
  uint16_t index = 0;
  for (const auto& art : artAnimations) {
    if (art.character == character && index++ == demoViewer.index) return art;
  }
  return animation("idle");
}

static bool changeDemo(const char* action)
{
  uint32_t now = millis();
  if (!strcmp(action, "status")) return true;
  if (!strcmp(action, "start")) { demo = true; demoViewer.begin(now); }
  else if (!strcmp(action, "stop")) demo = false;
  else if (!demo) return false;
  else if (!strcmp(action, "previous")) demoViewer.step(-1, demoAnimationCount(), now);
  else if (!strcmp(action, "next")) demoViewer.step(1, demoAnimationCount(), now);
  else if (!strcmp(action, "replay")) demoViewer.step(0, demoAnimationCount(), now);
  else return false;
  habitatInteraction();
  settingsPage = 0; uiVisible = true; bubbleUntil = 0; lastUiTouch = now;
  redrawRequested = true;
  return true;
}

bool habitatDemo(const char* action)
{
  if (!changeDemo(action)) return false;
  const DeviceAnimation& art = demoAnimation();
  PetSerial.printf("{\"event\":\"demo\",\"enabled\":%s,\"index\":%u,\"count\":%u,\"pose\":\"%s\",\"label\":\"%s\"}\n",
                   demo ? "true" : "false", demoViewer.index, demoAnimationCount(), art.pose, demoMeaning(art.pose));
  return true;
}

static int drawPet(Pet& pet, const String& pose, int x, int y, int size, uint32_t elapsed)
{
  const DeviceAnimation& art = animation(pose);
  int frame = animationFrameIndex(elapsed, art.period, art.intro,
                                 artFrameTimes + art.first, art.count);
  uint16_t colors[3];
  palette(pet.order, colors);
  return drawRle(canvas, artFrames[art.first + frame], 128, 128, x, y, size, colors);
}

static String poseFor(Pet& pet, uint32_t now)
{
  if (!connected && !demo) return "offline";
  if (blocking(pet.attention)) return pet.attention;
  if (pet.moment.length() && int32_t(pet.momentUntil - now) > 0) {
    if (pet.moment == "completed" && pet.completions % 2 == 0) return "eureka";
    if (pet.moment == "setback" && pet.failures >= 2) return "overheated";
    return pet.moment == "forked" ? pet.activity : pet.moment;
  }
  if (pet.attention == "ready") return "ready";
  if (pet.travelUntil && int32_t(pet.travelUntil - now) > 0)
    return now - pet.arrived < 1500 ? "wake" : "walking";
  if (pet.calls > 1) return "parallel";
  uint32_t elapsed = now - pet.since;
  if (pet.activity == "idle" && elapsed >= 12000 && elapsed % 12000 < 3200) {
    const char* play[] = {"coffee", "groove", "hat"};
    return play[(elapsed / 12000 - 1 + pet.order) % 3];
  }
  if (pet.activity == "working" && elapsed >= 10000)
    return (elapsed / 10000) % 2 ? "thinking" : "pushing";
  return pet.activity;
}

static int petScreenX(const Pet& pet, uint32_t now)
{
  if (int32_t(pet.travelUntil - now) > 0) {
    float progress = min(1.0f, (now - pet.travelStart) / 650.0f);
    return pet.fromX + (pet.targetX - pet.fromX) * progress;
  }
  return pet.targetX;
}

static const char* petWords(const Pet& pet)
{
  if (!connected && !demo) return "I'm waiting for the connection.";
  if (pet.attention == "approval") return "I need your approval.";
  if (pet.attention == "question") return "I have a question for you.";
  if (pet.attention == "failure") return "Something needs your attention.";
  if (pet.attention == "ready") return "I'm ready when you are.";
  if (pet.calls > 1) return "I'm working on several things.";
  if (pet.activity == "editing") return "I'm editing files.";
  if (pet.activity == "inspecting") return "I'm looking through the details.";
  if (pet.activity == "executing") return "I'm running a command.";
  if (pet.activity == "building") return "I'm building the project.";
  if (pet.activity == "transferring") return "I'm moving files.";
  if (pet.activity == "researching") return "I'm researching.";
  if (pet.activity == "coordinating") return "I'm working with my helpers.";
  if (pet.activity == "external") return "I'm using a connected tool.";
  if (pet.activity == "idle") return "I'm taking a little break.";
  return "I'm working on it.";
}

static String fitBubbleText(String text, int width)
{
  text.replace("\n", " ");
  text.replace("\r", " ");
  if (canvas.textWidth(text) <= width) return text;
  while (text.length() && canvas.textWidth(text + "...") > width) {
    int cut = text.length() - 1;
    while (cut > 0 && (uint8_t(text[cut]) & 0xC0) == 0x80) --cut;
    text.remove(cut);
  }
  return text + "...";
}

struct BubbleLayout {
  String lines[3];
  int count = 0, titleHeight = 12, statusHeight = 10;
  float titleScale = .75f, statusScale = .625f;
  const lgfx::IFont* titleFont = &fonts::Font2;
};

static bool wrapBubbleLines(String text, int width, String lines[3], int& count)
{
  text.replace("\n", " "); text.replace("\r", " "); text.trim();
  count = 0;
  while (text.length() && count < 3) {
    if (canvas.textWidth(text) <= width) { lines[count++] = text; return true; }
    // Leave the last line intact so the fallback can mark truncation honestly.
    if (count == 2) { lines[count++] = text; return false; }
    int split = text.length();
    while (split > 0 && canvas.textWidth(text.substring(0, split)) > width) {
      --split;
      while (split > 0 && (uint8_t(text[split]) & 0xC0) == 0x80) --split;
    }
    if (!split) return false;
    int space = text.lastIndexOf(' ', split);
    if (space > 0) split = space;
    lines[count++] = text.substring(0, split);
    text = text.substring(split); text.trim();
  }
  return !text.length();
}

static BubbleLayout fitBubbleLayout(const String& title, const String& words, int width, int height)
{
  // Reserve 14 px side margins, 8 px vertical margins, a 10 px source label,
  // and 3 px gaps. Choose the largest title, then the largest status that fits.
  const int available = height - 16 - 10 - 6;
  BubbleLayout best;
  for (int goal = 32; goal >= 12; --goal) {
    BubbleLayout candidate;
    candidate.titleFont = goal >= 20 ? static_cast<const lgfx::IFont*>(&fonts::Font4) : &fonts::Font2;
    canvas.setFont(candidate.titleFont); canvas.setTextSize(1);
    candidate.titleScale = float(goal) / canvas.fontHeight();
    canvas.setTextSize(candidate.titleScale);
    candidate.titleHeight = canvas.fontHeight();
    bool complete = wrapBubbleLines(title, width, candidate.lines, candidate.count);
    if (complete && candidate.count == 2) {
      // Balance two title lines instead of leaving a lone short word below.
      int bestDifference = INT32_MAX;
      for (int split = title.indexOf(' '); split >= 0; split = title.indexOf(' ', split + 1)) {
        String first = title.substring(0, split), second = title.substring(split + 1);
        first.trim(); second.trim();
        int firstWidth = canvas.textWidth(first), secondWidth = canvas.textWidth(second);
        int difference = abs(firstWidth - secondWidth);
        if (first.length() && second.length() && firstWidth <= width && secondWidth <= width && difference < bestDifference) {
          candidate.lines[0] = first; candidate.lines[1] = second; bestDifference = difference;
        }
      }
    }
    int titleSpace = candidate.count * candidate.titleHeight + max(0, candidate.count - 1) * 2;
    if (!complete || !candidate.count) continue;
    for (int statusGoal = 20; statusGoal >= 14; --statusGoal) {
      canvas.setFont(&fonts::Font2); canvas.setTextSize(1);
      candidate.statusScale = float(statusGoal) / canvas.fontHeight();
      canvas.setTextSize(candidate.statusScale);
      candidate.statusHeight = canvas.fontHeight();
      if (titleSpace + candidate.statusHeight <= available && canvas.textWidth(words) <= width)
        return candidate;
    }
  }
  canvas.setFont(best.titleFont); canvas.setTextSize(best.titleScale);
  wrapBubbleLines(title, width, best.lines, best.count);
  if (best.count) best.lines[best.count - 1] = fitBubbleText(best.lines[best.count - 1], width);
  return best;
}

static String elapsedLabel(uint32_t seconds)
{
  if (seconds < 60) return String(seconds) + "s";
  if (seconds < 3600) return String(seconds / 60) + "m";
  if (seconds < 86400) return String(seconds / 3600) + "h " + String(seconds / 60 % 60) + "m";
  return String(seconds / 86400) + "d";
}

static String petDetails(const Pet& pet, uint32_t now)
{
  if (!connected && !demo) return lastSnapshot ? "Last update " + elapsedLabel((now - lastSnapshot) / 1000) : "No live updates";
  String details;
  if (pet.progressTotal > 0) details = String(pet.progressDone) + "/" + String(pet.progressTotal) + " " + pet.progressKind + " / ";
  details += String(pet.calls) + (pet.calls == 1 ? " tool" : " tools");
  if (pet.helpers) details += " / " + String(pet.helpers) + (pet.helpers == 1 ? " helper" : " helpers");
  if (pet.elapsed >= 0) details += " / " + elapsedLabel(uint32_t(pet.elapsed) + (now - pet.elapsedUpdated) / 1000);
  return details;
}

static void drawInfoBubble(int center, const String& label, const String& title,
                           const String& words, const String& details, uint16_t marker)
{
  int left = constrain(center - 176, 8, 120), top = uiVisible ? 44 : 32, width = 352, height = 126 - top;
  int tail = constrain(center, left + 22, left + width - 22);
  canvas.fillRoundRect(left, top + 3, width, height, 12, UI_SHADOW);
  canvas.fillTriangle(tail - 7, top + height - 1, tail + 7, top + height - 1, tail, top + height + 9, UI_LINE);
  canvas.fillRoundRect(left, top, width, height, 12, UI_SURFACE);
  canvas.drawRoundRect(left, top, width, height, 12, UI_LINE);
  canvas.fillTriangle(tail - 5, top + height - 2, tail + 5, top + height - 2, tail, top + height + 6, UI_SURFACE);
  canvas.fillCircle(left + 16, top + 13, 4, marker);
  canvas.setTextDatum(top_left);
  canvas.setFont(&fonts::Font0); canvas.setTextSize(1.25f);
  canvas.setTextColor(UI_SECONDARY);
  canvas.drawString(label, left + 27, top + 8);
  int statsWidth = width - 41 - canvas.textWidth(label) - 10;
  float statsScale = 1.25f;
  while (statsScale > 1.0f && canvas.textWidth(details) > statsWidth) {
    statsScale -= .125f; canvas.setTextSize(statsScale);
  }
  canvas.setTextDatum(top_right);
  canvas.drawString(fitBubbleText(details, statsWidth), left + width - 14, top + 8);
  canvas.setTextDatum(top_left);
  static String cachedTitle, cachedWords;
  static int cachedHeight = -1;
  static BubbleLayout layout;
  if (cachedTitle != title || cachedWords != words || cachedHeight != height) {
    layout = fitBubbleLayout(title, words, width - 28, height);
    cachedTitle = title; cachedWords = words; cachedHeight = height;
  }
  canvas.setFont(layout.titleFont); canvas.setTextSize(layout.titleScale);
  canvas.setTextColor(UI_INK);
  int textY = top + 21;
  for (int i = 0; i < layout.count; ++i) {
    canvas.drawString(layout.lines[i], left + 14, textY);
    textY += layout.titleHeight + 2;
  }
  canvas.setFont(&fonts::Font2); canvas.setTextSize(layout.statusScale);
  canvas.setTextColor(UI_ACCENT);
  canvas.drawString(fitBubbleText(words, width - 28), left + 14, top + height - 8 - layout.statusHeight);
  // Bubble scaling must not leak into the controls or the next frame.
  canvas.setTextSize(1); canvas.setFont(&fonts::Font2);
}

static void drawPetBubble(uint32_t now)
{
  if (settingsPage || !bubblePet.length() || int32_t(bubbleUntil - now) <= 0) return;
  if (bubblePet == "@connection") {
    String title, words;
    switch (linkState()) {
      case LinkState::Live: title = "All connected"; words = "Your pets are up to date."; break;
      case LinkState::WebSetup: title = "Web setup"; words = "Open pets.giosch.com on your computer."; break;
      case LinkState::Resting: title = linkLabel(); words = "Send a prompt in Codex or Claude to resume."; break;
      case LinkState::PcOffline: title = linkLabel(); words = "Reconnect Bluetooth or plug in USB."; break;
      case LinkState::CompanionOffline: title = linkLabel(); words = "Send a prompt; if it persists, open Connections."; break;
      default: title = linkLabel(); words = "If this persists, open Connections on your computer."; break;
    }
    String transport = transportLabel();
    if (linkState() == LinkState::Live) transport += " / live via " + String(bridge.wireless ? bluetoothTransport() : "USB");
    drawInfoBubble(176, "CONNECTION", title, words, transport, UI_ACCENT);
    return;
  }
  Pet* visible = demo ? &demoPet : pets;
  int count = demo ? 1 : petCount;
  const Pet* selected = nullptr;
  for (int i = 0; i < count; ++i) if (visible[i].id == bubblePet) selected = &visible[i];
  if (!selected || (bubbleAutomatic && (!connected || !blocking(selected->attention)))) return;
  const Pet& pet = *selected;
  uint16_t colors[3]; palette(pet.order, colors);
  String label = pet.source == "claude" ? "CLAUDE" : pet.source == "codex" ? "CODEX" : "DEMO";
  drawInfoBubble(petScreenX(pet, now) + 64, label, pet.title, petWords(pet), petDetails(pet, now), colors[0]);
}

bool habitatConnectionInfo()
{
  habitatInteraction();
  if (settingsPage) return false;
  if (bubblePet == "@connection" && int32_t(bubbleUntil - millis()) > 0) bubbleUntil = 0;
  else { bubblePet = "@connection"; bubbleUntil = millis() + PET_INFO_MS; bubbleAutomatic = false; }
  return true;
}

void habitatConnectionReport()
{
  PetSerial.printf("{\"event\":\"connection\",\"state\":%d,\"status\":\"%s\",\"transport\":\"%s\",\"usb\":%s,\"bluetooth\":%s,\"bridge_active\":%s,\"intentional_rest\":%s,\"offline_pose\":%s}\n",
                   int(linkState()), linkLabel(), transportLabel(), usbBusActive()?"true":"false",
                   bluetoothConnected()?"true":"false", bridgeActive()?"true":"false",
                   intentionalRest?"true":"false", linkState()!=LinkState::Live && !demo?"true":"false");
}

bool habitatInspect(int index)
{
  habitatInteraction();
  if (settingsPage || demo || index < 0 || index >= petCount) return false;
  Pet& pet = pets[index];
  if (bubblePet == pet.id && int32_t(bubbleUntil - millis()) > 0 && !bubbleAutomatic) bubbleUntil = 0;
  else showBubble(pet, false);
  return true;
}

static bool inspectAt(int x, int y, uint32_t now)
{
  if (y < PET_TOP - 8 || y >= PET_TOP + 128) return false;
  Pet* visible = pets;
  int count = petCount;
  for (int i = 0; i < count; ++i) {
    int left = petScreenX(visible[i], now);
    if (x >= left - 6 && x < left + 134) return habitatInspect(i);
  }
  return false;
}

static void loadBackdrop()
{
  const DeviceBackdrop& art = artBackdrops[scenery];
  drawRle(backdrop, art.offset, 480, 280, 0, 0, 480, nullptr, 320, art.palette);
}

static void drawAmbientStatus(int extra)
{
  auto background = canvas.readPixelRGB(20, 20);
  LinkState state = linkState();
  // Rest is healthy, but its connection symbol must still reflect the actual links.
  if (state == LinkState::Resting)
    state = usbBusActive() || bluetoothConnected() ? LinkState::Live : LinkState::PcOffline;
  bool live = state == LinkState::Live && !demo;
  bool pcOffline = state == LinkState::PcOffline && !demo;
  uint8_t red = live ? 64 : pcOffline ? 138 : 204;
  uint8_t green = live ? 151 : pcOffline ? 154 : 137;
  uint8_t blue = live ? 120 : pcOffline ? 145 : 83;
  uint16_t ink = canvas.color565((background.r + red) / 2,
                                (background.g + green) / 2,
                                (background.b + blue) / 2);
  canvas.drawCircle(20, 20, 5, ink);
  if (demo) canvas.fillTriangle(18, 17, 18, 23, 23, 20, ink);
  else if (live) canvas.fillCircle(20, 20, 2, ink);
  else if (state == LinkState::PcOffline) canvas.drawLine(17, 23, 23, 17, ink);
  else if (state == LinkState::CompanionOffline) {
    canvas.drawLine(18, 18, 18, 22, ink);
    canvas.drawLine(22, 18, 22, 22, ink);
  } else canvas.drawRect(18, 18, 5, 5, ink);
  if (extra) {
    canvas.setFont(&fonts::Font0);
    canvas.setTextDatum(middle_left);
    canvas.setTextColor(ink);
    canvas.drawString("+" + String(extra), 32, 20);
  }
}

static void drawControl(int index, int x, int width, const char* label, const char* value, bool selected)
{
  bool pressed = pressedControl == index && int32_t(pressedUntil - millis()) > 0;
  int y = pressed ? 273 : 271;
  canvas.fillRoundRect(x, 274, width, 40, 10, UI_SHADOW);
  uint16_t fill = selected ? UI_ACCENT : pressed ? UI_PRESSED : UI_SURFACE;
  uint16_t ink = selected ? UI_SURFACE : UI_INK;
  canvas.fillRoundRect(x, y, width, 40, 10, fill);
  canvas.drawRoundRect(x, y, width, 40, 10, selected ? UI_ACCENT : UI_LINE);
  canvas.setTextDatum(top_left);
  canvas.setFont(&fonts::Font0);
  canvas.setTextColor(selected ? UI_PRESSED : UI_SECONDARY);
  canvas.drawString(label, x + 12, y + 6);
  canvas.setFont(&fonts::Font2);
  canvas.setTextColor(ink);
  canvas.drawString(value, x + 12, y + 17);
  int arrowX = x + width - 15;
  canvas.drawLine(arrowX - 3, y + 20, arrowX, y + 23, ink);
  canvas.drawLine(arrowX, y + 23, arrowX - 3, y + 26, ink);
}

static void drawSettingsControl()
{
  bool pressed = pressedControl == 3 && int32_t(pressedUntil - millis()) > 0;
  canvas.fillRoundRect(430, 11, 42, 42, 12, UI_SHADOW);
  canvas.fillRoundRect(430, 8, 42, 42, 12, pressed ? UI_PRESSED : UI_SURFACE);
  canvas.drawRoundRect(430, 8, 42, 42, 12, UI_LINE);
  for (int i = 0; i < 8; ++i) {
    float angle = i * PI / 4;
    canvas.fillCircle(451 + cosf(angle) * 11, 29 + sinf(angle) * 11, 3, UI_INK);
  }
  canvas.fillCircle(451, 29, 11, UI_INK);
  canvas.fillCircle(451, 29, 5, UI_SURFACE);
}

static void settingsButton(int x, int y, int width, const String& label, bool primary = true)
{
  canvas.fillRoundRect(x, y + 3, width, 38, 10, UI_SHADOW);
  canvas.fillRoundRect(x, y, width, 38, 10, primary ? UI_ACCENT : UI_SURFACE);
  canvas.drawRoundRect(x, y, width, 38, 10, primary ? UI_ACCENT : UI_LINE);
  canvas.setFont(&fonts::Font2);
  canvas.setTextDatum(middle_center);
  canvas.setTextColor(primary ? UI_SURFACE : UI_INK);
  canvas.drawString(label, x + width / 2, y + 19);
}

uint8_t habitatBrightness()
{
  return (uint16_t(brightness) * 100 + 127) / 255;
}

void habitatSetBrightness(int percent, bool save)
{
  uint8_t next = (constrain(percent, 1, 100) * 255 + 50) / 100;
  if (brightness != next) redrawRequested = true;
  brightness = next;
  applyPowerBrightness();
  if (save) preferences.putUChar("brightness", brightness);
}

void habitatSettings(int page)
{
  habitatInteraction();
  deepConfirm.cancel();
  forgetConfirm.cancel();
  batteryFullConfirm.cancel();
  settingsPage = constrain(page, 0, 4);
  redrawRequested = true;
  uiVisible = true;
  lastUiTouch = millis();
}

static void drawSettings()
{
  canvas.fillScreen(UI_PAPER);
  canvas.fillRect(140, 66, 328, 242, UI_SURFACE);
  canvas.drawFastHLine(16, 60, 448, UI_LINE);
  canvas.setTextDatum(top_left);
  canvas.setFont(&fonts::Font4);
  canvas.setTextColor(UI_INK);
  canvas.drawString("Settings", 22, 19);
  settingsButton(150, 12, 130, giftWebSetup()?"Use this pet":"Web setup", false);
  canvas.fillRoundRect(424, 12, 42, 38, 10, UI_SURFACE);
  canvas.drawLine(439, 25, 451, 37, UI_INK);
  canvas.drawLine(451, 25, 439, 37, UI_INK);
  settingsButton(292, 12, 118, demo ? "End demo" : "Try demo", false);
  settingsButton(14, 82, 112, "Audio", settingsPage == 1);
  settingsButton(14, 134, 112, "Bluetooth", settingsPage == 2);
  settingsButton(14, 186, 112, "Display", settingsPage == 3);
  settingsButton(14, 238, 112, "Battery", settingsPage == 4);
  canvas.setTextDatum(top_left);
  canvas.setFont(&fonts::Font0);
  canvas.setTextColor(UI_SECONDARY);
  canvas.drawString("AGENT PETS", 22, 292);
  canvas.setFont(&fonts::Font2);
  if (settingsPage == 1) {
    canvas.drawString("Sounds and voice", 162, 82);
    canvas.setTextColor(UI_INK);
    canvas.drawString("Mute", 162, 118);
    bool quiet = buttonAudioMuted();
    canvas.fillRoundRect(386, 114, 48, 24, 12, quiet ? UI_ACCENT : UI_LINE);
    canvas.fillCircle(quiet ? 422 : 398, 126, 9, UI_SURFACE);
    canvas.drawString("Voice", 162, 158);
    bool speaking = buttonAudioVoiceEnabled();
    canvas.fillRoundRect(386, 154, 48, 24, 12, speaking ? UI_ACCENT : UI_LINE);
    canvas.fillCircle(speaking ? 422 : 398, 166, 9, UI_SURFACE);
    canvas.drawString("Volume", 162, 194);
    canvas.setTextDatum(top_right);
    canvas.drawString(String(buttonAudioVolume()) + "%", 438, 194);
    canvas.fillRoundRect(172, 230, 256, 6, 3, UI_LINE);
    int thumb = 172 + buttonAudioVolume() * 256 / 100;
    canvas.fillRoundRect(172, 230, max(6, thumb - 172), 6, 3, UI_ACCENT);
    canvas.fillCircle(thumb, 233, 11, UI_SHADOW);
    canvas.fillCircle(thumb, 231, 10, UI_SURFACE);
    canvas.drawCircle(thumb, 231, 10, UI_ACCENT);
    settingsButton(162, 258, 276, buttonAudioReady() ? (speaking ? "Test voice" : "Test sound") : "Audio unavailable");
  } else if (settingsPage == 3) {
    canvas.drawString("Screen and power", 162, 82);
    canvas.setTextColor(UI_INK);
    canvas.drawString("Brightness", 162, 114);
    canvas.setTextDatum(top_right);
    canvas.drawString(String(habitatBrightness()) + "%", 438, 114);
    canvas.fillRoundRect(172, 150, 256, 6, 3, UI_LINE);
    int thumb = 172 + (habitatBrightness() - 1) * 256 / 99;
    canvas.fillRoundRect(172, 150, max(6, thumb - 172), 6, 3, UI_ACCENT);
    canvas.fillCircle(thumb, 153, 11, UI_SHADOW);
    canvas.fillCircle(thumb, 151, 10, UI_SURFACE);
    canvas.drawCircle(thumb, 151, 10, UI_ACCENT);
    settingsButton(162, 190, 276, idleMinutes ? "Screen off: " + String(idleMinutes) + " min" : "Screen off: never", false);
    bool confirming = deepConfirm.secondsLeft(esp_timer_get_time()) != 0;
    settingsButton(162, 248, 276, confirming ? "Tap again to sleep" : "Deep sleep", false);
    canvas.setTextDatum(top_left); canvas.setFont(&fonts::Font0);
    canvas.setTextColor(UI_SECONDARY);
    canvas.drawString(confirming ? "Only the BOOT button wakes deep sleep." : "Eco mode / tap to change idle timeout", 162, 292);
  } else if (settingsPage == 4) {
    canvas.drawString("Battery",162,82);
    canvas.setTextColor(UI_INK);canvas.drawString("Installed",162,118);
    canvas.fillRoundRect(386,114,48,24,12,batteryInstalled?UI_ACCENT:UI_LINE);
    canvas.fillCircle(batteryInstalled?422:398,126,9,UI_SURFACE);
    if(batteryInstalled && batteryMv) {
      canvas.drawString("About "+String(batteryLevel(batteryMv,batteryFullMv))+"%",162,164);
      char volts[12];snprintf(volts,sizeof(volts),"%u.%02u V",batteryMv/1000,batteryMv%1000/10);
      canvas.drawString(volts,162,195);
    } else if (batteryInstalled) canvas.drawString("Waiting for a reading",162,164);
    canvas.setFont(&fonts::Font0);canvas.setTextColor(UI_SECONDARY);
    if (batteryInstalled) canvas.drawString(batteryUsbActive ? "USB data active / charge state unknown" : "No active USB data / charge state unknown",162,222);
    if (batteryInstalled) {
      bool confirming=batteryFullConfirm.secondsLeft(esp_timer_get_time())!=0;
      settingsButton(162,248,276,confirming?"Tap if fully charged":"Mark full",false);
      canvas.setFont(&fonts::Font0); canvas.setTextDatum(top_left); canvas.setTextColor(UI_SECONDARY);
      canvas.drawString(*batteryFullNotice?batteryFullNotice:"Only mark full after charging fully.",162,292);
    } else {
      canvas.drawString("Enable when a battery is fitted.",162,240);
      canvas.drawString("Turn off after removing it to reset.",162,256);
      canvas.drawString("Charge is estimated from voltage.",162,280);
    }
  } else {
    canvas.setTextColor(UI_INK);
    canvas.drawString(bluetoothName(), 162, 82);
    canvas.setTextColor(UI_SECONDARY);
    unsigned seconds = bluetoothPairSeconds();
    String status = seconds ? "Ready to pair - " + String(seconds) + "s"
                    : bluetoothConnected() ? "Bluetooth connected"
                    : bluetoothBonded() ? "Paired / not connected" : "No paired computer";
    canvas.drawString(status, 162, 113);
    canvas.setFont(&fonts::Font0); canvas.drawString(linkLabel(), 162, 136);
    settingsButton(162, 154, 276, seconds ? "Cancel pairing" : "Pair computer");
    bool confirming = forgetConfirm.secondsLeft(esp_timer_get_time()) != 0;
    settingsButton(162, 260, 276, giftWebSetup()?"Use this pet":"Web setup", false);
    settingsButton(162, 206, 276, confirming ? "Tap again to forget" : "Forget paired computers", false);
  }
}

cJSON* habitatWebSettings()
{
  cJSON* result=cJSON_CreateObject();
  cJSON_AddNumberToObject(result,"brightness",habitatBrightness());
  cJSON_AddNumberToObject(result,"volume",buttonAudioVolume());
  cJSON_AddBoolToObject(result,"muted",buttonAudioMuted());
  cJSON_AddBoolToObject(result,"voice",buttonAudioVoiceEnabled());
  cJSON_AddNumberToObject(result,"idle_minutes",idleMinutes);
  cJSON_AddBoolToObject(result,"battery_installed",batteryInstalled);
  cJSON_AddNumberToObject(result,"battery_mv",batteryMv);
  cJSON_AddNumberToObject(result,"battery_full_mv",batteryFullMv);
  cJSON_AddBoolToObject(result,"battery_usb_active",usbBusActive());
  cJSON_AddNullToObject(result,"battery_charging");
  cJSON_AddNumberToObject(result,"character",character);
  cJSON_AddNumberToObject(result,"scenery",scenery);
  cJSON* characters=cJSON_AddArrayToObject(result,"characters");
  for (const auto& entry: artCharacters) cJSON_AddItemToArray(characters,cJSON_CreateString(entry.name));
  cJSON* backdrops=cJSON_AddArrayToObject(result,"sceneries");
  for (const auto& entry: artBackdrops) cJSON_AddItemToArray(backdrops,cJSON_CreateString(entry.name));
  return result;
}

bool habitatWebSetting(const cJSON* root)
{
  // One persistent field per request: validate, commit/read back, then apply.
  if (!giftWebSetup() || giftBusy() || giftTransitioning()) return false;
  const char* field=habitatString(root,"field");
  const cJSON* value=cJSON_GetObjectItemCaseSensitive(root,"value");
  bool boolean=cJSON_IsBool(value), numeric=integer(value);
  bool flag=cJSON_IsTrue(value), saved=false;
  int number=numeric?value->valueint:-1;
  if (!strcmp(field,"brightness") && number>=1 && number<=100) {
    uint8_t raw=(number*255+50)/100;
    saved=preferences.putUChar("brightness",raw)==1 && preferences.getUChar("brightness",0)==raw;
    if(saved) habitatSetBrightness(number,false);
  } else if (!strcmp(field,"volume") && number>=0 && number<=100) {
    saved=preferences.putUChar("volume",number)==1 && preferences.getUChar("volume",255)==number;
    if(saved) buttonAudioSetVolume(number);
  } else if (!strcmp(field,"muted") && boolean) {
    saved=preferences.putBool("muted",flag)==1 && preferences.getBool("muted",!flag)==flag;
    if(saved) buttonAudioMute(flag);
  } else if (!strcmp(field,"voice") && boolean) {
    saved=preferences.putBool("voice",flag)==1 && preferences.getBool("voice",!flag)==flag;
    if(saved) buttonAudioVoice(flag);
  } else if (!strcmp(field,"battery_installed") && boolean) {
    saved=habitatBatteryInstalled(flag);
  } else if (!strcmp(field,"battery_full_mv") && number>=4050 && number<=4300 && batteryInstalled) {
    // Explicit user-confirmed full point, checked against a fresh valid sample.
    saved=readBattery(true) && abs(int(batteryMv)-number)<=30 && saveBatteryFullReference(number);
  } else if (!strcmp(field,"idle_minutes") && (number==0 || number==1 || number==5 || number==15 || number==30)) {
    saved=preferences.putUChar("idlemins",number)==1 && preferences.getUChar("idlemins",255)==number;
    if(saved) { idleMinutes=number; powerPolicy.timeout=uint32_t(number)*60000; }
  } else if (!strcmp(field,"character") && number>=0 && number<int(sizeof(artCharacters)/sizeof(artCharacters[0]))) {
    saved=preferences.putUChar("character",number)==1 && preferences.getUChar("character",255)==number;
    if(saved) character=number;
  } else if (!strcmp(field,"scenery") && number>=0 && number<int(sizeof(artBackdrops)/sizeof(artBackdrops[0]))) {
    saved=preferences.putUChar("scenery",number)==1 && preferences.getUChar("scenery",255)==number;
    if(saved) { scenery=number; loadBackdrop(); }
  }
  if(saved) { habitatInteraction(); redrawRequested=true; }
  return saved;
}

void habitatPowerMenu(bool visible)
{
  deepConfirm.cancel();
  forgetConfirm.cancel();
  batteryFullConfirm.cancel();
  habitatInteraction(); powerMenu=visible; bubbleUntil=0; redrawRequested=true;
  buttonAudioPlay();
}

static void drawPowerMenu()
{
  canvas.fillScreen(UI_PAPER);
  canvas.drawCircle(240,76,19,UI_ACCENT);
  canvas.drawCircle(240,76,18,UI_ACCENT);
  canvas.fillRect(234,54,13,10,UI_PAPER);
  canvas.fillRect(238,52,4,25,UI_ACCENT);
  canvas.setFont(&fonts::Font4);canvas.setTextDatum(middle_center);canvas.setTextColor(UI_INK);
  canvas.drawString("Power",240,122);
  settingsButton(112,162,256,"Deep sleep");
  settingsButton(112,216,256,"Cancel",false);
  canvas.setFont(&fonts::Font0);canvas.setTextDatum(middle_center);canvas.setTextColor(UI_SECONDARY);
  canvas.drawString("Press BOOT to wake after deep sleep.",240,284);
  canvas.setTextDatum(top_left);
}

static void drawHabitat(uint32_t now)
{
  backdrop.pushSprite(&canvas, 0, 0);
  if (demo) {
    const DeviceAnimation& art = demoAnimation();
    // Draw the selected asset directly: live activity, attention and idle
    // variations must not substitute a different pose in the viewer.
    drawPet(demoPet, art.pose, slotX(0, 1), PET_TOP, 128, now - demoViewer.started);
    canvas.fillRoundRect(12, 12, 214, 52, 10, UI_SURFACE);
    canvas.setTextColor(UI_INK); canvas.setTextDatum(top_left);
    canvas.setFont(&fonts::Font2); canvas.drawString("Animation demo", 24, 19);
    canvas.setTextColor(UI_SECONDARY); canvas.setFont(&fonts::Font0);
    canvas.drawString(artCharacters[character].name, 24, 43);
    settingsButton(DemoLayout::exit.x, DemoLayout::exit.y, DemoLayout::exit.width, "End demo", false);
    canvas.setTextDatum(middle_center); canvas.setTextColor(UI_INK);
    canvas.setFont(&fonts::Font4);
    canvas.drawString(demoMeaning(art.pose), 240, 88);
    canvas.setFont(&fonts::Font2); canvas.setTextColor(UI_SECONDARY);
    canvas.drawString(String(demoViewer.index + 1) + " / " + String(demoAnimationCount()), 240, 115);
    canvas.fillRect(0, 263, 480, 57, UI_PAPER);
    canvas.drawFastHLine(0, 263, 480, UI_LINE);
    settingsButton(DemoLayout::previous.x, DemoLayout::previous.y, DemoLayout::previous.width, "Previous", false);
    settingsButton(DemoLayout::replay.x, DemoLayout::replay.y, DemoLayout::replay.width, "Replay", false);
    settingsButton(DemoLayout::next.x, DemoLayout::next.y, DemoLayout::next.width, "Next");
    return;
  }
  int count = petCount;
  Pet* visible = pets;
  if (!count) { count = 1; visible = &resting; resting.targetX = slotX(0, 1); }
  canvas.setFont(&fonts::Font2);
  for (int i = 0; i < count; ++i) {
    Pet& pet = visible[i];
    String pose = poseFor(pet, now);
    if (pose != pet.lastPose) { pet.lastPose = pose; pet.poseSince = now; }
    int x = petScreenX(pet, now);
    int petTop = drawPet(pet, pose, x, PET_TOP, 128, now - pet.poseSince);
    if (pet.moment == "forked" && int32_t(pet.momentUntil - now) > 0 && !blocking(pet.attention)) {
      float progress = 1 - (pet.momentUntil - now) / 1450.0f;
      drawPet(pet, pose, x + 48 * progress, PET_TOP - 24 * progress, 84, now - pet.poseSince);
    }
    if (pet.helpers > 0 && (demo || connected)) {
      drawPet(pet, "helper", x + 88, PET_TOP + 88, 40, now - pet.poseSince);
      if (pet.helpers > 1) {
        canvas.setTextDatum(bottom_right);
        canvas.setTextColor(0x3268);
        canvas.drawString(String(pet.helpers), x + 124, PET_TOP + 133);
      }
    }
    if (pet.attention != "none" && (demo || connected)) {
      uint32_t icon = icon_ready;
      if (pet.attention == "approval") icon = icon_approval;
      if (pet.attention == "question") icon = icon_question;
      if (pet.attention == "failure") icon = icon_failure;
      // Keep every signal above the visible sprite, including taller characters.
      int badgeY = petTop - 34;
      canvas.fillRoundRect(x + 51, badgeY, 26, 26, 5, pet.attention == "ready" ? 0xDF7A : 0xFF99);
      canvas.drawRoundRect(x + 51, badgeY, 26, 26, 5, 0x3268);
      drawRle(canvas, icon, 16, 16, x + 56, badgeY + 5, 16, nullptr);
    }
  }
  for (auto& departure : departures) {
    uint32_t age = now - departure.started;
    uint32_t duration = departure.closed ? 3000 : 650;
    if (departure.started && age < duration && !demo)
      drawPet(departure.pet, departure.closed ? "departing" : "walking",
              departure.pet.targetX + (departure.closed ? 0 : age * 80 / 650), PET_TOP, 128, age);
  }
  int extra = max(0, totalPets - petCount);
  if (uiVisible) {
    canvas.setTextDatum(top_left);
    canvas.setTextColor(UI_INK);
    canvas.fillRoundRect(12, 15, 186, 28, 12, UI_SHADOW);
    canvas.fillRoundRect(12, 12, 186, 28, 12, UI_SURFACE);
    uint16_t statusColor = (connected || intentionalRest) && !demo ? UI_ACCENT : linkState() == LinkState::PcOffline && !demo
                          ? uiColor(0x8A9A91) : uiColor(0xC29550);
    canvas.fillCircle(25, 26, 4, statusColor);
    canvas.setFont(&fonts::Font2);
    canvas.drawString(fitBubbleText(demo ? "Demo" : linkLabel(), 150), 36, 18);
    if (clockKnown && !settingsPage) {
      uint32_t seconds = (clockSeconds + (now - clockUpdated) / 1000) % 86400;
      char clockText[6]; snprintf(clockText, sizeof(clockText), "%02u:%02u", unsigned(seconds / 3600), unsigned(seconds / 60 % 60));
      canvas.fillRoundRect(210, 12, 72, 28, 12, UI_SURFACE);
      canvas.setFont(&fonts::Font2); canvas.setTextDatum(middle_center);
      canvas.drawString(clockText, 246, 26);
      canvas.setTextDatum(top_left);
    }
    if (extra) {
      canvas.setFont(&fonts::Font2);
      canvas.fillRoundRect(383, 12, 38, 28, 9, UI_SURFACE);
      drawRle(canvas, icon_overflow, 16, 16, 387, 18, 16, nullptr);
      canvas.setTextDatum(top_right);
      canvas.drawString(String(extra), 417, 18);
    }
    drawSettingsControl();
    canvas.fillRect(0, 263, 480, 57, UI_PAPER);
    canvas.drawFastHLine(0, 263, 480, UI_LINE);
    drawControl(0, 8, 214, "CHARACTER", artCharacters[character].name, false);
    drawControl(1, 230, 242, "HABITAT", artBackdrops[scenery].name, false);
  } else {
    drawAmbientStatus(extra);
  }
  drawPetBubble(now);
}

static void drawGiftBanner()
{
  constexpr int left=56, width=368, height=30, radius=8;
  const int top=giftBusy()?226:92;
  const unsigned alpha=giftBusy()?164:148;
  for (int y=0;y<height;++y) for (int x=0;x<width;++x) {
    int dx=x<radius?radius-1-x:x>=width-radius?x-(width-radius):0;
    int dy=y<radius?radius-1-y:y>=height-radius?y-(height-radius):0;
    if(dx*dx+dy*dy>=radius*radius) continue;
    uint16_t pixel=canvas.readPixel(left+x,top+y);
    unsigned r=(((pixel>>11)&31)*(255-alpha)+3*alpha+127)/255;
    unsigned g=(((pixel>>5)&63)*(255-alpha)+9*alpha+127)/255;
    unsigned b=((pixel&31)*(255-alpha)+4*alpha+127)/255;
    canvas.drawPixel(left+x,top+y,uint16_t((r<<11)|(g<<5)|b));
  }
  canvas.setFont(&fonts::Font2); canvas.setTextColor(0xFFFF); canvas.setTextDatum(MC_DATUM);
  canvas.drawString(giftBusy()?"Updating... Keep USB connected":"On your computer, open pets.giosch.com",240,top+height/2);
  if (giftWebSetup() && !giftBusy() && !giftTransitioning() && !settingsPage)
    settingsButton(320, 218, 152, "Use this pet", true);
}

static void present()
{
  // ST77922 hardware rotation differs from the inherited ST77916 mapping.
  // Rotate the finished scene into the current landscape placement on the 320x480 panel.
  const uint16_t* source = static_cast<const uint16_t*>(canvas.getBuffer());
  uint16_t* destination = static_cast<uint16_t*>(panelCanvas.getBuffer());
  for (int panelY = 0; panelY < 480; ++panelY) {
    for (int panelX = 0; panelX < 320; ++panelX)
      destination[panelY * 320 + panelX] = source[(319 - panelX) * 480 + panelY];
  }
  panelCanvas.pushSprite(0, 0);
  lcd.waitDMA();
  displayFrameReady = true;
  ++renderedFrames;
}

static void render()
{
  if (powerMenu) drawPowerMenu();
  else {
    if (settingsPage) drawSettings();
    else drawHabitat(millis());
    if (giftBusy() || (giftWelcome() && !connected && !settingsPage && !demo)) drawGiftBanner();
    drawBattery();
  }
  present();
}

void habitatPrepareRestart(const char* message)
{
  habitatInteraction();
  canvas.fillScreen(UI_PAPER);
  canvas.setTextColor(UI_INK); canvas.setTextDatum(middle_center);
  canvas.setFont(&fonts::Font4); canvas.drawString(message, 240, 144);
  canvas.setFont(&fonts::Font2); canvas.setTextColor(UI_SECONDARY);
  canvas.drawString("One moment...", 240, 182);
  present();
  applyPowerBrightness();
}

void habitatBlankDisplay()
{
  displayFrameReady = false;
  lcd.setBrightness(0);
  lcd.waitDMA();
  lcd.fillScreen(0);
  lcd.waitDMA();
}

void habitatBegin()
{
  lcd.setBrightness(0); // LGFX init must never apply its default full brightness.
  if (!lcd.init()) { while (true) delay(1000); }
  lcd.setRotation(0);
  lcd.setBrightness(0); // Restore the saved level before the first frame.
  canvas.setPsram(true);
  canvas.setColorDepth(16);
  backdrop.setPsram(true);
  backdrop.setColorDepth(16);
  panelCanvas.setPsram(true);
  panelCanvas.setColorDepth(16);
  if (!canvas.createSprite(480, 320) || !backdrop.createSprite(480, 320) ||
      !panelCanvas.createSprite(320, 480)) {
    PetSerial.println("PSRAM allocation failed");
    while (true) delay(1000);
  }
  preferences.begin("habitat", false);
  batteryInstalled=preferences.getBool("battery",false);
  uint16_t full=preferences.getUShort("batfull",BATTERY_FULL_DEFAULT);
  batteryFullMv=batteryInstalled && batteryFullReferenceValid(full)?full:BATTERY_FULL_DEFAULT;
  readBattery();
  pinMode(0, INPUT_PULLUP);
  inputSignal = xSemaphoreCreateBinary();
  if (inputSignal) {
    attachInterrupt(TOUCH_INT, signalTouch, FALLING);
    attachInterrupt(0, signalInput, CHANGE);
  }
  idleMinutes = preferences.getUChar("idlemins", 5);
  if (idleMinutes != 0 && idleMinutes != 1 && idleMinutes != 5 && idleMinutes != 15 && idleMinutes != 30) idleMinutes = 5;
  powerPolicy.timeout = uint32_t(idleMinutes) * 60000;
  powerPolicy.last = millis();
  brightness = constrain(preferences.getUChar("brightness", 200), 3, 255);
  // The first complete frame enables the saved brightness.
  character = preferences.getUChar("character", 0) % (sizeof(artCharacters) / sizeof(artCharacters[0]));
  scenery = preferences.getUChar("scenery", 1) % (sizeof(artBackdrops) / sizeof(artBackdrops[0]));
  buttonAudioBegin(preferences.getBool("muted", false), preferences.getUChar("volume", 40));
  buttonAudioVoice(preferences.getBool("voice", false));
  buttonAudioReport();
  loadBackdrop();
  resting.activity = "resting";
  resting.attention = "none";
  demoPet.id = "animation-demo";
  demoPet.order = 0;
  demoPet.attention = "none";
  demoPet.targetX = slotX(0, 1);
}

uint32_t habitatTick()
{
  uint32_t now = millis();
  static BootGesture boot;
  static bool bootWakeConsumed=false;
  BootGesture::Event event=boot.update(digitalRead(0)==LOW,now);
  if(event==BootGesture::Pressed) {
    bootWakeConsumed=powerPolicy.stage!=PowerPolicy::Stage::Eco;
    habitatInteraction();
  } else if(event==BootGesture::ShortPress && !bootWakeConsumed) {
    habitatInteraction(); powerMenu=false; uiVisible=true; lastUiTouch=millis(); redrawRequested=true;
  } else if(event==BootGesture::LongPress) {
    habitatPowerMenu(true);
  }
  if(boot.down) habitatInteraction();
  static LinkState previousLink = LinkState::PcOffline;
  LinkState link = linkState();
  if (link != previousLink) redrawRequested = true;
  previousLink = link;
  connected = link == LinkState::Live;
  readBattery();
  bool usbActive = usbBusActive();
  static bool previousBluetooth = false;
  bool bluetoothActive = bluetoothConnected();
  if (bluetoothActive != previousBluetooth || batteryUsbActive != usbActive) redrawRequested = true;
  previousBluetooth = bluetoothActive;
  if (batteryUsbActive != usbActive) {
    batteryUsbActive = usbActive;
    if (batteryInstalled) redrawRequested = true;
  }
  static bool wasTouched = false;
  static uint32_t lastButtonTouch = 0;
  int32_t x = 0, y = 0;
  ++touchReads;
  bool touched = lcd.getTouch(&x, &y);
  int32_t nativeX = x;
  x = y;
  y = 319 - nativeX;
  if (touched) {
    bool wasSleeping = powerPolicy.stage != PowerPolicy::Stage::Eco;
    habitatInteraction();
    if (wasSleeping) wakeTouchGuard = true;
  }
  if (!touched) wakeTouchGuard = false;
  bool firstTouch = touched && !wasTouched && !wakeTouchGuard && now - lastButtonTouch >= 160;
  if (firstTouch && !powerMenu) redrawRequested = true;
  if (touched && uiVisible) lastUiTouch = now;
  if (uiVisible && !settingsPage && !demo && !touched && now - lastUiTouch >= UI_IDLE_MS) {
    uiVisible = false;
  }
  if (giftBusy() || giftTransitioning()) {
    // Keep touch scanning and wake handling, but no settings/exit during commit.
  } else if (giftWebSetup() && firstTouch && !settingsPage && !powerMenu && !demo && x>=320 && x<=472 && y>=218 && y<=256) {
    if (giftFinish()) buttonAudioPlay(); lastButtonTouch=now;
  } else if (powerMenu) {
    if(firstTouch) {
      lastButtonTouch=now;
      if(x>=112 && x<=368 && y>=162 && y<=202) habitatDeepSleep();
      else if(x>=112 && x<=368 && y>=216 && y<=256) habitatPowerMenu(false);
    }
  } else if (demo && !settingsPage) {
    if (firstTouch) {
      lastButtonTouch = now;
      if (DemoLayout::exit.contains(x, y)) {
        changeDemo("stop"); buttonAudioPlay();
      } else if (DemoLayout::previous.contains(x, y)) { changeDemo("previous"); buttonAudioPlay(); }
      else if (DemoLayout::next.contains(x, y)) { changeDemo("next"); buttonAudioPlay(); }
      else if (DemoLayout::replay.contains(x, y)) { changeDemo("replay"); buttonAudioPlay(); }
    }
  } else if (firstTouch && !settingsPage && x >= 0 && x <= (uiVisible ? 198 : 44) && y >= 0 && y <= 44) {
    habitatConnectionInfo(); buttonAudioPlay(); lastButtonTouch = now;
  } else if (firstTouch && !settingsPage && inspectAt(x, y, now)) {
    lastButtonTouch = now;
  } else if (firstTouch && !settingsPage && int32_t(bubbleUntil - now) > 0 && y >= (uiVisible ? 44 : 32) && y < 136) {
    bubbleUntil = 0;
    lastButtonTouch = now;
  } else if (firstTouch && !uiVisible) {
    // Consume the reveal gesture so tapping over a hidden control cannot activate it.
    uiVisible = true;
    lastUiTouch = lastButtonTouch = now;
  } else if (uiVisible && settingsPage) {
    if (firstTouch) {
      lastButtonTouch = now;
      if (x >= 424 && y <= 54) {
        settingsPage = 0;
        buttonAudioPlay();
      } else if (x >= 150 && x <= 280 && y >= 12 && y <= 50) {
        if (giftWebSetup() ? giftFinish() : giftRearm()) buttonAudioPlay();
      } else if (x >= 292 && x <= 410 && y >= 12 && y <= 50) {
        changeDemo(demo ? "stop" : "start"); buttonAudioPlay();
      } else if (x >= 14 && x <= 126 && y >= 82 && y <= 122) {
        settingsPage = 1;
        buttonAudioPlay();
      } else if (x >= 14 && x <= 126 && y >= 134 && y <= 174) {
        settingsPage = 2;
        buttonAudioPlay();
      } else if (x >= 14 && x <= 126 && y >= 186 && y <= 226) {
        settingsPage = 3;
        buttonAudioPlay();
      } else if (x >= 14 && x <= 126 && y >= 238 && y <= 278) {
        settingsPage = 4; readBattery(); buttonAudioPlay();
      } else if (settingsPage == 4 && x >= 366 && x <= 454 && y >= 102 && y <= 148) {
        habitatBatteryInstalled(!batteryInstalled); batteryFullConfirm.cancel(); batteryFullNotice=""; buttonAudioPlay();
      } else if (settingsPage == 4 && batteryInstalled && x>=162 && x<=438 && y>=248 && y<=288) {
        if (batteryFullConfirm.secondsLeft(esp_timer_get_time())) {
          batteryFullConfirm.cancel();
          batteryFullNotice=markBatteryFull()?"Full reference saved.":"Could not read/save. Try again.";
        } else { batteryFullNotice=""; batteryFullConfirm.arm(esp_timer_get_time(),5); }
        buttonAudioPlay();
      } else if (settingsPage == 3 && x >= 152 && x <= 448 && y >= 132 && y <= 174) {
        adjustingBrightness = true;
      } else if (settingsPage == 3 && x >= 162 && x <= 438 && y >= 190 && y <= 230) {
        const uint8_t choices[] = {1,5,15,30,0};
        for (int i=0;i<5;++i) if (choices[i]==idleMinutes) { idleMinutes=choices[(i+1)%5]; break; }
        preferences.putUChar("idlemins",idleMinutes);
        powerPolicy.timeout=uint32_t(idleMinutes)*60000;
        buttonAudioPlay();
      } else if (settingsPage == 3 && x >= 162 && x <= 438 && y >= 248 && y <= 288) {
        if (deepConfirm.secondsLeft(esp_timer_get_time())) { deepConfirm.cancel(); habitatDeepSleep(); }
        else { deepConfirm.arm(esp_timer_get_time(), 5); buttonAudioPlay(); }
      } else if (settingsPage == 1 && x >= 366 && x <= 454 && y >= 102 && y <= 148) {
        buttonAudioMute(!buttonAudioMuted());
        preferences.putBool("muted", buttonAudioMuted());
        buttonAudioPlay();
      } else if (settingsPage == 1 && x >= 366 && x <= 454 && y >= 150 && y <= 184) {
        buttonAudioVoice(!buttonAudioVoiceEnabled());
        preferences.putBool("voice", buttonAudioVoiceEnabled());
        buttonAudioPlay();
      } else if (settingsPage == 1 && x >= 152 && x <= 448 && y >= 214 && y <= 250) {
        adjustingVolume = true;
      } else if (settingsPage == 1 && x >= 162 && x <= 438 && y >= 258 && y <= 298) {
        if (buttonAudioVoiceEnabled()) buttonAudioSpeak(PetVoice::Ready);
        else buttonAudioPlay();
      } else if (settingsPage == 2 && x >= 162 && x <= 438 && y >= 154 && y <= 194) {
        if (bluetoothPairSeconds()) bluetoothCancelPair();
        else bluetoothPair();
        buttonAudioPlay();
      } else if (settingsPage == 2 && x >= 162 && x <= 438 && y >= 260 && y <= 300) {
        if (giftWebSetup() ? giftFinish() : giftRearm()) buttonAudioPlay();
      } else if (settingsPage == 2 && x >= 162 && x <= 438 && y >= 206 && y <= 246) {
        if (forgetConfirm.secondsLeft(esp_timer_get_time())) { forgetConfirm.cancel(); bluetoothForget(); }
        else forgetConfirm.arm(esp_timer_get_time(), 5);
        buttonAudioPlay();
      }
    }
    if (adjustingVolume && touched && !wakeTouchGuard) {
      uint8_t next = constrain((x - 172) * 100 / 256, 0, 100);
      if (next != buttonAudioVolume()) { buttonAudioSetVolume(next); redrawRequested = true; }
    }
    if (adjustingBrightness && touched && !wakeTouchGuard)
      habitatSetBrightness(1 + constrain((x - 172) * 99 / 256, 0, 99), false);
  } else if (uiVisible && firstTouch) {
    int control = -1;
    if (x >= 426 && y <= 54) control = 3;
    else if (y >= 263) control = x < 226 ? 0 : 1;
    if (control >= 0) {
      lastButtonTouch = now;
      pressedControl = control;
      pressedUntil = now + 180;
    }
    if (control == 0) {
      character = (character + 1) % (sizeof(artCharacters) / sizeof(artCharacters[0]));
      preferences.putUChar("character", character);
    } else if (control == 1) {
      scenery = (scenery + 1) % (sizeof(artBackdrops) / sizeof(artBackdrops[0]));
      preferences.putUChar("scenery", scenery);
      loadBackdrop();
    } else if (control == 3) {
      settingsPage = 1;
      bubbleUntil = 0;
    }
    if (control >= 0) buttonAudioPlay();
    else uiVisible = false;
  }
  if (!touched && wasTouched && adjustingVolume) {
    adjustingVolume = false;
    preferences.putUChar("volume", buttonAudioVolume());
    buttonAudioPlay();
  }
  if (!touched && wasTouched && adjustingBrightness) {
    adjustingBrightness = false;
    preferences.putUChar("brightness", brightness);
    buttonAudioPlay();
  }
  wasTouched = touched;
  now = millis(); // Wake and input handlers may have advanced time.
  PowerPolicy::Stage previous = powerPolicy.stage;
  powerPolicy.tick(now);
  if (previous != powerPolicy.stage) {
    redrawRequested = true;
    if (habitatScreenOff()) {
      displayFrameReady = false;
      // The integrated touch controller stops reporting during LCD SLPIN.
      // Keep it scanning in connected screen-off; sleep the panel only in deep sleep.
      lcd.setBrightness(0);
      buttonAudioSleep(true); uiVisible = false; settingsPage = 0; bubbleUntil = 0; powerMenu = false;
    }
    habitatPowerReport();
  }
  if (settingsPage != 3) deepConfirm.cancel();
  if (settingsPage != 2) forgetConfirm.cancel();
  if (settingsPage != 4) batteryFullConfirm.cancel();
  static bool wasConfirming = false;
  bool confirming = deepConfirm.secondsLeft(esp_timer_get_time()) || forgetConfirm.secondsLeft(esp_timer_get_time()) || batteryFullConfirm.secondsLeft(esp_timer_get_time());
  if (confirming != wasConfirming) redrawRequested = true;
  wasConfirming = confirming;
  if (settingsPage == 2 && !powerMenu) {
    static unsigned lastSeconds;
    unsigned seconds = bluetoothPairSeconds();
    if (seconds != lastSeconds) redrawRequested = true;
    lastSeconds = seconds;
  }
  static uint32_t lastFrame = 0;
  bool animated = !settingsPage && !powerMenu;
  uint32_t frameMs = touched ? 60 : 125;
  if (!giftTransitioning() && !habitatScreenOff() && (!displayFrameReady || (redrawRequested && now-lastFrame >= 60) || (animated && now-lastFrame >= frameMs))) {
    lastFrame=now; render(); redrawRequested=false;
  }
  applyPowerBrightness();
  if (boot.raw || boot.down || touched) return 10;
  if (powerPolicy.stage == PowerPolicy::Stage::Dimming) return 25;
  if (habitatScreenOff()) return 250; // IRQs wake immediately; recover missed edges.
  if (redrawRequested) return 5;
  if (!animated) return 200;
  return frameMs - min(frameMs, uint32_t(millis()-lastFrame));
}

void habitatAudioTest()
{
  habitatInteraction();
  buttonAudioPlay();
  buttonAudioReport();
}

void habitatCapture()
{
  uint8_t* pixels = static_cast<uint8_t*>(ps_malloc(480 * 320 * 3));
  if (!pixels) return;
  canvas.readRectRGB(0, 0, 480, 320, pixels);
  PetSerial.println("{\"event\":\"capture\",\"bytes\":460800}");
  size_t sent=0; uint32_t started=millis();
  while (sent<480*320*3 && millis()-started<15000) {
    sent+=PetSerial.write(pixels+sent, min(size_t(1024),480*320*3-sent));
    giftTick(); delay(1);
  }
  free(pixels);
}

void habitatPowerTest(uint32_t timeout, uint32_t warning)
{
  habitatInteraction(); powerPolicy.timeout=timeout; powerPolicy.warning=warning;
}

bool habitatDeepSleep(uint32_t testWakeSeconds)
{
  if (giftBusy() || giftTransitioning()) return false;
  if (digitalRead(0)==LOW) return false; // Do not arm an already-held wake button.
  esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
  if (esp_sleep_enable_ext1_wakeup_io(1ULL, ESP_EXT1_WAKEUP_ANY_LOW)!=ESP_OK) return false;
  if (testWakeSeconds) esp_sleep_enable_timer_wakeup(uint64_t(testWakeSeconds)*1000000ULL);
  // Hide the outgoing screen before audio/BT teardown or panel sleep commands.
  habitatBlankDisplay();
  buttonAudioSleep(true);
  uint32_t start=millis();
  while (!buttonAudioSleeping() && millis()-start<2000) delay(10);
  if (!buttonAudioSleeping()) { buttonAudioSleep(false); redrawRequested=true; return false; }
  lcd.setBrightness(0); lcd.sleep();
  bluetoothSleep();
  pinMode(41,OUTPUT); digitalWrite(41,LOW);
  pinMode(1,OUTPUT); digitalWrite(1,HIGH);
  gpio_hold_en(GPIO_NUM_41); gpio_hold_en(GPIO_NUM_1); gpio_deep_sleep_hold_en();
  PetSerial.println("{\"event\":\"deep_sleep\",\"wake\":\"BOOT\"}");
  PetSerial.flush(); delay(30); esp_deep_sleep_start();
  return true;
}

bool habitatHealthy() { return renderedFrames > 0 && canvas.width()==480 && panelCanvas.width()==320; }
void habitatGiftChanged() { redrawRequested=true; habitatInteraction(); }
