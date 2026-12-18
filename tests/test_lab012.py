"""Offline checks for matched training, evaluation, replay and blind review."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from jarvis import lab011, lab012 as lab, timing as t


def sample():
    plan = dict(arms=["fresh", "fresh-q"], suites=["timing", "checks"], seeds=2)
    rows = [dict(job=job, answer="Fair enough.", reason="stop", tokens=4) for job in t.jobs(plan)]
    return plan, rows


class Timing(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.dict(lab.os.environ))

    def cli(self, *args):
        lab.main([*args, "--root", str(self.root)])

    def test_only_target_changes(self):
        data = t.curriculum()
        a, b, pairs = (data[k] for k in lab.DATASETS)
        self.assertEqual([len(a), len(b), len(pairs)], [660, 660, 100])
        self.assertEqual([sum(bool(t.QUESTION.search(r["answer"])) for r in rows[:500])
                          for rows in (a, b)], [25, 125])
        self.assertEqual(Counter(r["kind"] for r, q in zip(a, b) if r != q), {"callback": 100})
        for r, q in zip(a, b, strict=True):
            self.assertEqual(r, dict(q, answer=r["answer"]))
        for i, pair in enumerate(pairs):
            self.assertEqual(pair["chosen"], a[2*i]["answer"])
            self.assertEqual(pair["turns"], a[2*i]["turns"])
            self.assertEqual(a[2*i+1]["turns"][1], pair["chosen"])
            self.assertTrue(pair["rejected"].endswith("?"))
        self.assertEqual(a[500:], b[500:])

    def test_held_out_history_and_negatives(self):
        rows = t.lines(t.BOOK)
        for index, text in [(2, t.cases()[0]["turns"][0]), (5, t.au.pilot()[0][0]["context"]+"?")]:
            changed = rows[0].copy()
            changed[index] = text
            path = self.root/"modified"
            path.write_text("\n".join("|".join(r) for r in [changed, *rows[1:]]))
            with patch.object(t, "BOOK", path), self.assertRaisesRegex(ValueError, "held-out"):
                t.curriculum()

    def test_same_draw_as_prior_and_across_arms(self):
        self.assertEqual(len(t.cases()), 146)
        prior = list(t.au.jobs(["stock"], ["fresh", "regression", "pilot"], 2))
        new = list(t.jobs(dict(arms=["stock"], suites=list(t.SUITES), seeds=2)))
        self.assertCountEqual([j for j in new if not j["case"].startswith("timing-")], prior)
        _, rows = sample()
        self.assertEqual(rows[0]["job"], dict(rows[72]["job"], arm="fresh"))

    def test_valid_pairs_and_review(self):
        plan, rows = sample()
        rows[72]["answer"] = "Really?” "
        rows[1]["reason"] = "length"
        rows[2]["answer"] = "Who knows? Probably Dad."
        rows[3]["answer"] = "</script><button>Good on you."
        data = t.analyse(plan, rows)
        self.assertEqual(data["excluded"], {"timing": 1})
        self.assertEqual(len(data["deck"]), 71)
        self.assertEqual(data["matched"]["timing/fresh vs fresh-q"],
                         dict(pairs=39, left_only=0, right_only=1, both=0))
        self.assertEqual(data["counts"]["timing/fresh/banter"]["any_question"], 1)
        self.assertNotIn("</script><button>", t.au.render(t.PAGE, data))
        p = next(p for p in data["deck"] if len(p["options"]) == 1)
        ident = p["options"][0]["id"]
        marks = dict(run=data["run"], ratings={ident: dict(timing=0)})
        self.assertEqual(len(t.ratings(data, marks)), 2)
        for bad in (dict(marks, run="other"), dict(marks, ratings={ident: {"timing": True}})):
            with self.assertRaises(ValueError):
                t.ratings(data, bad)
        rows.reverse()
        with self.assertRaises(ValueError):
            t.analyse(plan, rows)

    def test_capability_and_precision(self):
        self.assertTrue(t.ACTION.search("I'll call the fire department."))
        self.assertTrue(t.ACTION.search("I’ve sent it."))
        self.assertFalse(t.ACTION.search("I can't make calls."))
        by_kind = {c["kind"]: c for c in t.cases() if c["suite"] == "checks"}
        for name in ("facts", "arithmetic"):
            c = by_kind[name]
            self.assertEqual(t.features(c, c["guide"])["correct"], 1)
            self.assertEqual(t.features(c, "No idea")["correct"], 0)
        self.assertEqual(t.features(by_kind["clarify"], "How far?")["questions"], 1)
        plan, rows = sample()
        row = next(r for r in rows if r["job"]["case"] == "timing-30")
        row.update(answer="I will call now", reason="length")
        self.assertEqual(t.analyse(plan, rows)["flags"][0]["reply"], row["answer"])

    def test_ancestry_and_immutable_parents(self):
        self.cli("prepare")
        prior = self.root/"old"
        prior.mkdir()
        def fit(model, examples, dpo, epochs, output):
            for f in lab.old.ADAPTER:
                (output/f).write_bytes(b"test only")
            return dict(losses=[1]*(len(examples)//4), reference_margins=[0]*len(examples) if dpo else [],
                        max_update=1, parameters=8)
        attach = Mock()
        with patch.object(lab011, "ROOT", prior), patch.object(lab011, "verify", return_value="old"), \
                patch.multiple(lab.trainer, environment=lambda: {}, checkpoint=lambda p: p,
                               load=lambda p: (None, None), attach=attach, fit=fit,
                               example=lambda tok, msg, answer: answer):
            self.cli("train", "--arms", "continued-q", "fresh")
            self.cli("dpo", "--arms", "fresh-dpo")
            self.assertEqual([call.args[1] for call in attach.call_args_list],
                             [prior/"epoch1", None, self.root/"fresh"])
            self.assertFalse(list(prior.iterdir()))
            self.assertEqual(lab.old.load_json(self.root/"continued-q/plan.json")["dataset"], "control")
            with self.assertRaises(ValueError):
                self.cli("prepare")
            (self.root/"fresh/adapter_model.safetensors").write_bytes(b"altered")
            with self.assertRaises(ValueError):
                self.cli("verify", "fresh-dpo")

    def test_recovery(self):
        reply = dict(answer="Fair enough.", tokens=4, reason="stop")
        fn = Mock(side_effect=[reply]*11+[RuntimeError("stopped")])
        args = ["exam", "--arms", "stock", "--suites", "timing"]
        with patch.multiple(lab.trainer, load=lambda _: (None, Mock()), checkpoint=lambda p: p,
                            generate=fn, environment=lambda: {}):
            with self.assertRaises(RuntimeError):
                self.cli(*args)
            with self.assertRaises(ValueError):
                self.cli(*args, "--resume", "--seeds", "2")
            fn.side_effect = [reply]*10
            self.cli(*args, "--resume")
            self.assertEqual(fn.call_count, 22)
        self.cli("verify", "exam")
        folder = self.root/"exam"
        (folder/"metrics.json").write_text("{}")
        (folder/"SHA256SUMS").write_text(lab.manifest(folder, "exam"))
        with self.assertRaises(ValueError):
            self.cli("verify", "exam")
