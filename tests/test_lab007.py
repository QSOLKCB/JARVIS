"""Synthetic LAB-007 contracts. No model downloads or live inference."""
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jarvis import lab003, lab005, lab006, lab007 as lab, runtime as rt, variety, writers


def fixture():
    spec = lab.design(both=True, seeds=4)
    spec["temperatures"] = [0.7]
    rows = [dict(zip(lab003.FIELDS, job), answer=f"{job[4]} wrote line {job[2]}.", issue="")
            for job in lab.schedule(spec)]
    return spec, rows


class Room(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(rt, "MODEL", "qwen3:8b"))
        self.enterContext(patch.object(rt, "ALLOW_UNHINGED", True))
        self.api = self.enterContext(patch.object(rt, "api", side_effect=AssertionError("Unexpected API")))

    def test_plans_and_gates(self):
        with patch.object(rt, "ALLOW_UNHINGED", False):
            with self.assertRaises(rt.ProfileUnavailable):
                lab.design(both=True)
        with self.assertRaisesRegex(ValueError, "multiples"):
            lab.design(seeds=5)
        full = lab.design(both=True)
        preview = lab.design(audition=True)
        self.assertEqual(len(lab.schedule(full)), 2560)
        self.assertEqual(len(lab.schedule(preview)), 48)
        self.assertEqual(preview["seeds"], list(range(142, 146)))
        self.assertTrue(set(full["seeds"]).isdisjoint(lab006.design()["seeds"]))
        self.assertTrue(set(preview["prompts"]).isdisjoint(full["prompts"]))
        self.assertEqual(set(full["systems"]), {"deadpan", "bureaucrat", "accountant", "contrarian"})
        self.assertEqual(len(set(full["systems"].values())), 4)
        self.assertEqual(full["options"], lab006.design()["options"])
        for job in lab.schedule(preview):
            request = lab003.request(preview, job)
            self.assertFalse(request["think"])
            self.assertEqual([m["content"] for m in request["messages"]],
                             [preview["systems"][job[4]], preview["prompts"][job[1]]])
        self.api.assert_not_called()

    def test_same_recordings_and_balanced_order(self):
        spec, rows = fixture()
        analysis = writers.analyse(spec, rows, writers.SYSTEMS)
        self.assertEqual(analysis, writers.analyse(spec, rows[::-1], writers.SYSTEMS))
        expected = Counter((r["model"], r["case"], r["temp"], r["seed"], r["arm"], r["answer"]) for r in rows)
        actual = {side: Counter() for side in writers.SIDES}
        position = defaultdict(Counter)
        for i, pair in enumerate(analysis["pools"]):
            a, b = pair["solo"], pair["room"]
            self.assertEqual([t["seed"] for t in a["takes"]], [t["seed"] for t in b["takes"]])
            self.assertEqual({t["writer"] for t in a["takes"]}, {pair["arm"]})
            self.assertEqual({t["writer"] for t in b["takes"]}, set(writers.SYSTEMS))
            for side in writers.SIDES:
                pool = pair[side]
                for j, t in enumerate(pool["takes"]):
                    actual[side][pair["model"], pair["case"], pair["temp"], t["seed"], t["writer"], t["raw"]] += 1
                    if side == "room":
                        position[pair["model"], pair["arm"], j][t["writer"]] += 1
                for h in pool["history"]:
                    self.assertLess(h, i)
                    other = analysis["pools"][h]
                    self.assertEqual((pair["model"], pair["arm"]), (other["model"], other["arm"]))
        self.assertEqual(actual["solo"], expected)
        self.assertEqual(actual["room"], expected)
        for counts in position.values():
            self.assertEqual(counts, Counter({w: 2 for w in writers.SYSTEMS}))

    def test_frozen_solo_editor_and_ties(self):
        spec, rows = fixture()
        solo = variety.analyse(spec, rows)["pools"]
        pairs = writers.analyse(spec, rows, writers.SYSTEMS)["pools"]
        for old, pair in zip(solo, pairs, strict=True):
            new = pair["solo"]
            self.assertEqual(new["pick"], old["pick"])
            self.assertEqual(new["history"], old["history"])
            self.assertEqual([t["points"] for t in new["takes"]], [t["points"] for t in old["takes"]])
        for row in rows:
            row.update(answer="Waste of time!")
        result = writers.analyse(spec, rows, writers.SYSTEMS)
        self.assertEqual(result["all"]["changed"], 0)
        for side in writers.SIDES:
            cell = result["all"][side]
            self.assertEqual(cell["shared"], 64)
            self.assertEqual(cell["phrases"]["waste of time"], dict(locked=64, selected=64))
            self.assertEqual(cell["collisions"], 16)
            self.assertTrue(all(p[side]["pick"] == 0 for p in result["pools"]))

    def test_each_shared_phrase_counts_one_group(self):
        spec, rows = fixture()
        for r in rows:
            r["answer"] = f"{r['arm']} unique {r['arm']} original {r['arm']} {r['seed']}."
        totals = writers.analyse(spec, rows, writers.SYSTEMS)["all"]
        self.assertEqual(totals["solo"]["shared"], 64)
        self.assertEqual(totals["room"]["shared"], 0)
        self.assertEqual(totals["room"]["four_starts"], 64)

    def test_incomplete_block_is_excluded_on_both_sides(self):
        spec, rows = fixture()
        rows[0].update(answer="JARVS:")
        result = writers.analyse(spec, rows, writers.SYSTEMS)
        self.assertEqual(result["all"]["excluded"], 4)
        self.assertEqual(result["cells"]["trial14"]["excluded"], 0)
        for side in writers.SIDES:
            skipped = {i for i, p in enumerate(result["pools"]) if p[side]["pick"] is None}
            self.assertEqual(len(skipped), 4)
            for pair in result["pools"]:
                self.assertTrue(skipped.isdisjoint(pair[side]["history"]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            writers.analyse(spec, rows[1:]+rows[1:2], writers.SYSTEMS)

    def test_interruption_resume_and_replay(self):
        spec = dict(lab.design(audition=True), identity={"stock": {}})
        out = self.root/"run"
        good = dict(model=rt.MODEL, done=True, done_reason="stop",
                    message=dict(role="assistant", content="One ticket. </script>"))
        with patch.object(lab003, "identify", return_value=spec["identity"]), patch.object(rt, "api") as api:
            api.side_effect = [good, good, KeyboardInterrupt()]
            with self.assertRaises(KeyboardInterrupt):
                lab.collect(out, spec)
            prefix = (out/"answers.jsonl").read_bytes()
            self.assertEqual(len(prefix.splitlines()), 2)
            with self.assertRaisesRegex(ValueError, "Settings"):
                lab.collect(out, dict(spec, identity={}), resume=True)
            api.side_effect = [good]*46
            lab.collect(out, spec, resume=True)
        self.assertTrue((out/"answers.jsonl").read_bytes().startswith(prefix))
        self.assertIn(r"ticket. \u003c/script>", (out/"report.html").read_text())
        lab.verify(out)
        with self.assertRaisesRegex(ValueError, "Already sealed"):
            lab.collect(out, spec, resume=True)
        lab.save(out/"metrics.json", "{}")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            lab.verify(out)
        lab.save(out/"SHA256SUMS", lab006.manifest(out))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            lab.verify(out)
        self.api.assert_not_called()

    def test_replay_from_either_archive_is_self_contained(self):
        old, six = self.root/"old", self.root/"six"
        spec = dict(lab006.design(audition=True), identity={"stock": {}})
        good = dict(model=rt.MODEL, done=True, done_reason="stop", message=dict(role="assistant", content="Ticket."))
        with patch.object(lab003, "identify", return_value=spec["identity"]), patch.object(rt, "api", return_value=good):
            lab006.collect(six, spec)
            lab005.collect(old, dict(spec, schema=lab005.SCHEMA, sources=lab005.sources(), order_seed=705))
        for prior, source in ((lab005, old), (lab006, six)):
            out = self.root/prior.SCHEMA
            before = lab003.manifest(source)
            lab.replay(source, out, prior)
            self.assertEqual(before, lab003.manifest(source))
            self.assertEqual((out/"answers.jsonl").read_bytes(), (source/"answers.jsonl").read_bytes())
            settings = json.loads((out/"study.json").read_bytes())
            self.assertEqual(settings["writers"], list(writers.ARCHIVE))
            self.assertIn("broadcaster proxy", (out/"summary.txt").read_text())
            self.assertEqual(json.loads((out/"metrics.json").read_bytes())["all"]["valid"], 12)
            lab.save(source/"summary.txt", "corrupt")
            with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
                lab.replay(source, self.root/"fail", prior)
            lab.verify(out)
        self.api.assert_not_called()
