import json
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from jarvis import comedy, comedy_probe, ghost, studio, runtime as rt


def turn(text, **kwargs):
    return ghost.config({"id": "00000000-0000-4000-8000-000000000005",
                         "text": text, "persona": "prompter", "sarcasm": 5, **kwargs})


class Setups(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = []
        self.inside = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "fieldset":
            self.inside = attrs.get("id") == "setups"
        if self.inside and tag == "button" and attrs.get("type") == "button":
            self.values.append(attrs["value"])

    def handle_endtag(self, tag):
        if tag == "fieldset":
            self.inside = False


class PrompterTests(unittest.TestCase):
    def test_every_dashboard_setup_gets_one_distinct_beat(self):
        deck = Setups()
        deck.feed((rt.ROOT / "web/index.html").read_text())
        self.assertEqual(deck.values, [text for _, text in comedy_probe.PROMPTER[:7]])
        cues = set()
        for text in deck.values:
            c = turn(text)
            self.assertEqual(ghost.turn_kind(c), "banter", text)
            payload, observation = ghost.prepare(c)
            self.assertIsNone(observation)
            self.assertNotIn("tools", payload)
            system, user = payload["messages"]
            self.assertEqual(user["content"], studio.scene(text, "prompter", "banter", "D"))
            self.assertEqual(c["text"], text)
            self.assertIn(comedy.DELIVERY, system["content"])
            matched = [cue for _, _, cue in studio.SCENES if cue in system["content"]]
            self.assertEqual(len(matched), 1, text)
            cues.update(matched)
        self.assertEqual(len(cues), len(deck.values))

    def test_context_boundaries(self):
        for text, kind in (("What is Git?", "technical"), ("What’s Git!", "technical"),
                           ("Explain how to swarm it.", "technical"),
                           ("Swarm it! CPU usage?", "telemetry"),
                           ("Can you run my swarm?", "capabilities"),
                           ("Swarm it! Emergency!", "urgent")):
            c = turn(text, callbacks=True, recent=comedy_probe.STUDIO)
            self.assertEqual(ghost.turn_kind(c), kind)
            payload, _ = ghost.prepare(c, observation={})
            self.assertNotIn("fictional AI game studio", payload["messages"][0]["content"])
            if kind == "urgent":
                self.assertNotIn("sandwich", str(payload))
                self.assertNotIn("Generational Prompter", str(payload))
        self.assertEqual(ghost.turn_kind(turn("What is Git?", persona="australian")), "banter")
        self.assertIn("frantic", ghost.prompt(turn("What is git, what is git?")))
        self.assertIn("understated", ghost.prompt(turn("Swarm it!", sarcasm=2)))
        self.assertIn("No sarcasm", ghost.prompt(turn("Swarm it!", sarcasm=0)))
        for settings in ({"sarcasm": 0}, {"boot": True}, {"persona": "australian"}):
            self.assertNotIn("fictional AI game studio", ghost.prompt(turn("Swarm it!", **settings)))
        quiet = ghost.prompt(turn("Swarm it and shut up!"))
        self.assertIn(comedy.QUIET_CUE, quiet)
        self.assertNotIn("staffing plan", quiet)

    def test_single_and_stream_choose_same_direction(self):
        for text in ("What is Git?", "What is Git? What is Git?", "Swarm it!"):
            with patch.object(rt, "model_identity", return_value="digest"), \
                 patch.object(rt, "api", return_value={"message": {"content": "Fixture."}}):
                single = rt.chat(text, persona="prompter", sarcasm=5)
            payload, _ = ghost.prepare(turn(text))
            self.assertEqual(single["prompt"]["messages"], payload["messages"])

    def test_probe_pairs_synthetic_context_without_history(self):
        def stream(c, event, **kwargs):
            self.assertEqual(c["persona"], "prompter")
            self.assertFalse(kwargs["persist"])
            self.assertEqual(c["recent"], comedy_probe.STUDIO if c["callbacks"] else [])
            yield {"type": "delta", "text": "Fixture."}
            yield {"type": "done", "route": ghost.turn_kind(c), "model_digest": "test", "memory_saved": False}

        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
             patch.object(rt, "model_identity", return_value="test"), \
             patch.object(ghost, "database", side_effect=AssertionError), \
             patch.object(ghost, "stream", side_effect=stream):
            out = Path(tmp) / "observed"
            comedy_probe.probe(out, suite="prompter")
            rows = json.loads((out / "observations.json").read_text())
            self.assertEqual(len(rows), 24)
            self.assertEqual([r["callbacks"] for r in rows], [False, True] * 12)
            self.assertTrue(all(r["semantic_review"] == "NOT_REVIEWED" for r in rows))
            self.assertEqual((out / "SHA256SUMS").read_text().split()[0], rt.digest(out / "observations.json"))
