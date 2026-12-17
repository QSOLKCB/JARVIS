"""Offline LAB-006 contracts. Synthetic replies exercise collection without inference."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jarvis import lab003, lab005, lab006 as lab, runtime as rt, sermon, variety as v


def line(text):
    return v.candidate(dict(seed=42, case="sauce", issue="", answer=text), sermon.CASES["sauce"][0])


def fixture():
    spec = dict(models={"stock": "stock", "trial14": "trial14"}, systems={"test": "", "control": ""},
                prompts={k: x[0] for k, x in sermon.CASES.items()}, seeds=list(range(42, 50)),
                temperatures=[0.7], order_seed=706)
    rows = [dict(zip(lab003.FIELDS, job), answer="Waste of time.", issue="") for job in lab.schedule(spec)]
    return spec, rows


class Variety(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(rt, "MODEL", "qwen3:8b"))
        self.api = self.enterContext(patch.object(rt, "api", side_effect=AssertionError("Unexpected API")))
        self.enterContext(redirect_stdout(StringIO()))
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_plan_gates_and_seeds(self):
        with patch.object(rt, "ALLOW_UNHINGED", False):
            self.assertEqual(len(lab.schedule(lab.design())), 2560)
            with self.assertRaises(rt.ProfileUnavailable):
                lab.design(both=True)
        with patch.object(rt, "ALLOW_UNHINGED", True):
            full = lab.design(both=True)
        self.assertEqual(len(lab.schedule(full)), 5120)
        preview = lab.design(audition=True)
        self.assertEqual(len(lab.schedule(preview)), 96)
        self.assertTrue(set(preview["prompts"]).isdisjoint(full["prompts"]))
        with self.assertRaisesRegex(ValueError, "multiples"):
            lab.design(seeds=6)
        cells = list(v.order(full))
        self.assertEqual(cells, list(v.order(json.loads(lab.encode(full)))))
        self.assertEqual(len(cells), 80)
        self.assertEqual(len({(c, t, s) for c, t, seeds in cells for s in seeds}), 320)
        self.api.assert_not_called()

    def test_contributions_and_profanity_independence(self):
        short = line("JARVS: Mate, you’ve mortgaged the pie for sauce.")
        self.assertEqual(short["family"], "you")
        self.assertEqual(short["opening"], "you've mortgaged")
        self.assertEqual(v.score(short, [])["premise"], 6)
        repeat = v.score(short, [short])
        self.assertLess(repeat["vocative"], 0)
        self.assertLess(repeat["opening"], 0)
        self.assertLess(repeat["reuse"], v.score(short, [], 0)["reuse"])
        self.assertLess(v.score(line("That's funny because the sauce is extra."), [])["explanation"], 0)
        self.assertLess(v.score(line("G'day mate, how can I help?"), [])["delivery"], 0)
        self.assertLess(v.score(line("A pie.\nMore sauce."), [])["lines"], 0)
        self.assertEqual(v.score(line("What a fucking bargain."), []), v.score(line("What a lovely bargain."), []))
        self.assertTrue(line("What a fucking bargain.")["strong"])

    def test_isolated_windows_ties_and_order(self):
        spec, rows = fixture()
        m = v.analyse(spec, rows)
        self.assertEqual(m, v.analyse(spec, rows[::-1]))
        self.assertEqual(m["all"]["valid"], 64)
        self.assertEqual(m["all"]["changed"], 0)
        self.assertEqual(m["all"]["uniform"], 64)
        self.assertEqual(m["all"]["first"]["repeats"], 60)
        for i, pool in enumerate(m["pools"]):
            self.assertEqual(pool["pick"], 0)
            self.assertTrue(pool["tied"])
            self.assertEqual(pool["history"], list(range(max(i-i%16, i-8), i)))
            self.assertEqual(pool["takes"][0]["previous"], i-1 if i%16 else None)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            v.analyse(spec, rows[:-1]+rows[:1])

    def test_older_punchline_outside_recent_window(self):
        spec, rows = fixture()
        pattern = list(v.order(spec))
        for i, (case, temp, seeds) in enumerate(pattern):
            for r in rows:
                if r["case"] == case and r["seed"] in seeds:
                    r["answer"] = f"Another line {i}."
                    if i == 9 and r["seed"] == seeds[0]:
                        r["answer"] = "Another line 0!"
        p = v.analyse(spec, rows)["pools"][9]
        self.assertNotIn(0, p["history"])
        self.assertEqual(p["takes"][0]["previous"], 0)
        self.assertEqual(p["takes"][0]["points"]["reuse"], -10)
        self.assertFalse(p["first_repeat"])
        self.assertEqual(p["pick"], 1)

    def test_selection_is_causal_and_keeps_candidates(self):
        spec, rows = fixture()
        pools = v.analyse(spec, rows)["pools"]
        pool = pools[1]
        seed = pool["takes"][2]["seed"]
        for row in rows:
            if row["seed"] == seed and all(row[k] == pool[k] for k in ("model", "arm", "temp", "case")):
                row["answer"] = "Conveniently, nobody noticed."
        new = v.analyse(spec, rows)["pools"]
        self.assertEqual(pools[0], new[0])
        self.assertEqual(new[1]["pick"], 2)
        self.assertTrue(new[1]["changed"])
        self.assertEqual(new[1]["takes"][2]["raw"], "Conveniently, nobody noticed.")
        self.assertTrue(new[2]["first_repeat"])
        self.assertEqual(pools[16:], new[16:])

    def test_exclude_whole_pool_and_never_advance_history(self):
        spec, rows = fixture()
        for row in rows:
            if row["seed"] in (42, 46):
                row["answer"] = "JARVIS:" if row["seed"] == 42 else "..."
        result = v.analyse(spec, rows)
        self.assertTrue(all(p["pick"] is None and not p["history"] for p in result["pools"]))
        self.assertEqual(result["all"]["excluded"], 64)
        self.assertIsNone(result["all"]["first"]["median_words"])

    def test_interruption_resume_and_editor_tampering(self):
        out = self.root/"fresh"
        spec = dict(lab.design(audition=True), identity={"stock": {}})
        self.enterContext(patch.object(lab003, "identify", return_value=spec["identity"]))
        good = dict(model=rt.MODEL, done=True, done_reason="stop",
                    message=dict(role="assistant", content="</script> No thanks."))
        self.api.side_effect = [good, good, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            lab.collect(out, spec)
        prefix = (out/"answers.jsonl").read_bytes()
        self.assertEqual(len(prefix.splitlines()), 2)
        with self.assertRaisesRegex(ValueError, "Settings"):
            lab.collect(out, dict(spec, identity={}), resume=True)
        self.api.side_effect = [good]*94
        lab.collect(out, spec, resume=True)
        self.assertTrue((out/"answers.jsonl").read_bytes().startswith(prefix))
        self.assertIn(r"\u003c/script> No thanks.", (out/"report.html").read_text())
        with self.assertRaisesRegex(ValueError, "Already sealed"):
            lab.collect(out, spec, resume=True)
        self.api.reset_mock()
        lab.save(out/"metrics.json", "{}")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            lab.verify(out)
        lab.save(out/"SHA256SUMS", lab.manifest(out))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            lab.verify(out)
        self.api.assert_not_called()

    def test_offline_replay_is_standalone_and_read_only(self):
        old, new = self.root/"old", self.root/"new"
        spec = dict(lab005.design(audition=True), seeds=[42, 43, 44, 45], identity={"stock": {}})
        good = dict(model=rt.MODEL, done=True, done_reason="stop",
                    message=dict(role="assistant", content="One more ticket."))
        with patch.object(lab003, "identify", return_value=spec["identity"]), patch.object(rt, "api", return_value=good):
            lab005.collect(old, spec)
        before = lab003.manifest(old)
        lab.replay(old, new)
        self.assertEqual(before, lab003.manifest(old))
        for name in ("plan.json", "answers.jsonl"):
            self.assertEqual((old/name).read_bytes(), (new/name).read_bytes())
        with self.assertRaises(FileExistsError):
            lab.replay(old, old)
        lab.save(old/"summary.txt", "tampered")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            lab.replay(old, self.root/"bad")
        lab.verify(new)
        self.api.assert_not_called()
