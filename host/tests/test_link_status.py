"""Compile the device's actual status policy, including independent link presence."""
import pytest

from .test_firmware_feedback import compile_checks


@pytest.mark.parametrize('usb,bluetooth', [(False, False), (True, False), (False, True), (True, True)])
def test_rest_is_healthy_with_or_without_a_physical_link(tmp_path, usb, bluetooth):
    compile_checks(tmp_path, f'''#include "link_status.h"
constexpr bool same(const char* a, const char* b) {{
  while (*a && *a == *b) {{ ++a; ++b; }} return *a == *b;
}}
constexpr bool usb = {str(usb).lower()}, bluetooth = {str(bluetooth).lower()};
static_assert(resolveLinkState(false,true,usb,bluetooth,false,false) == LinkState::Resting,
              "Intentional rest survives transport close/reconnect");
static_assert(same(linkStatusLabel(LinkState::Resting,true,true), "Ready for your next chat"),
              "Rest must not ask the user to repair a healthy timeout");
static_assert(resolveLinkState(true,true,usb,bluetooth,true,true) == LinkState::WebSetup,
              "Management retains priority over rest and activity");
''')


def test_link_loss_and_startup_have_different_statuses(tmp_path):
    compile_checks(tmp_path, '''#include "link_status.h"
constexpr bool same(const char* a, const char* b) {
  while (*a && *a == *b) { ++a; ++b; } return *a == *b;
}
static_assert(same(linkStatusLabel(LinkState::PcOffline,false,false),"No computer link"), "Cold start");
static_assert(same(linkStatusLabel(LinkState::CompanionOffline,false,false),"Waiting for companion"), "Not started yet");
static_assert(same(linkStatusLabel(LinkState::BackendOffline,true,false),"Waiting for activity"), "No scene yet");
static_assert(same(linkStatusLabel(LinkState::PcOffline,true,true),"Connection interrupted"), "Cable/radio lost");
static_assert(same(linkStatusLabel(LinkState::CompanionOffline,true,true),"Connection interrupted"), "Worker crashed");
static_assert(same(linkStatusLabel(LinkState::BackendOffline,true,true),"Connection interrupted"), "Backend lost");
static_assert(resolveLinkState(false,false,false,false,false,false) == LinkState::PcOffline, "No link");
static_assert(resolveLinkState(false,false,true,false,false,false) == LinkState::CompanionOffline, "USB present without worker");
static_assert(resolveLinkState(false,false,false,true,false,false) == LinkState::CompanionOffline, "OS Bluetooth remains without worker");
static_assert(resolveLinkState(false,false,true,true,true,false) == LinkState::BackendOffline, "Missing scene");
static_assert(resolveLinkState(false,false,true,false,true,true) == LinkState::Live, "USB scene");
static_assert(resolveLinkState(false,false,false,true,true,true) == LinkState::Live, "Wireless scene");
static_assert(same(computerLinkLabel(true,false),"USB connected"), "USB present, even at rest");
static_assert(same(computerLinkLabel(false,true),"Bluetooth connected"), "Bluetooth present, even without worker");
static_assert(same(computerLinkLabel(true,true),"USB + Bluetooth"), "Neither link masks the other");
static_assert(same(computerLinkLabel(false,false),"No computer link"), "Pairing alone is not a connection");
''')


def test_replug_and_bridge_expiry_require_a_fresh_complete_scene(tmp_path):
    compile_checks(tmp_path, '''#include "link_status.h"
constexpr bool transitions() {
  BridgeFreshness bridge;
  bridge.receive(100,true,false,1,0,false,true);
  bridge.snapshot = true; // Validated complete USB scene.
  if (!bridge.active(101,true,false,1,0) || !bridge.snapshot) return false;
  if (bridge.active(102,false,false,2,0)) return false; // Detach event.
  if (bridge.active(103,true,false,3,0)) return false; // Replug before timeout, no new scene.
  bridge.receive(104,true,false,3,0,false,true); // Old-token heartbeat or bridge status.
  if (bridge.snapshot) return false;
  bridge.snapshot = true; // Complete fresh scene is accepted.
  if (!bridge.active(105,true,false,3,0)) return false;
  if (bridge.active(3604,true,false,3,0)) return false; // Companion expired.
  bridge.receive(3605,true,false,3,0,false,true); // backend:true cannot revive the old scene.
  if (bridge.snapshot) return false;
  bridge.receive(3606,true,false,3,0,false,true); // Nor can a later compact heartbeat.
  if (bridge.snapshot) return false;
  bridge.snapshot = true;
  bridge.receive(3607,true,true,3,1,true,true); // Switching USB to Bluetooth requires a scene.
  if (bridge.snapshot) return false;
  bridge.snapshot = true;
  bridge.receive(3608,true,true,3,2,true,true); // New wireless generation also invalidates it.
  if (bridge.snapshot) return false;
  bridge.snapshot = true;
  bridge.receive(3609,true,true,3,2,true,false); // Backend loss invalidates it too.
  return !bridge.snapshot;
}
static_assert(transitions(), "Only a complete scene may recover an expired/reconnected stream");
''')
