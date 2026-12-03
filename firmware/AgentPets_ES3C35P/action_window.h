#pragma once
#include <stdint.h>

// User-armed windows use the 64-bit ESP monotonic clock. Zero means disarmed.
struct ActionWindow {
  int64_t untilUs = 0;
  constexpr void cancel() { untilUs = 0; }
  constexpr void arm(int64_t nowUs, unsigned seconds) {
    untilUs = nowUs + int64_t(seconds) * 1000000;
  }
  constexpr unsigned secondsLeft(int64_t nowUs) {
    if (nowUs >= untilUs) { cancel(); return 0; }
    return (untilUs - nowUs + 999999) / 1000000;
  }
};

constexpr bool actionWindowChecks() {
  ActionWindow w;
  int64_t late = (int64_t(1) << 32) * 1000;
  if (w.secondsLeft(late / 2 + 1000)) return false;
  w.arm(late - 1000, 5);
  if (w.secondsLeft(late) != 5 || w.secondsLeft(late + 4999000)) return false;
  w.arm(late, 120);
  w.cancel();
  return !w.secondsLeft(late + 1) && !w.secondsLeft(late * 2);
}
static_assert(actionWindowChecks());
