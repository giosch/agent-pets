#pragma once
#include <stdint.h>

struct BridgeFreshness {
  bool seen = false, wireless = false, snapshot = false;
  uint32_t last = 0, generation = 0;
  constexpr bool active(uint32_t now, bool usb, bool bluetooth, uint32_t usbGeneration, uint32_t btGeneration) const {
    return seen && uint32_t(now - last) < 3500 && (wireless ? bluetooth : usb) &&
           generation == (wireless ? btGeneration : usbGeneration);
  }
  constexpr void receive(uint32_t now, bool usb, bool bluetooth, uint32_t usbGeneration, uint32_t btGeneration,
                         bool nextWireless, bool online) {
    if (!online || !active(now,usb,bluetooth,usbGeneration,btGeneration) || wireless != nextWireless)
      snapshot = false;
    seen = true; last = now; wireless = nextWireless;
    generation = wireless ? btGeneration : usbGeneration;
  }
};

enum class LinkState { PcOffline, CompanionOffline, BackendOffline, Live, Resting, WebSetup };

// Transport presence and companion freshness are independent observations.
constexpr LinkState resolveLinkState(bool webSetup, bool resting, bool usb, bool bluetooth,
                                    bool bridge, bool scene) {
  return webSetup ? LinkState::WebSetup : resting ? LinkState::Resting
       : !usb && !bluetooth ? LinkState::PcOffline
       : !bridge ? LinkState::CompanionOffline
       : !scene ? LinkState::BackendOffline : LinkState::Live;
}

constexpr const char* linkStatusLabel(LinkState state, bool bridgeSeen, bool sceneSeen) {
  return state == LinkState::WebSetup ? "Web setup"
       : state == LinkState::Resting ? "Ready for your next chat"
       : state == LinkState::Live ? "Live"
       : (state == LinkState::BackendOffline ? sceneSeen : bridgeSeen) ? "Connection interrupted"
       : state == LinkState::PcOffline ? "No computer link"
       : state == LinkState::CompanionOffline ? "Waiting for companion" : "Waiting for activity";
}

constexpr const char* computerLinkLabel(bool usb, bool bluetooth) {
  return usb && bluetooth ? "USB + Bluetooth" : usb ? "USB connected"
       : bluetooth ? "Bluetooth connected" : "No computer link";
}
