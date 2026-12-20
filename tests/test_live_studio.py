"""Synthetic lines test turn boundaries and routing, never comedy quality."""
import io
import itertools
import json
import threading
import unittest
import uuid
from unittest.mock import patch

from jarvis import ghost, live_studio as live, runtime as rt, studio_check

SETUP = "Management spent the entire budget on a single checkbox."
FIRST = "Get me three more ticks by lunch."
LAST = "The fourth tick just ate payroll."
COVER = "Put their salaries under interface design."


class LiveStudioTests(unittest.TestCase):
    def setUp(self):
        self.event = threading.Event()
        self.obj = dict(id=str(uuid.uuid4()), text=SETUP)
        self.enterContext(patch.object(rt, "ALLOW_UNHINGED", True))
        self.identify = self.enterContext(patch.object(rt, "model_identity", side_effect=lambda p: p+"-digest"))
        self.read = self.enterContext(patch.object(ghost, "conditioning", side_effect=AssertionError))
        self.save = self.enterContext(patch.object(ghost, "save"))

    def perform(self, **kw):
        return live.perform(live.config({**self.obj, **kw}), self.event)

    def test_four_casts_all_styles_and_cover(self):
        for director, employee in itertools.product(("stock", "unhinged"), repeat=2):
            for style in live.STYLES:
                with patch.object(live, "draw", side_effect=[FIRST, LAST, COVER]) as draw:
                    frames = list(self.perform(style=style, director=director, employee=employee, cover=True))
                self.assertEqual([f["profile"] for f in frames[:-1]], [director, employee, director])
                self.assertEqual([f["speaker"] for f in frames[:-1]], ["director", "employee", "director"])
                self.assertEqual(frames[-1]["draws"], 3)
                self.assertFalse(frames[-1]["memory_saved"])
                for i, frame in enumerate(frames[:-1]):
                    body = draw.call_args_list[i].args[0]
                    self.assertEqual(frame["model_digest"], frame["profile"]+"-digest")
                    self.assertEqual(body["model"], rt.model_name(frame["profile"]))
                    self.assertNotIn("tools", body)
                    self.assertFalse(body["think"])
                    self.assertIn(live.DIRECTIONS[("director",style,"cover")[i]], body["messages"][0]["content"])
                    history = json.loads(body["messages"][1]["content"])["dialogue"]
                    self.assertEqual([a["line"] for a in history], [FIRST, LAST][:i])
        self.save.assert_not_called()
        self.read.assert_not_called()

    def test_fresh_incident_precedes_director(self):
        with patch.object(live, "draw", side_effect=[SETUP, FIRST, LAST]) as draw:
            frames = list(self.perform(fresh=True, text="", director="unhinged"))
        self.assertEqual(frames[0]["speaker"], "incident")
        self.assertEqual(frames[0]["profile"], "unhinged")
        self.assertEqual(json.loads(draw.call_args_list[1].args[0]["messages"][1]["content"])["incident"], SETUP)
        self.assertEqual(frames[-1]["lines"], 2)

    def test_bounded_retry_never_forwards_held_takes(self):
        with patch.object(live, "draw", side_effect=["Tick.", FIRST, FIRST, "I ran the code."]):
            frames = list(self.perform(cover=True))
        self.assertEqual([f["type"] for f in frames], ["scene", "incomplete"])
        self.assertEqual(frames[0]["take"], 2)
        self.assertEqual(frames[1]["speaker"], "employee")
        self.assertNotIn("text", frames[1])
        self.assertEqual(frames[1]["draws"], 4)

    def test_optional_cover_hold_keeps_the_exchange_and_accounts_for_both_retries(self):
        identities = {"stock":"stock-digest", "unhinged":"unhinged-digest"}
        for employee in identities:
            data = dict(director="unhinged", employee=employee, cover=True)
            with patch.object(live, "draw", side_effect=[FIRST, LAST, "Rejected.", "Rejected."]):
                frames = list(self.perform(**data))
            self.assertEqual([f["type"] for f in frames], ["scene", "scene", "done"])
            self.assertEqual([f["text"] for f in frames[:-1]], [FIRST, LAST])
            self.assertNotIn("Rejected.", json.dumps(frames))
            end = frames[-1]
            self.assertEqual((end["lines"], end["draws"]), (2, 4))
            self.assertEqual(end["held_cover"]["attempts"], 2)
            self.assertTrue(studio_check.check(data, frames, identities))
            self.assertFalse(studio_check.check(dict(data, cover=False), frames, identities))
            for bad in (dict(draws=2), dict(lines=3), dict(held_cover=None),
                        dict(held_cover=dict(end["held_cover"], model_digest="changed")),
                        dict(held_cover=dict(end["held_cover"], attempts=1))):
                self.assertFalse(studio_check.check(data, frames[:-1]+[{**end, **bad}], identities))
            del end["held_cover"]
            self.assertFalse(studio_check.check(data, frames, identities))
        self.save.assert_not_called()

    def test_only_the_optional_closing_line_can_be_skipped(self):
        for takes, role in ((["No.", "No."], "director"), ([FIRST, "No.", "No."], "employee")):
            with patch.object(live, "draw", side_effect=takes):
                end = list(self.perform(cover=True))[-1]
            self.assertEqual((end["type"], end["speaker"]), ("incomplete", role))
            self.assertNotIn("held_cover", end)
        with patch.object(live, "draw", side_effect=[FIRST, LAST, RuntimeError("offline")]):
            self.assertRaises(RuntimeError, list, self.perform(cover=True))
        with patch.object(live, "draw", side_effect=[FIRST, LAST, "No.", COVER]):
            frames = list(self.perform(cover=True))
        self.assertEqual(frames[-2]["text"], COVER)
        self.assertEqual(frames[-1]["lines"], 3)
        self.assertNotIn("held_cover", frames[-1])

    def test_prefer_statement_keep_valid_backup(self):
        for retry, chosen in ((LAST, LAST), ("Employee: Some extra salary.", "Did you budget for wages?")):
            with patch.object(live, "draw", side_effect=[FIRST, "Did you budget for wages?", retry]):
                frames = list(self.perform())
            self.assertEqual(frames[1]["text"], chosen)
            self.assertEqual(frames[-1]["draws"], 3)

    def test_cancel_between_actors_and_during_draw(self):
        with patch.object(live, "draw", return_value=FIRST) as draw:
            stream = self.perform()
            self.assertEqual(next(stream)["text"], FIRST)
            self.event.set()
            self.assertRaises(ghost.Cancelled, next, stream)
            draw.assert_called_once()
        self.event.clear()
        with patch.object(live, "draw", side_effect=lambda *args: self.event.set() or FIRST):
            self.assertRaises(ghost.Cancelled, next, self.perform())

    def test_profile_gate_and_changes_fail_closed(self):
        with patch.object(rt, "ALLOW_UNHINGED", False):
            self.assertRaises(rt.ProfileUnavailable, self.perform, employee="unhinged")
        for bad in (dict(cover=1), dict(style="unknown"), dict(employee="remote"), dict(fresh=True),
                    dict(text="", fresh=True, sarcasm=0), dict(memory=True), dict(recent=[]), dict(tools=[])):
            self.assertRaises(ValueError, self.perform, **bad)
        self.identify.side_effect = ["before", "before", "after"]
        with patch.object(live, "draw", return_value=FIRST):
            self.assertRaises(RuntimeError, next, self.perform())

    def test_bypasses_use_isolated_stock_without_cast_inference(self):
        for text, route in (("Emergency! Someone is unresponsive.", "urgent"), ("What is Git?", "technical"),
                            ("Can you run code?", "capabilities"), ("Show GPU usage", "telemetry"),
                            (SETUP, "direct")):
            with patch.object(ghost, "stream", return_value=[]) as normal:
                list(self.perform(text=text, sarcasm=0 if route=="direct" else 4,
                                  director="unhinged", employee="unhinged"))
            c = normal.call_args.args[0]
            self.assertEqual(ghost.turn_kind(c), route)
            self.assertEqual(c["profile"], "stock")
            self.assertFalse(c["memory"] or c["callbacks"])
            self.assertEqual(normal.call_args.kwargs, dict(mode="isolated", persist=False))
        self.identify.assert_not_called()

    def test_solo_only_saves_accepted_line_with_consent(self):
        self.read.side_effect = None
        self.read.return_value = []
        c = ghost.config(dict(self.obj, persona="subagent", memory=True))
        with patch.object(live, "draw", side_effect=["Tick.", LAST]) as draw:
            frames = list(live.chat(c, self.event))
        self.assertIn(live.DIRECTIONS["disgruntled"], draw.call_args.args[0]["messages"][0]["content"])
        self.assertTrue(frames[-1]["memory_saved"])
        self.save.assert_called_once_with(SETUP, LAST, bucket=ghost.scope(c))
        with patch.object(ghost, "stream", return_value=[]) as normal:
            for change in (dict(persona="australian"), dict(text="Shut up"), dict(text="Explain Git")):
                list(live.chat({**c, **change}, self.event))
            self.assertEqual(normal.call_count, 3)

    def test_stream_only_accepts_complete_content(self):
        def read(*frames):
            data = b"".join(json.dumps(f).encode()+b"\n" for f in frames)
            with patch.object(rt.OPENER, "open", return_value=io.BytesIO(data)):
                return live.draw(dict(model=rt.MODEL), self.event)
        chunk = dict(message=dict(thinking="private", content=FIRST))
        self.assertEqual(read(chunk, dict(done=True, done_reason="stop")), FIRST)
        self.assertEqual(read(chunk, dict(done=True, done_reason="length")), "")
        self.assertRaises(RuntimeError, read, chunk)
        self.assertRaises(RuntimeError, read, dict(error="failure"))


    def test_reject_copied_cues_and_scripted_dialogue(self):
        for raw in (live.DIRECTIONS["literal"].split(". ")[0], "Director: New policy. Employee: Fine.",
                    "I made three copies. Employee: New policy.", "They said <think>no way</think>"):
            self.assertFalse(live.eligible(raw, "employee", SETUP, [], live.DIRECTIONS["literal"]))
        self.assertTrue(live.copied("Management spent the entire budget on a single tick.", SETUP))

    def test_smoke_requires_complete_correct_cast_and_consistent_draws(self):
        data = dict(self.obj, director="stock", employee="unhinged", cover=False)
        with patch.object(live, "draw", side_effect=[FIRST, LAST]):
            frames = list(self.perform(**data))
        identities = {"stock":"stock-digest","unhinged":"unhinged-digest"}
        self.assertTrue(studio_check.check(data, frames, identities))
        self.assertFalse(studio_check.check(data, frames[:-1], identities))
        self.assertFalse(studio_check.check(dict(data, employee="stock"), frames, identities))
        self.assertFalse(studio_check.check(data, frames, dict(identities, stock="changed")))
        frames[-1]["draws"] = 7
        self.assertFalse(studio_check.check(data, frames, identities))
