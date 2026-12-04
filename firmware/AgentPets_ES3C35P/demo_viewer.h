#pragma once
#include <stdint.h>
#include <string.h>

struct DemoRect {
  int x, y, width, height;
  constexpr bool contains(int px, int py) const {
    return px >= x && px < x + width && py >= y && py < y + height;
  }
};

namespace DemoLayout {
constexpr DemoRect previous{16, 270, 136, 38};
constexpr DemoRect replay{172, 270, 136, 38};
constexpr DemoRect next{328, 270, 136, 38};
constexpr DemoRect exit{346, 12, 118, 38};
}

struct DemoViewer {
  uint16_t index = 0;
  uint32_t started = 0;
  constexpr void begin(uint32_t now) { index = 0; started = now; }
  constexpr void step(int direction, uint16_t count, uint32_t now) {
    if (!count) index = 0;
    else if (direction < 0) index = index ? (index - 1) % count : count - 1;
    else if (direction > 0) index = (index + 1) % count;
    else index = index % count;
    started = now;
  }
};

struct DemoMeaning { const char* pose; const char* label; };
static constexpr DemoMeaning demoMeanings[] = {
  {"idle", "Idle"}, {"resting", "Resting"},
  {"working", "General work"}, {"inspecting", "Inspecting"},
  {"editing", "Editing"}, {"executing", "Running commands"},
  {"building", "Building"}, {"transferring", "Moving files"},
  {"researching", "Researching"}, {"coordinating", "Delegating"},
  {"external", "Connected tool"}, {"parallel", "Parallel tasks"},
  {"question", "Question"}, {"approval", "Needs approval"},
  {"failure", "Error"}, {"completed", "Task done"},
  {"setback", "Tool failed"}, {"interrupted", "Interrupted"},
  {"compacted", "Context compacted"}, {"wake", "Chat started"},
  {"walking", "Changing places"}, {"departing", "Chat closed"},
  {"helper", "Helper"}, {"compact_work", "Compact work"},
  {"coffee", "Idle break"}, {"groove", "Idle break"},
  {"hat", "Idle break"}, {"pushing", "Working hard"},
  {"thinking", "Thinking"}, {"eureka", "Task done"},
  {"overheated", "Repeated failures"}, {"offline", "Disconnected"},
  {"low_power", "Low battery"}, {"still", "Reduced motion"},
  {"ready", "Ready"},
};

static inline const char* demoMeaning(const char* pose) {
  for (const auto& entry : demoMeanings)
    if (!strcmp(entry.pose, pose)) return entry.label;
  return pose;
}
