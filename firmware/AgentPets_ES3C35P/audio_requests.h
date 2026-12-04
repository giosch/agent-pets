#pragma once
#include <stdint.h>

// Access under the audio request lock. Clicks have their own bounded counter;
// status announcements coalesce separately and can never crowd out a tap.
struct AudioRequests {
  static constexpr uint8_t capacity = 8;
  uint8_t clicks = 0, voice = 0;
  constexpr bool pushClick() {
    if (clicks == capacity) return false;
    ++clicks; return true;
  }
  constexpr void speak(uint8_t message) { voice = message; }
  constexpr bool buttonWaiting() const { return clicks != 0; }
  constexpr uint8_t take() {
    if (clicks) { --clicks; return 1; }
    uint8_t message = voice; voice = 0; return message;
  }
  constexpr void clearVoice() { voice = 0; }
  constexpr void clear() { clicks = voice = 0; }
};

// The producer may enqueue just after a notification wait times out. A real
// dequeued message still wins over that timeout result.
constexpr bool audioIdleTimeout(bool notified, uint8_t message) {
  return !notified && message == 0;
}
