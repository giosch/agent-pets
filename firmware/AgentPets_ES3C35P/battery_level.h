#pragma once
#include <stdint.h>
// Approximate loaded single-cell LiPo curve; not a fuel gauge.
constexpr uint16_t BATTERY_FULL_DEFAULT = 4200;
constexpr bool batteryFullReferenceValid(uint16_t mv) { return mv >= 4050 && mv <= 4300; }
constexpr uint8_t batteryLevel(uint16_t mv, uint16_t fullReference = BATTERY_FULL_DEFAULT) {
  const uint16_t full = batteryFullReferenceValid(fullReference) ? fullReference : BATTERY_FULL_DEFAULT;
  const uint16_t voltage[] = {3200,3500,3600,3700,3800,3900,4000,uint16_t((4000+full)/2),full};
  constexpr uint8_t level[] = {0,5,10,25,50,70,85,95,100};
  if (mv<=voltage[0]) return 0;
  for (int i=1;i<9;++i) if(mv<voltage[i]) {
    int percent=level[i-1]+uint32_t(mv-voltage[i-1])*(level[i]-level[i-1])/(voltage[i]-voltage[i-1]);
    return ((percent+2)/5)*5;
  }
  return 100;
}
constexpr bool batteryReadingChanged(uint16_t before, uint16_t after, uint16_t fullReference) {
  return before / 10 != after / 10 || batteryLevel(before,fullReference) != batteryLevel(after,fullReference);
}
static_assert(batteryLevel(2500)==0 && batteryLevel(3200)==0 && batteryLevel(3800)==50 && batteryLevel(4200)==100 && batteryLevel(4400)==100,
              "Battery curve must be bounded and preserve its reference points");
