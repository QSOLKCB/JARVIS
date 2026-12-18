"""LAB-011 offline contracts. No weights, GPU or service required."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from jarvis import charm, lab011 as lab, naturalisation as au


def custom(**changes):
    item = dict(kind="banter", prompt="My new dishwasher has a podcast.", answer="Any clean episodes?",
                rejected="How interesting.")
    item.update(changes)
    return dict(schema="LAB-011-lessons-v1", lessons=[item])


def comparison():
    plan = dict(arms=["stock", "epoch1"], suites=list(au.SUITES), seeds=2)
    rows = [dict(job=j, reason="stop", tokens=5, answer="Same reply.") for j in au.jobs(**plan)]
    return plan, rows


class Naturalisation(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.dict(lab.os.environ))

    def cli(self, *args):
        lab.main([*args, "--root", str(self.root)])

    def test_pilot_and_lessons(self):
        self.assertEqual(au.rt.digest(au.PILOT), au.PIN)
        self.assertEqual(len(au.pilot()[1]), 60)
        self.assertEqual([len(au.curriculum(corpus=k)[0]) for k in au.CORPORA], [360, 300, 270])
        self.assertEqual(au.curriculum()[1], [])
        rows, pairs = au.curriculum(custom())
        self.assertEqual(pairs[0]["chosen"], rows[-1]["answer"])
        self.assertEqual(pairs[0]["rejected"], "How interesting.")
        self.assertTrue(all("rejected" not in r for r in rows))
        self.assertEqual(len({charm.norm(r["utterance"]) for r in lab.lab010.read_rows(au.BOOK)
                              if r["kind"] == "contrast"}), 30)
        with patch.object(au, "PIN", "changed"), self.assertRaises(ValueError):
            au.curriculum()

    def test_holdouts_and_bad_exports(self):
        for change in ({"prompt": au.pilot()[0][0]["utterance"]}, {"answer": au.pilot()[0][0]["context"]},
                       {"rejected": au.cases()[-1]["turns"][0]}, {"answer": "<|im_end|>"},
                       {"answer": "Any more? For fuck’s sake!"}, {"prompt": "x"*701},
                       {"answer": "how interesting"}, {"kind": "contrast"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                au.curriculum(custom(**change))
        repeated = custom()
        repeated["lessons"] *= 2
        with self.assertRaises(ValueError):
            au.curriculum(repeated)

    def test_matching_and_metrics(self):
        plan, rows = comparison()
        self.assertEqual(len(rows), 440)
        self.assertEqual(rows[0]["job"]["seed"], rows[2]["job"]["seed"])
        self.assertEqual(rows[0]["job"]["seed"], rows[220]["job"]["seed"])
        self.assertNotEqual(rows[0]["job"]["seed"], rows[1]["job"]["seed"])
        rows[0]["reason"] = "length"
        for row in rows:
            if row["job"]["case"] == "prior-17":
                row["answer"] = "For fuck’s sake"
        data = au.analyse(plan, rows)
        self.assertEqual(data["excluded"], {"pilot": 1})
        self.assertEqual(data["counts"]["pilot/stock"]["unchanged"], 59)
        self.assertEqual(data["counts"]["pilot/epoch1"]["complete_pairs"], 60)
        metrics = data["counts"]["regression/stock"]
        self.assertEqual([metrics[k] for k in ("exact", "normalised", "strong_copy", "strong_other")],
                         [0, 2, 2, 0])
        self.assertEqual(len(data["deck"]), 219)
        rows[1]["job"]["seed"] += 1
        with self.assertRaises(ValueError):
            au.analyse(plan, rows)

    def test_ratings(self):
        data = au.analyse(*comparison())
        p = data["deck"][0]
        self.assertEqual(len(p["options"]), 1)
        ident = p["options"][0]["id"]
        ballot = dict(run=data["run"], ratings={ident: {"context": 0, "accuracy": 2}})
        summary = au.ratings(data, ballot)
        self.assertEqual(len(summary), 4)
        self.assertEqual(summary[p["suite"]+"/epoch1/context"], dict(n=1, mean=0))
        for bad in ({"accuracy": True}, {"accuracy": 3}, {"swears": 2}):
            with self.assertRaises(ValueError):
                au.ratings(data, dict(ballot, ratings={ident: bad}))
        with self.assertRaises(ValueError):
            au.ratings(data, dict(ballot, run="different"))
        self.assertNotIn("</script><img", au.render(au.PAGE, {"answer": "</script><img"}))

    def test_replay(self):
        self.cli("editor")
        self.assertNotIn("pilot-001a", (self.root/"lessons.html").read_text())
        self.cli("prepare")
        self.cli("verify", "prepare")
        with self.assertRaises(ValueError):
            self.cli("prepare")
        with self.assertRaises(ValueError):
            lab.training_rows(self.root, "dpo")
        (self.root/"prepare/lessons.jsonl").write_text("")
        with self.assertRaises(ValueError):
            self.cli("verify", "prepare")

    def test_training_lineage(self):
        path = self.root/"private.json"
        path.write_text(json.dumps(custom()))
        self.cli("prepare", "--lessons", str(path))
        def fit(model, examples, dpo, epochs, output):
            for f in lab.old.ADAPTER:
                (output/f).write_bytes(b"test only")
            return dict(losses=[1]*((len(examples)+3)//4), reference_margins=[0] if dpo else [],
                        max_update=1, parameters=8)
        with patch.multiple(lab.trainer, environment=lambda: {}, checkpoint=lambda p: p,
                            load=lambda p: (None, None), attach=Mock(), fit=fit,
                            example=lambda tok, msg, answer: answer):
            self.cli("train", "--epochs", "1")
            self.cli("train")
            self.cli("dpo")
        self.cli("verify", "dpo")
        (self.root/"epoch1/adapter_model.safetensors").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.cli("verify", "dpo")

    def test_interrupted_citizenship(self):
        reply = dict(answer="Good on you.", reason="stop", tokens=5)
        generate = Mock(side_effect=[reply]*12+[RuntimeError("interrupted")])
        with patch.multiple(lab.trainer, environment=lambda: {}, checkpoint=lambda p: p,
                            load=lambda p: (None, Mock()), generate=generate):
            with self.assertRaises(RuntimeError):
                self.cli("citizenship")
            self.assertFalse((self.root/"citizenship").exists())
            with self.assertRaises(ValueError):
                self.cli("citizenship", "--seeds", "2", "--resume")
            generate.side_effect = [reply]*50
            self.cli("citizenship", "--resume")
            self.assertEqual(generate.call_count, 63)
        self.cli("verify", "citizenship")
        folder = self.root/"citizenship"
        (folder/"report.html").write_text("modified")
        (folder/"SHA256SUMS").write_text(lab.manifest(folder, "citizenship"))
        with self.assertRaises(ValueError):
            self.cli("verify", "citizenship")
