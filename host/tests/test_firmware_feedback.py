"""Compile invariants for competing sounds and the full voltage estimate curve."""
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKETCH = ROOT / 'firmware/AgentPets_ES3C35P'


def compile_checks(tmp_path, code):
    compiler = shutil.which('g++') or shutil.which('clang++')
    if not compiler:
        candidates = sorted((Path.home() / 'AppData/Local/Arduino15/packages/esp32/tools/esp-x32').glob(
            '*/bin/xtensa-esp32s3-elf-g++.exe'))
        compiler = str(candidates[-1]) if candidates else None
    if not compiler:
        pytest.skip('A C++14 compiler is required')
    source = tmp_path / 'feedback.cpp'
    source.write_text(code)
    subprocess.run([compiler, '-std=c++14', '-I', str(SKETCH), '-c', str(source),
                    '-o', str(tmp_path / 'feedback.o')], check=True, capture_output=True, text=True)


def test_clicks_survive_competing_voice_requests(tmp_path):
    compile_checks(tmp_path, '''#include "audio_requests.h"
constexpr bool competingRequests() {
  AudioRequests queue;
  // A burst of announcements cannot fill or replace any of the click slots.
  for (int i = 0; i < 32; ++i) queue.speak(2 + i % 5);
  for (int i = 0; i < AudioRequests::capacity; ++i) {
    if (!queue.pushClick()) return false;
    queue.speak(3);
  }
  if (queue.pushClick() || !queue.buttonWaiting()) return false;
  for (int i = 0; i < AudioRequests::capacity; ++i)
    if (queue.take() != 1) return false;
  // The pending speech remains after every click has had priority.
  return !queue.buttonWaiting() && queue.take() == 3 && queue.take() == 0;
}
static_assert(competingRequests(), "Voice traffic must never discard button clicks");
''')


def test_disabling_voice_preserves_clicks_and_sleep_clears_all(tmp_path):
    compile_checks(tmp_path, '''#include "audio_requests.h"
constexpr bool cancellation() {
  AudioRequests queue;
  queue.pushClick(); queue.pushClick(); queue.speak(2);
  queue.clearVoice();
  if (queue.take() != 1 || queue.take() != 1 || queue.take() != 0) return false;
  queue.pushClick(); queue.speak(6); queue.clear();
  if (queue.buttonWaiting() || queue.take() != 0) return false;
  // A later wake starts with a fresh request, without replaying old audio.
  return queue.pushClick() && queue.take() == 1 && queue.take() == 0;
}
static_assert(cancellation(), "Voice off preserves clicks; mute/sleep cancels pending sounds");
''')


def test_voltage_estimate_is_monotonic_and_can_reach_100(tmp_path):
    compile_checks(tmp_path, '''#include "battery_level.h"
constexpr bool curve() {
  for (unsigned mv = 2501; mv <= 4400; ++mv) {
    if (batteryLevel(mv) < batteryLevel(mv - 1) || batteryLevel(mv) > 100 ||
        batteryLevel(mv) % 5) return false;
  }
  return batteryLevel(4159) == 95 && batteryLevel(4160) == 100 &&
         batteryLevel(4200) == 100 && batteryLevel(4400) == 100;
}
static_assert(curve(), "Estimate must remain bounded and must not cap at 95 percent");
''')


def test_tap_arriving_at_idle_timeout_is_not_discarded(tmp_path):
    compile_checks(tmp_path, '''#include "audio_requests.h"
constexpr bool timeoutBoundary() {
  AudioRequests queue;
  bool notified = false; // The notification wait has just timed out.
  queue.pushClick(); // Producer runs before the worker takes its request lock.
  uint8_t request = queue.take();
  if (request != 1 || audioIdleTimeout(notified, request)) return false;
  queue.speak(2); // Same boundary for the pending announcement.
  if (audioIdleTimeout(false, queue.take())) return false;
  return audioIdleTimeout(false, queue.take()) && !audioIdleTimeout(true, 0);
}
static_assert(timeoutBoundary(), "A queued request must win over the idle wait timeout");
''')


@pytest.mark.parametrize('reference', [4050, 4128, 4200, 4300])
def test_explicit_full_reference_preserves_low_levels_and_monotonicity(tmp_path, reference):
    compile_checks(tmp_path, f'''#include "battery_level.h"
constexpr bool calibratedCurve() {{
  for (unsigned mv = 2501; mv <= 4400; ++mv) {{
    if (batteryLevel(mv, {reference}) < batteryLevel(mv - 1, {reference}) ||
        batteryLevel(mv, {reference}) > 100 || batteryLevel(mv, {reference}) % 5) return false;
    if (mv <= 4000 && batteryLevel(mv, {reference}) != batteryLevel(mv)) return false;
    if (batteryLevel(mv, 0) != batteryLevel(mv) || batteryLevel(mv, 65535) != batteryLevel(mv)) return false;
  }}
  return batteryLevel({reference}, {reference}) == 100 &&
         batteryLevel((4000 + {reference}) / 2, {reference}) == 95 &&
         batteryLevel(4102, 4128) == 95 && batteryLevel(4103, 4128) == 100;
}}
static_assert(calibratedCurve(), "Calibrated full points must keep a bounded monotonic estimate");
''')


def test_percentage_change_refreshes_a_static_battery_page(tmp_path):
    compile_checks(tmp_path, '''#include "battery_level.h"
static_assert(batteryReadingChanged(4102,4103,4128), "95 to 100 must redraw within a voltage bucket");
static_assert(batteryReadingChanged(4103,4102,4128), "100 to 95 must redraw too");
static_assert(batteryReadingChanged(3919,3920,4200), "Visible voltage changes must redraw");
static_assert(!batteryReadingChanged(4103,4104,4128), "Invisible ADC noise need not redraw");
''')
