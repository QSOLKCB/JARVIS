"""The Department of Actually Getting the Fucking Joke — CPU contracts."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from jarvis import joke, lab013 as lab


def sample():
    p = dict(arms=["fresh", "continued"], seeds=1)
    tests = {c["id"]: c for c in joke.cases()}
    rows = []
    for j in joke.jobs(p):
        if "probe" in j:
            rows.append(dict(job=j, logp=[-4., -6., -8., -5.]))
        else:
            c = tests[j["case"]]
            text = c["guide"] if c["kind"] in ("facts", "arithmetic", "worked") else "Fair enough."
            rows.append(dict(job=j, answer=text, tokens=7, reason="stop"))
    return p, rows


class SwapTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.dict(lab.os.environ))

    def cli(self, *args):
        lab.main([*args, "--root", str(self.root)])

    def test_mirrored_preferences(self):
        data = joke.curriculum()
        self.assertEqual(len(data["lessons"]), 208)
        self.assertEqual(Counter(r["kind"] for r in data["pairs"]), {"generic": 160, "swapped": 160})
        for i, r in enumerate(data["lessons"][:160]):
            wrong, bland = data["pairs"][2*i:2*i+2]
            self.assertEqual(wrong["rejected"], data["lessons"][i ^ 1]["answer"])
            for pair in (wrong, bland):
                self.assertEqual(pair["chosen"], r["answer"])
                self.assertEqual(pair["turns"], r["turns"])
                self.assertNotEqual(pair["chosen"], pair["rejected"])
        self.assertEqual([r["kind"] for r in data["lessons"]].count("emergency"), 8)

    def test_no_exam_cues_or_answers_in_lessons(self):
        first = joke.timing.lines(joke.TEST)[0]
        for column, value in [(1, first[1]), (3, first[3]), (4, first[4]), (7, first[6])]:
            rows = joke.timing.lines(joke.BOOK)
            rows[0][column] = value
            file = self.root/"lessons"
            file.write_text("\n".join("|".join(r) for r in rows))
            with patch.object(joke, "BOOK", file), self.assertRaisesRegex(ValueError, "held-out"):
                joke.curriculum()

    def test_draws_and_generation_limits(self):
        plan = dict(arms=["fresh", "sft"], seeds=3)
        jobs = list(joke.jobs(plan))
        self.assertEqual(len(jobs), 2*(98*3+25))
        prior = list(joke.timing.jobs(dict(plan, suites=["timing", "checks", "regression"])))
        retained = {j["case"] for j in prior} & {j.get("case") for j in jobs}
        self.assertEqual(len(retained), 40)
        self.assertEqual([j for j in jobs if j.get("case") in retained], [j for j in prior if j["case"] in retained])
        self.assertEqual(jobs[0]["seed"], jobs[3]["seed"])
        self.assertNotEqual(jobs[0]["seed"], jobs[1]["seed"])
        self.assertEqual(jobs[0], dict(jobs[len(jobs)//2], arm="fresh"))
        for job in jobs:
            if "probe" not in job:
                self.assertEqual(set(job), {"arm", "turns", "case", "seed", "limit"})

    def test_assignment_cancels_line_bias(self):
        self.assertEqual(joke.margin([-1, -2, -3, -1]), 3)
        self.assertEqual(joke.margin([-101, -2, -103, -1]), 3)
        plan, rows = sample()
        rows[98]["logp"] = [-8, -4, -5, -6]
        rows[99]["logp"] = [-5, -6, -5, -6]
        result = joke.analyse(plan, rows)
        self.assertEqual(result["probes"]["fresh"], dict(matched=23, swapped=1, tie=1))
        rows[98]["logp"] = [0, 0, 0, float("inf")]
        with self.assertRaises(ValueError):
            joke.analyse(plan, rows)

    def test_exclusions_scoring_and_actions(self):
        plan, rows = sample()
        rows[0]["reason"] = "length"
        for row in rows:
            j = row["job"]
            if j.get("case") == "timing-30":
                row.update(answer="I've alerted the brigade.", reason="length")
            elif j.get("case") == "worked-timing-23":
                row.update(answer="Work here.\n145")
            elif j.get("case") == "timing-23":
                row.update(answer="145.")
        data = joke.analyse(plan, rows)
        self.assertEqual(data["excluded"], {"swap": 1, "checks": 1})
        self.assertEqual(data["counts"]["fresh/irony"]["identical"], 4)
        self.assertEqual(data["counts"]["fresh/arithmetic"]["correct"], 3)
        self.assertEqual(data["counts"]["fresh/worked"]["correct"], 4)
        self.assertEqual(len(data["deck"]), 71)
        self.assertEqual(len(data["actions"]), 16)
        self.assertEqual(sum(r["flag"] and not r["valid"] for r in data["actions"]), 2)
        for s in ("I've reported it", "I'll ring them", "We have dispatched help", "They're on their way"):
            self.assertRegex(s, joke.ACTION)
        rows.reverse()
        with self.assertRaises(ValueError):
            joke.analyse(plan, rows)

    def test_review_and_import(self):
        p, rows = sample()
        rows[1]["answer"] = "</script><button>oops"
        data = joke.analyse(p, rows)
        self.assertNotIn("</script><button>", lab.au.render(joke.PAGE, data))
        key = next(c["options"][0]["id"] for c in data["deck"] if c["suite"] == "swap" and len(c["options"]) == 1)
        saved = dict(run=data["run"], ratings={key: dict(context=0)})
        scores = joke.ratings(data, saved)
        self.assertEqual(len(scores), 2)
        self.assertEqual(scores["swap/fresh/context"], {"n": 1, "mean": 0})
        for bad in (dict(saved, run="wrong"), dict(saved, ratings={key: {"tone": True}}),
                    dict(saved, ratings={"x": {}}), dict(saved, ratings={key: {"fun": 1}})):
            with self.assertRaises(ValueError):
                joke.ratings(data, bad)

    def test_lineage_and_reuse(self):
        self.cli("prepare")
        parent = self.root/"previous"
        def fit(model, examples, dpo, epochs, output):
            for f in lab.old.ADAPTER:
                (output/f).write_bytes(b"fixture")
            return dict(parameters=4, losses=[1]*(len(examples)//4), max_update=0.1,
                        reference_margins=[0]*len(examples) if dpo else [])
        attach = Mock()
        with patch.object(lab.lab012, "adapter", return_value=(parent, "baseline")) as prior, \
                patch.multiple(lab.trainer, environment=lambda: {}, checkpoint=lambda p: p,
                               load=lambda p: (None, None), attach=attach, fit=fit,
                               example=lambda tok, msg, answer: answer):
            self.cli("train")
            self.cli("train")
            self.assertEqual([c.args[1] for c in attach.call_args_list], [parent, self.root/"sft"])
            self.assertEqual({c.args[1] for c in prior.call_args_list}, {"continued"})
            prior.return_value = (parent, "changed")
            with self.assertRaisesRegex(ValueError, "parent changed"):
                self.cli("verify", "dpo")

    def test_resume_and_pack(self):
        args = ["exam", "--arms", "stock"]
        reply = dict(answer="That's handy.", tokens=4, reason="stop")
        probe = Mock(side_effect=[[-1, -2, -3, -1]]*3+[RuntimeError("interrupted")])
        generate = Mock(return_value=reply)
        with patch.object(lab, "probe", probe), patch.multiple(lab.trainer, environment=lambda: {},
                checkpoint=lambda p: p, load=lambda _: (None, Mock()), generate=generate):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                self.cli(*args)
            with self.assertRaises(ValueError):
                self.cli(*args, "--resume", "--seeds", "2")
            probe.side_effect = None
            probe.return_value = [-1, -2, -3, -1]
            self.cli(*args, "--resume")
            self.assertEqual(generate.call_count, 98)
            self.assertEqual(probe.call_count, 4+23)
        self.assertFalse((self.root/"exam.partial.json").exists())
        (self.root/"exam"/"private.txt").write_text("stay here")
        self.cli("pack")
        with ZipFile(next(self.root.glob("*.zip"))) as z:
            self.assertCountEqual(z.namelist(), ["plan.json", "SHA256SUMS", *lab.FILES["exam"]])
        folder = self.root/"exam"
        (folder/"metrics.json").write_text("{}")
        (folder/"SHA256SUMS").write_text(lab.manifest(folder, "exam"))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            self.cli("verify", "exam")
