"""Offline contracts. Synthetic fixtures are not evidence of JARVIS performance."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from jarvis import charm, charm_train as train, lab009 as lab, runtime as rt


def collection(stage="workshop", both=False):
    plan = dict(stage=stage, arms=lab.arms(stage, True, both), sampling=train.SAMPLING,
                sources=lab.sources(), schema=lab.SCHEMA)
    rows = [dict(job=j, answer=f"Test {i} </script>", tokens=4, reason="stop")
            for i, j in enumerate(charm.jobs(stage, plan["arms"]))]
    return plan, rows


class School(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(rt, "MODEL", "qwen3:8b"))
        self.enterContext(patch.object(rt, "ALLOW_UNHINGED", False))
        self.api = self.enterContext(patch.object(rt, "api", side_effect=AssertionError("Unexpected API")))

    def test_fixed_splits_and_conversation_roles(self):
        book = charm.curriculum()
        self.assertEqual({k: len(v) for k, v in book.items()},
                         dict(lesson=80, workshop=32, exam=24, regression=2))
        self.assertEqual(len(charm.training()), 80)
        callback = next(r for r in book["lesson"] if r["kind"] == "callback")
        msgs = charm.messages(callback["turns"])
        self.assertEqual([m["role"] for m in msgs], ["system", "user", "assistant", "user"])
        self.assertNotIn(callback["answer"], str(msgs))
        bad = self.root/"copy"
        bad.write_text(charm.BOOK.read_text()+lab.encode(book["exam"][0])+"\n")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            charm.curriculum(bad)
        self.assertTrue(all("answer" not in p for p in book["exam"]))

    def test_snapshot_filter(self):
        pin = self.root/"pin.json"
        (self.root/"config.json").write_text("stock")
        (self.root/"adapter_config.json").write_text("other")
        pin.write_text(lab.encode(dict(sha256={"config.json": lab.digest("stock")})))
        with patch.object(train, "PIN", pin):
            with train.stock_files(train.checkpoint(self.root)) as folder:
                self.assertEqual([p.name for p in Path(folder).iterdir()], ["config.json"])
            (self.root/"config.json").write_text("different")
            with self.assertRaisesRegex(ValueError, "non-stock"):
                train.checkpoint(self.root)

    def test_completion_boundaries(self):
        tok = SimpleNamespace(encode=lambda text, **_: list(text.encode()), eos_token_id=0, all_special_ids=[0])
        def render(messages, **kwargs):
            self.assertEqual(kwargs, dict(enable_thinking=False, tokenize=False, add_generation_prompt=True))
            return "Prompt<think>\n\n</think>\n\n"
        tok.apply_chat_template = render
        context, target = train.example(tok, [], "ok")
        self.assertEqual(target, [111, 107, 0])
        self.assertTrue(bytes(context).startswith(b"Prompt"))
        for bad in ("", "a"*600, "bad\x00"):
            with self.assertRaises(ValueError):
                train.example(tok, [], bad)

    def test_blind_review_and_exclusion(self):
        plan, rows = collection()
        self.assertEqual(len(rows), 64)
        self.assertNotEqual(rows[0]["job"]["seed"], rows[32]["job"]["seed"])
        rows[0]["reason"] = "length"
        rows[1]["answer"] = rows[33]["answer"].upper()
        rows[2]["answer"] = "<think>bad"
        data = lab.seal(self.root, plan, rows)
        self.assertEqual(data["excluded"], {"workshop/invalid": 2, "workshop/identical": 1})
        self.assertEqual(len(data["deck"]), 29)
        self.assertIn(r"\u003c/script>", (self.root/"report.html").read_text())
        lab.save(self.root/"metrics.json", "{}")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            lab.verify(self.root)
        lab.save(self.root/"SHA256SUMS", lab.manifest(self.root, "workshop"))
        with self.assertRaisesRegex(ValueError, "replay mismatch"):
            lab.verify(self.root)

    def test_preferences_are_the_reviewers_choices(self):
        data = charm.ballot(*collection())
        a, b, c, d = data["deck"][:4]
        choices = {a["id"]: "B", b["id"]: "tie", c["id"]: "neither", d["id"]: "A"}
        saved = dict(run=data["run"], votes=choices, marks={d["options"][0]["id"]: "wrong"})
        self.assertEqual(charm.preferences(data, saved), [
            dict(turns=a["turns"], chosen=a["options"][1]["answer"], rejected=a["options"][0]["answer"])])
        for override in (dict(run="other"), dict(votes={"unknown": "A"}), dict(votes={a["id"]: "C"}),
                         dict(votes={}), dict(marks={"x": "unclear"})):
            with self.assertRaises(ValueError):
                charm.preferences(data, {**saved, **override})
        copy = dict(a, id="copy")
        conflict = dict(data, deck=[a, copy])
        with self.assertRaisesRegex(ValueError, "No usable"):
            charm.preferences(conflict, dict(run=data["run"], votes={a["id"]: "B", "copy": "A"}))
        copy["turns"] = charm.curriculum()["exam"][0]["turns"]
        with self.assertRaisesRegex(ValueError, "Holdout"):
            charm.preferences(conflict, dict(run=data["run"], votes={"copy": "A"}))

    def test_lab008_mapping_and_music_guard(self):
        p = self.root
        for name, value in (("study", dict(mode="board")), ("plan", dict(prompts={"x": "Question"})),
                            ("metrics", dict(pools=[
                                dict(changed=True, case="x", id=str(i), room=dict(pick=0), board=dict(pick=1),
                                     takes=[dict(text="Room pick"), dict(text="Board pick")]) for i in (0, 1)]))):
            (p/(name+".json")).write_text(lab.encode(value))
        with patch.object(charm.lab008, "verify") as verify:
            data = charm.board_ballot(p)
            verify.assert_called_once_with(p)
            pref = charm.preferences(data, dict(run=data["run"], votes={"0": "A", "1": "B"}))
            self.assertEqual(len(pref), 1)
            self.assertEqual(pref[0]["chosen"], "Room pick")
            (p/"study.json").write_text('{"mode":"probe"}')
            with self.assertRaisesRegex(ValueError, "Music"):
                charm.board_ballot(p)

    def test_exam_is_separate_and_trial_requires_consent(self):
        plan, rows = collection("exam", True)
        self.assertEqual(len(rows), 104)
        with self.assertRaises(rt.ProfileUnavailable):
            lab.trial_requests(plan, [r["job"] for r in rows])
        self.api.assert_not_called()
        for k in range(26):
            jobs = [r["job"] for r in rows[k::26]]
            self.assertEqual(len({j["seed"] for j in jobs}), 1)
            self.assertTrue(all(j["turns"] == jobs[0]["turns"] for j in jobs))
            self.assertNotIn("rubric", jobs[0])
        self.assertEqual(rows[-1]["job"]["limit"], 512)
        rows[0]["answer"] = ""
        data = charm.ballot(plan, rows)
        self.assertEqual(len(data["deck"]), 25)
        self.assertEqual(data["counts"]["regression/stock"]["requests"], 2)
        with self.assertRaisesRegex(ValueError, "Exam"):
            charm.preferences(data, {})
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            charm.ballot(plan, rows[:-1])
        with self.assertRaisesRegex(ValueError, "Mismatched"):
            charm.ballot(plan, rows[::-1])

    def test_stage_chain_and_no_overwrite(self):
        def fit(root, path, plan, rows, folder):
            for name in lab.ADAPTER:
                (folder/name).write_text("synthetic "+plan["stage"])
            return dict(losses=[1.0]*((len(rows)+3)//4*plan["epochs"]), max_update=0.01, parameters=2,
                        reference_margins=[] if plan["stage"] == "sft" else [0.0]*len(rows))
        def start(stage, *args):
            with patch("sys.argv", ["lab009", stage, "--root", str(self.root), *args]):
                lab.main()
        with (patch.object(train, "environment", return_value={}), patch.object(train, "checkpoint"),
              patch.object(lab, "train", side_effect=fit), patch.object(lab, "collect", return_value=collection()[1])):
            start("sft")
            with self.assertRaisesRegex(ValueError, "already exists"):
                start("sft")
            start("workshop")
            data = lab.verify(self.root/"workshop")
            ballot = self.root/"votes.json"
            ballot.write_text(lab.encode(dict(run=data["run"], votes={data["deck"][0]["id"]: "A"})))
            start("dpo", "--votes", str(ballot))
            self.assertEqual(lab.verify(self.root/"dpo")["parent"], lab.adapter_id(self.root/"sft", "sft"))
            (self.root/"sft"/lab.ADAPTER[1]).write_text("changed")
            with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
                start("exam", "--dpo")
