#pragma once
#include <stdint.h>

// Select the exposure that began at or before this animation time. Looping uses
// the same explicit timestamps as export, so it cannot reach an intro exposure.
static constexpr uint16_t animationFrameIndex(uint32_t elapsed, uint32_t period,
                                          uint32_t intro, const uint32_t* times,
                                          uint16_t count)
{
  if (!count) return 0;
  if (elapsed >= period && period > intro)
    elapsed = intro + (elapsed - intro) % (period - intro);
  uint16_t low = 0, high = count;
  while (low < high) {
    uint16_t middle = low + (high - low) / 2;
    if (times[middle] <= elapsed) low = middle + 1;
    else high = middle;
  }
  return low ? low - 1 : 0;
}
