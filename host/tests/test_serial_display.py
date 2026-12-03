"""USB snapshot selection and framing regressions, independent of hardware."""
import json
import unittest

from agent_pets_habitat.serial_display import DisplayState, DisplayUpdates, display_snapshot
from agent_pets_habitat.hid_display import fragments


class SerialDisplayTests(unittest.TestCase):
    def test_reconnect_with_same_revision_resyncs_without_wake(self):
        snap = {"version": 1, "type": "snapshot", "sequence": 42, "sessions": []}
        first, reconnect = DisplayState(), DisplayState()
        first.apply(snap)
        reconnect.apply(snap)
        self.assertEqual(first.activity_token, reconnect.activity_token)
        updates = DisplayUpdates()
        self.assertEqual(json.loads(updates.next_record(first, 0))["type"], "snapshot")
        updates.accepted(first)
        self.assertIsNone(updates.next_record(first, 1))
        heartbeat = updates.next_record(first, 2)
        self.assertEqual(json.loads(heartbeat)["hb"], first.activity_token)
        self.assertEqual(len(list(fragments(heartbeat, 0xffffffff))), 1)
        updates.accepted(first)
        first.apply(snap)
        self.assertEqual(json.loads(updates.next_record(first, 2.1))["type"], "snapshot")
        self.assertEqual(first.activity_token, reconnect.activity_token)

    def test_heartbeat_rejection_resyncs_and_detects_old_firmware(self):
        state = DisplayState()
        state.apply({"version": 1, "type": "snapshot", "sequence": 1, "sessions": []})
        updates = DisplayUpdates()
        updates.next_record(state, 0)
        updates.accepted(state)
        updates.next_record(state, 2)
        updates.accepted(state)  # This board supports compact heartbeats.
        self.assertIn("hb", json.loads(updates.next_record(state, 4)))
        self.assertTrue(updates.resync_after_rejection())
        self.assertIn("sessions", json.loads(updates.next_record(state, 4.1)))
        updates.accepted(state)
        self.assertIn("hb", json.loads(updates.next_record(state, 6.2)))
        self.assertTrue(updates.resync_after_rejection())  # Old firmware rejects the probe.
        for instant in (6.3, 8.4, 10.5):
            self.assertIn("sessions", json.loads(updates.next_record(state, instant)))
            updates.accepted(state)

    def test_hidden_alert_is_promoted_and_snapshot_is_complete(self):
        sessions = [{"id": str(i), "order": i, "activity": "editing", "attention": attention}
                    for i, attention in enumerate(("none", "ready", "none", "approval"))]
        first = json.loads(display_snapshot({"version": 1, "type": "snapshot", "sessions": sessions}))
        self.assertEqual([s["id"] for s in first["sessions"]], ["0", "1", "3"])
        self.assertEqual(first["total"], 4)
        self.assertEqual(first["sessions"][0]["helpers"], 0)
        empty = json.loads(display_snapshot({"version": 1, "type": "snapshot", "sessions": []}))
        self.assertEqual(empty["sessions"], [])
        self.assertEqual(empty["total"], 0)

    def test_turns_keep_pet_identity_and_positions_for_both_harnesses(self):
        state = DisplayState()
        sessions = [
            {"id": "codex:chat", "order": 94, "activity": "editing", "attention": "none"},
            {"id": "claude:chat", "order": 96, "activity": "idle", "attention": "ready"},
        ]
        state.apply({"version": 1, "type": "snapshot", "sequence": 1, "sessions": sessions})
        expected = [(s["id"], s["order"]) for s in sessions]
        sequence = 1
        for source in ("codex", "claude", "codex", "claude"):
            session = next(s for s in sessions if s["id"].startswith(source + ":"))
            for attention in ("none", "approval", "ready"):
                sequence += 1
                state.apply({"version": 1, "type": "update", "sequence": sequence,
                             "session": dict(session, attention=attention)})
                self.assertEqual([(s["id"], s["order"]) for s in json.loads(state.record())["sessions"]], expected)

    def test_identity_cannot_break_newline_framing(self):
        session = {"id": "codex:a\n雪", "order": 0, "activity": "idle", "attention": "none", "helpers": 2}
        record = display_snapshot({"version": 1, "type": "snapshot", "sessions": [session]})
        self.assertEqual(record.count(b"\n"), 1)
        self.assertEqual(json.loads(record)["sessions"][0], session)
        session["id"] = "x" * 4096
        with self.assertRaises(ValueError):
            display_snapshot({"version": 1, "type": "snapshot", "sessions": [session]})

    def test_unknown_protocol_is_rejected(self):
        with self.assertRaises(ValueError):
            display_snapshot({"version": 2, "type": "snapshot", "sessions": []})

    def test_live_reactions_are_acknowledged_once_and_snapshot_recovers(self):
        state = DisplayState()
        session = {"id": "codex:a", "order": 0, "activity": "editing", "attention": "none",
                   "helpers": 1, "active_calls": 2}
        state.apply({"version": 1, "type": "snapshot", "sequence": 8, "sessions": [session]})
        state.apply({"version": 1, "type": "update", "sequence": 9, "session": session, "moment": "setback"})
        state.apply({"version": 1, "type": "update", "sequence": 10, "session": session})
        wire = json.loads(state.record())["sessions"][0]
        self.assertEqual((wire["moment"], wire["moment_token"], wire["active_calls"]), ("setback", 9, 2))
        state.acknowledge()
        self.assertNotIn("moment", json.loads(state.record())["sessions"][0])
        state.apply({"type": "offline"})
        self.assertFalse(state.online)
        state.apply({"version": 1, "type": "snapshot", "sequence": 1, "sessions": []})
        self.assertTrue(state.online)
        self.assertEqual(json.loads(state.record())["sessions"], [])

    def test_duplicate_updates_do_not_replay_reactions(self):
        state = DisplayState()
        session = {"id": "s", "order": 0, "activity": "idle", "attention": "ready"}
        state.apply({"version": 1, "type": "snapshot", "sequence": 1, "sessions": [session]})
        event = {"version": 1, "type": "update", "sequence": 2, "session": session, "moment": "completed"}
        state.apply(event)
        state.acknowledge()
        state.apply(event)
        self.assertNotIn("moment", json.loads(state.record())["sessions"][0])
