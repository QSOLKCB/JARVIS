"""Offline contracts for the Rewrite Department. Fixtures never use private workshop data."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from jarvis import charm, charm_train as trainer, lab009 as old, lab010 as lab, rewrite
from jarvis.lab003 import encode, save


class Rewrite(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(lab.rt, "api", side_effect=AssertionError("Unexpected Ollama request")))
        self.source, self.root, self.path = tmp/"009", tmp/"010", tmp/"votes.json"
        parent = self.source/"sft"
        parent.mkdir(parents=True)
        for name in old.ADAPTER:
            save(parent/name, "fixture")
        plan, rows = old.inputs(SimpleNamespace(stage="sft", epochs=1), self.source)
        old.seal(parent, plan, rows, dict(losses=[1]*20, reference_margins=[], parameters=1, max_update=1))
        self.parent = old.adapter_id(parent, "sft")
        workshop = self.source/"workshop"
        workshop.mkdir()
        plan, _ = old.inputs(SimpleNamespace(stage="workshop"), self.source)
        jobs = charm.jobs("workshop", plan["arms"])
        records = [dict(job=j, answer=f"Take {i} </script>", reason="stop", tokens=4) for i, j in enumerate(jobs)]
        self.data = old.seal(workshop, plan, records)
        self.card = next(p for p in self.data["deck"] if p["kind"] == "callback")
        self.key = self.card["id"]
        self.others = [p for p in self.data["deck"] if p["id"] != self.key]
        votes = {p["id"]: v for p, v in zip(self.others, ["A", "B", "tie", "neither"])}
        self.saved = dict(run=self.data["run"], votes={**votes, self.key: "rewrite"},
                          marks={}, rewrites={self.key: "One original line."})
        save(self.path, encode(self.saved))

    def call(self, *args):
        lab.main([*args, "--root", str(self.root), "--source", str(self.source)])

    def test_lesson_and_two_losses_preserve_context(self):
        lessons, pairs = rewrite.examples(self.data, self.saved)
        self.assertEqual(lessons, [dict(turns=self.card["turns"], answer="One original line.")])
        self.assertEqual(len(lessons[0]["turns"]), 3)
        self.assertEqual(len(pairs), 4)
        self.assertEqual([r["rejected"] for r in pairs if r["chosen"] == lessons[0]["answer"]],
                         [o["answer"] for o in self.card["options"]])
        for side, p in enumerate(self.others[:2]):
            self.assertIn(dict(turns=p["turns"], chosen=p["options"][side]["answer"],
                               rejected=p["options"][1-side]["answer"]), pairs)

    def test_legacy_and_embedded_data(self):
        legacy = dict(run=self.data["run"], votes={self.key: "A"}, marks={})
        self.assertEqual(rewrite.examples(self.data, legacy), ([], charm.preferences(self.data, legacy)))
        with self.assertRaisesRegex(ValueError, "at least one"):
            lab.materials(self.data, legacy)
        save(self.path, encode(legacy))
        self.call("review", "--votes", str(self.path))
        page = next(self.root.glob("review-*.html")).read_text()
        self.assertIn(r"\u003c/script>", page)
        self.assertNotIn('"arm":', page)
        self.assertIn(self.key+'":"A"', page)
        self.assertIn(r"\u003c/script>", rewrite.review(self.data, dict(self.saved, rewrites={
            self.key: "Hello </script>"})))

    def test_bad_ballots_and_rewrites(self):
        for invalid in ["", "   ", "!!!", "a"*321, "<think>hidden", "bad\nline", "x\0",
                        "<|im_end|>", "<tool_call>", None, self.card["options"][1]["answer"].upper()+"!"]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                rewrite.examples(self.data, dict(self.saved, rewrites={self.key: invalid}))
        for change in (dict(run="other"), dict(votes={}), dict(rewrites={}), dict(votes={"x": "A"}),
                       dict(votes={self.key: "C"}), dict(marks={"x": "wrong"}), dict(turns=["injection"])):
            with self.assertRaises(ValueError):
                rewrite.examples(self.data, dict(self.saved, **change))
        save(self.path, '{"votes":{}, "votes":{}}')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            rewrite.read_votes(self.path)

    def test_holdouts_never_enter_training(self):
        with self.assertRaisesRegex(ValueError, "workshop"):
            rewrite.examples(dict(self.data, stage="exam"), self.saved)
        for split in ("exam", "regression"):
            self.card["turns"] = charm.curriculum()[split][0]["turns"]
            with self.assertRaisesRegex(ValueError, "Holdout"):
                rewrite.examples(self.data, self.saved)

    def test_replay_data_and_parent(self):
        self.call("prepare", "--votes", str(self.path))
        self.call("verify", "prepare")
        folder = self.root/"prepare"
        save(folder/"pairs.jsonl", "{}\n")
        save(folder/"SHA256SUMS", lab.manifest(folder, "prepare"))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            self.call("sft")

    def test_stale_source_adapter(self):
        self.call("prepare", "--votes", str(self.path))
        parent = self.source/"sft"
        save(parent/old.ADAPTER[1], "replacement")
        save(parent/"SHA256SUMS", old.manifest(parent, "sft"))
        with self.assertRaisesRegex(ValueError, "parent changed"):
            self.call("sft")

    def test_stages_blind_exam_and_integrity(self):
        self.call("prepare", "--votes", str(self.path))
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.call("prepare", "--votes", str(self.path))

        def fit(model, examples, dpo, epochs, folder):
            for name in old.ADAPTER:
                save(folder/name, "candidate "+str(dpo))
            self.assertEqual(len(examples), 4 if dpo else 1)
            return dict(losses=[1], parameters=1, max_update=0.01, reference_margins=[0]*4 if dpo else [])

        model = MagicMock()
        with (patch.object(trainer, "environment", return_value={}), patch.object(trainer, "checkpoint"),
              patch.object(trainer, "load", return_value=(None, model)),
              patch.object(trainer, "attach", return_value=model) as attach,
              patch.object(trainer, "example", side_effect=lambda tok, messages, text: text),
              patch.object(trainer, "fit", side_effect=fit),
              patch.object(trainer, "generate", return_value=dict(answer="fixture", reason="stop", tokens=1))):
            self.call("sft")
            self.assertEqual(attach.call_args.args[1], self.source/"sft")
            self.call("dpo")
            self.assertEqual(attach.call_args.args[1], self.root/"sft")
            self.call("exam", "--dpo")
            self.assertEqual([c.args[0] for c in model.set_adapter.call_args_list], ["rewrite", "dpo"])
            self.call("verify", "exam")
            self.call("ask", "--dpo", "hello")
            self.assertEqual(attach.call_args.args[1], self.root/"dpo")
        self.assertEqual(self.parent, old.adapter_id(self.source/"sft", "sft"))
        rows = lab.read_rows(self.root/"exam/records.jsonl")
        self.assertEqual(len(rows), 104)
        for k in range(26):
            jobs = [r["job"] for r in rows[k::26]]
            self.assertEqual([j["arm"] for j in jobs], ["stock", "sft", "rewrite", "dpo"])
            self.assertEqual(len({j["seed"] for j in jobs}), 1)
        exam = json.loads((self.root/"exam/metrics.json").read_text())
        self.assertEqual(sum(p["split"] == "regression" for p in exam["deck"]), 2)
        self.assertNotIn("One original line.", str(exam))
        save(self.root/"dpo"/old.ADAPTER[1], "changed")
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            self.call("verify", "exam")
