#include "management_link.h"
#include "build_info.h"
#include "pet_usb.h"
#include "habitat.h"
#include "bluetooth_link.h"
#include <Preferences.h>
#include <Update.h>
#include <esp_ota_ops.h>
#include <mbedtls/base64.h>
#include <esp_task_wdt.h>
#include <esp_mac.h>
#include <atomic>

static std::atomic<uint32_t> usbGeneration{0};
uint32_t petUsbGeneration() { return usbGeneration.load(); }

#if !ARDUINO_USB_MODE
USBCDC PetSerial(0);
#endif
// IDF places this directly after esp_app_desc_t, allowing validation before write.
struct GiftDescriptor { char magic[8], board[24], layout[24], version[24]; };
extern const GiftDescriptor giftDescriptor __attribute__((section(".rodata_custom_desc"), used)) =
  {"APGIFT1", PET_BOARD, PET_LAYOUT, PET_VERSION};
static Preferences prefs;
static bool welcome = true, busy = false, usbHealthy = false, prefsHealthy = false;
static char unit[17], usbSerial[24], transfer[33], expectedVersion[24];
static uint32_t touched = 0, rebootAt = 0;
static size_t accepted = 0, total = 0, lastOffset = 0, lastLength = 0;
static uint8_t lastChunk[1024];
static const char* text(const cJSON* r, const char* k) {
  auto v = cJSON_GetObjectItemCaseSensitive(r,k); return cJSON_IsString(v) ? v->valuestring : "";
}
static void reply(const char* type, bool ok, const char* error = "", const char* requestId = nullptr) {
  cJSON* r = cJSON_CreateObject();
  cJSON_AddStringToObject(r,"event",type); cJSON_AddBoolToObject(r,"ok",ok);
  cJSON_AddStringToObject(r,"transfer",requestId?requestId:transfer); cJSON_AddNumberToObject(r,"offset",accepted);
  cJSON_AddStringToObject(r,"error",error);
  char* s=cJSON_PrintUnformatted(r); PetSerial.println(s); cJSON_free(s); cJSON_Delete(r);
}
static void abortTransfer() { if (busy) Update.abort(); busy=false; habitatGiftChanged(); }
bool giftBusy() { return busy; }
bool giftWelcome() { return welcome; }
bool giftWebSetup() {
#if !ARDUINO_USB_MODE
  return welcome;
#else
  return false;
#endif
}
bool giftTransitioning() { return rebootAt != 0; }
const char* giftUnit() { return unit; }
// Core's default confirms OTA before setup. Confirmation belongs to our self-test.
extern "C" bool verifyRollbackLater() { return true; }
bool giftBootHealthy() {
  if (!usbHealthy || !prefsHealthy) return false;
  esp_ota_img_states_t state;
  if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &state)==ESP_OK && state==ESP_OTA_IMG_PENDING_VERIFY)
    return esp_ota_mark_app_valid_cancel_rollback()==ESP_OK;
  return true;
}
void giftBegin() {
  esp_task_wdt_config_t watchdog{30000, 0, true};
  if(esp_task_wdt_init(&watchdog)!=ESP_OK) esp_task_wdt_reconfigure(&watchdog);
  esp_task_wdt_add(nullptr);
  uint8_t mac[6]; esp_efuse_mac_get_default(mac);
  snprintf(unit,sizeof(unit),"%02X%02X%02X%02X%02X%02X",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);
  prefsHealthy=prefs.begin("pet-setup",false);
  // The old bool is an NVS U8 too. One write commits role and completion.
  welcome=prefs.getUChar("complete",0)==0;
#if !ARDUINO_USB_MODE
  // pyserial on Windows drops serials containing a hyphen. Keep this alphanumeric.
  snprintf(usbSerial,sizeof(usbSerial),"%s%s",unit,welcome?"WEB":"");
  USB.productName(welcome?"Agent Pets Web Setup":"Agent Pets");
  USB.manufacturerName("Agent Pets"); USB.serialNumber(usbSerial);
  USB.webUSB(welcome); USB.webUSBURL(PET_SETUP_URL);
  // Even a fast detach/replug between display ticks invalidates the old stream.
  USB.onEvent([](void*, esp_event_base_t, int32_t, void*) { ++usbGeneration; });
  PetSerial.setRxBufferSize(8192); PetSerial.begin(115200); usbHealthy=USB.begin();
#else
  PetSerial.onEvent([](void*, esp_event_base_t, int32_t event, void*) {
    if (event == ARDUINO_HW_CDC_CONNECTED_EVENT || event == ARDUINO_HW_CDC_DISCONNECTED_EVENT ||
        event == ARDUINO_HW_CDC_BUS_RESET_EVENT) ++usbGeneration;
  });
  PetSerial.setRxBufferSize(8192); PetSerial.begin(115200); usbHealthy=true;
#endif
}
bool giftRearm() {
  if(busy || rebootAt) return false;
  bool saved=prefs.putUChar("complete",0)==1 && prefs.getUChar("complete",255)==0;
  if(saved) { habitatPrepareRestart("Opening Web setup"); rebootAt=millis()+300; }
  return saved;
}
bool giftFinish() {
  if(busy || rebootAt) return false;
  bool saved=prefs.putUChar("complete",1)==1 && prefs.getUChar("complete",255)==1;
  if(saved && welcome) { habitatPrepareRestart("Returning to your pets"); rebootAt=millis()+300; }
  return saved;
}
void giftTick() {
  esp_task_wdt_reset();
  if (busy) { habitatInteraction(); if(millis()-touched>15000) { abortTransfer(); reply("fw_abort",false,"Transfer timed out; retry from the beginning"); } }
  if(rebootAt && int32_t(millis()-rebootAt)>=0) { PetSerial.flush(); habitatBlankDisplay(); ESP.restart(); }
}
bool giftCommand(const cJSON* r) {
  const char* type=text(r,"type");
  const char* request=text(r,"request_id");
  if(strlen(request)>32 || strspn(request,"0123456789abcdefABCDEF")!=strlen(request)) request="";
  if(!strcmp(type,"device_info")) {
    PetSerial.printf("{\"event\":\"device_info\",\"request_id\":\"%s\",\"board\":\"%s\",\"layout\":\"%s\",\"unit\":\"%s\",\"firmware\":\"%s\",\"build\":\"%s\",\"protocol\":1,\"update\":1,\"welcome\":%s,\"usb_role\":\"%s\",\"updating\":%s,\"reboot_pending\":%s,\"slot\":\"%s\",\"capabilities\":{\"web_setup\":%d,\"settings\":1,\"intentional_rest\":1}}\n",request,PET_BOARD,PET_LAYOUT,unit,PET_VERSION,PET_BUILD,welcome?"true":"false",giftWebSetup()?"web":"live",busy?"true":"false",rebootAt?"true":"false",esp_ota_get_running_partition()->label,giftWebSetup()?1:!ARDUINO_USB_MODE);
    return true;
  }
  if(!strcmp(type,"settings_get") || !strcmp(type,"settings_set")) {
    bool ok=giftWebSetup() && !busy && !rebootAt;
    if(ok && !strcmp(type,"settings_set")) ok=habitatWebSetting(r);
    cJSON* result=habitatWebSettings();
    cJSON_AddStringToObject(result,"event",type); cJSON_AddStringToObject(result,"request_id",request);
    cJSON_AddBoolToObject(result,"ok",ok);
    cJSON_AddStringToObject(result,"error",ok?"":"Open Web setup, finish any update, and use one valid setting");
    char* encoded=cJSON_PrintUnformatted(result); PetSerial.println(encoded); cJSON_free(encoded); cJSON_Delete(result);
    return true;
  }
  if(!strcmp(type,"setup_complete")) {
    bool saved=giftFinish();
    reply(type,saved,saved?"":"Finish any update and wait for restart",request); return true;
  }
  if(!strcmp(type,"setup_rearm")) { bool saved=!giftWebSetup() && giftRearm(); reply(type,saved,saved?"":"Already in Web setup, updating or restarting",request); return true; }
  if(strncmp(type,"fw_",3)) return false;
#if !ARDUINO_USB_MODE
  if(!giftWebSetup()) { reply(type,false,"Open Web setup before updating",text(r,"transfer")); return true; }
#endif
  if(!strcmp(type,"fw_begin")) {
    auto size=cJSON_GetObjectItemCaseSensitive(r,"size"); const char* id=text(r,"transfer"), *sha=text(r,"sha256");
    auto target=esp_ota_get_next_update_partition(nullptr);
    if(busy || rebootAt || strcmp(text(r,"board"),PET_BOARD) || strcmp(text(r,"layout"),PET_LAYOUT) ||
       !cJSON_IsNumber(size) || size->valuedouble!=size->valueint || size->valueint<400 || !target || size->valueint>int(target->size) ||
       strlen(id)!=32 || strlen(sha)!=64 || strlen(text(r,"version"))>=sizeof(expectedVersion)) {
      reply(type,false,"Wrong product, layout, size or transfer",id); return true;
    }
    strlcpy(transfer,id,sizeof(transfer)); strlcpy(expectedVersion,text(r,"version"),sizeof(expectedVersion));
    total=size->valueint; accepted=0; lastLength=0;
    busy=Update.begin(total,U_FLASH) && Update.setSHA256(sha);
    if(!busy) Update.abort(); touched=millis(); habitatGiftChanged(); reply(type,busy,busy?"":"Could not prepare spare firmware slot"); return true;
  }
  if(!busy || strcmp(text(r,"transfer"),transfer)) { reply(type,false,"No matching update",text(r,"transfer")); return true; }
  touched=millis();
  if(!strcmp(type,"fw_abort")) { abortTransfer(); reply(type,true); return true; }
  if(!strcmp(type,"fw_chunk")) {
    auto off=cJSON_GetObjectItemCaseSensitive(r,"offset"); uint8_t decoded[1024]; size_t length=0;
    const char* data=text(r,"data");
    if(!cJSON_IsNumber(off) || off->valuedouble!=off->valueint || off->valueint<0 || strlen(data)>1368 ||
       mbedtls_base64_decode(decoded,sizeof(decoded),&length,(const unsigned char*)data,strlen(data)) || !length) {
      reply(type,false,"Invalid chunk"); return true;
    }
    size_t offset=off->valueint;
    if(lastLength && offset==lastOffset && length==lastLength && !memcmp(decoded,lastChunk,length)) { reply(type,true); return true; }
    if(offset!=accepted || length>total-accepted) { reply(type,false,"Unexpected offset"); return true; }
    if(!accepted) {
      // ESP image header (24) + first segment header (8) + app descriptor (256).
      GiftDescriptor d{};
      if(length<288+sizeof(d)) { abortTransfer(); reply(type,false,"Missing image identity"); return true; }
      memcpy(&d,decoded+288,sizeof(d));
      if(decoded[0]!=0xE9 || memcmp(d.magic,"APGIFT1",8) || memcmp(d.board,giftDescriptor.board,24) ||
         memcmp(d.layout,giftDescriptor.layout,24) || strncmp(d.version,expectedVersion,24)) {
        abortTransfer(); reply(type,false,"Firmware belongs to a different display"); return true;
      }
    }
    if(Update.write(decoded,length)!=length) { abortTransfer(); reply(type,false,"Flash write failed"); return true; }
    lastOffset=offset; lastLength=length; memcpy(lastChunk,decoded,length); accepted+=length; reply(type,true); return true;
  }
  if(!strcmp(type,"fw_finish")) {
    if(accepted!=total || !Update.end(false)) { abortTransfer(); reply(type,false,"Incomplete or corrupt firmware"); return true; }
    busy=false; reply(type,true); habitatPrepareRestart("Restarting your pet"); rebootAt=millis()+300; return true;
  }
  reply(type,false,"Unknown update command"); return true;
}
