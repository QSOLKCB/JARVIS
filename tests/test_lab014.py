"""Offline contracts for the LAB-014 ablations and judge."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from jarvis import encore as e, joke, lab014 as lab


def sample(job):
    texts = ["Short.", "That's it. Let me explain.", "Third.", "Fourth."]
    replies = [dict(answer=texts[i] if len(job["seeds"]) > 1 else job["arm"],
                    reason="stop", tokens=7) for i in range(len(job["seeds"]))]
    scores = [[-1. if j == 2 else -6. for j in order] for order in e.rotations(job, replies)]
    return dict(job=job, replies=replies, scores=scores)


class Encore(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.dict(lab.os.environ))

    def cli(self, *args):
        lab.main([*args, "--root", str(self.root)])

    def test_isolated_lessons(self):
        lessons = e.curriculum()
        self.assertEqual(len(lessons["discovery"]), 96)
        for n, r in enumerate(lessons["edit"]):
            if n < 48:
                self.assertTrue(r["rejected"].startswith(r["chosen"]+" "))
                answer, brief = lessons["discovery"][2*n:2*n+2]
                self.assertEqual((r["turns"], r["chosen"]), (answer["turns"], answer["answer"]))
                self.assertTrue(brief["turns"][-1].endswith(e.BRIEF))
            else:
                self.assertTrue(r["chosen"].startswith(r["rejected"]+" "))
        self.cli("prepare")
        with patch.object(lab.lab013, "adapter", return_value=(None, "parent")) as parent:
            for stage in lab.STAGES:
                plan = lab.plan_for(self.root, stage, {})
                self.assertEqual(plan["parent_hash"], "parent")
                self.assertEqual(plan["dataset"], stage)
            self.assertEqual(parent.call_count, 2)
            parent.assert_called_with(lab.lab013.ROOT, "sft")
        with self.assertRaises(ValueError):
            self.cli("prepare")

    def test_leakage(self):
        file = self.root/"keep"
        file.write_text(e.KEEP.read_text().replace("We've picked a date.", e.cases()[0]["turns"][0]))
        with patch.object(e, "KEEP", file), self.assertRaisesRegex(ValueError, "held-out"):
            e.curriculum()

    def test_same_inputs_and_control(self):
        jobs = list(e.jobs(3))
        self.assertEqual(len(jobs), 216*3)
        self.assertEqual(sum(len(j["seeds"]) for j in jobs), 348*3)
        prev = {(j["case"], j["seed"]): j for j in joke.jobs(dict(arms=["sft"], seeds=3)) if "case" in j}
        cases = {c["id"]: c for c in e.cases()}
        repeated = 0
        for j in jobs:
            self.assertEqual(len(j["seeds"]), 4 if j["arm"] == "control" and
                             cases[j["case"]]["suite"] in e.COMEDY else 1)
            if not j["case"].startswith("new"):
                old = prev[j["case"], j["seeds"][0]]
                self.assertEqual((old["turns"], old["limit"]), (j["turns"], j["limit"]))
                repeated += 1
        self.assertEqual(repeated, 48*3*3)

    def test_positions_and_replay(self):
        j = next(e.jobs(1))
        row = sample(j)
        orders = e.rotations(j, row["replies"])
        self.assertEqual(len(orders), 4)
        for column in zip(*orders):
            self.assertEqual(set(column), set(range(4)))
        data = json.loads(e.ballot(j, row["replies"], orders[0])[1]["content"])
        self.assertEqual(set(data), {"choices", "conversation"})
        self.assertEqual(e.validate(j, row)["slot"], 2)
        row["scores"] = [[-1., -6., -2., -3.]]*4
        self.assertEqual(e.validate(j, row)["status"], "tie")
        self.assertEqual(e.validate(j, row)["slot"], 0)
        for malformed in ([], [[False]*4]*4, [[float("nan")]*4]*4, [[1]*4]*4, [[-1]*3]*4):
            with self.assertRaises(ValueError):
                e.validate(j, dict(row, scores=malformed))

    def test_judge_only_receives_complete_pools(self):
        job = next(e.jobs(1))
        replies = sample(job)["replies"]
        with patch.object(lab.trainer, "generate", side_effect=replies), patch.object(
                lab, "vote", return_value=[-1., -2., -3., -4.]) as vote:
            row = lab.run_job(None, None, job)
            self.assertEqual(e.validate(job, row)["status"], "tie")
            self.assertEqual(vote.call_count, 4)
        replies[1]["reason"] = "length"
        with patch.object(lab.trainer, "generate", side_effect=replies), patch.object(lab, "vote") as vote:
            row = lab.run_job(None, None, job)
            self.assertEqual(row["scores"], [])
            vote.assert_not_called()

    def test_incomplete_and_repeated(self):
        j = next(e.jobs(1))
        row = sample(j)
        row["replies"][1] = row["replies"][0]
        self.assertEqual(len(e.rotations(j, row["replies"])), 3)
        row.update(replies=row["replies"][:1]*4, scores=[])
        self.assertEqual(e.validate(j, row)["status"], "identical")
        row["replies"][3] = dict(row["replies"][3], reason="length")
        self.assertIsNone(e.validate(j, row)["slot"])
        with self.assertRaises(ValueError):
            e.validate(j, dict(row, replies=row["replies"][:3]))

    def test_matched_ratings(self):
        rows = list(map(sample, e.jobs(1)))
        data = e.analyse({"seeds": 1}, rows)
        self.assertEqual(len(data["actions"]), 24)
        self.assertEqual(len(data["pools"]), 44)
        self.assertEqual(len(data["deck"]), 72)
        card = next(c for c in data["deck"] if c["suite"] == "new")
        marks = {o["id"]: {"timing": 2 if "selected" in o["arms"] else 0} for o in card["options"]}
        saved = dict(run=data["run"], ratings=marks)
        scores = e.ratings(data, saved)
        self.assertEqual(scores["new/timing/selected"]["wins"], 1)
        self.assertEqual(scores["new/timing/pool"]["mean_gain"], 1.5)
        del marks[next(o["id"] for o in card["options"] if "draw4" in o["arms"])]
        self.assertNotIn("new/timing/pool", e.ratings(data, saved))
        with self.assertRaises(ValueError):
            e.ratings(data, dict(saved, run="other"))
        marks[next(iter(marks))]["fit"] = True
        with self.assertRaises(ValueError):
            e.ratings(data, saved)
        rows[0]["replies"][2]["reason"] = "length"
        rows[0]["scores"] = []
        partial = e.analyse({"seeds": 1}, rows)
        self.assertEqual(partial["excluded"], {"new": 1})
        self.assertEqual(partial["counts"]["selected/new"]["invalid"], 1)

    def test_resume_pack_and_tamper(self):
        def run(tok, model, j):
            if len(done) == 5:
                raise KeyboardInterrupt
            done.append(j)
            return sample(j)
        done = []
        self.enterContext(patch.object(lab, "adapter", return_value=(self.root, "fixed")))
        for name in ("load", "attach", "environment", "checkpoint"):
            mock = self.enterContext(patch.object(lab.trainer, name))
            if name == "load":
                mock.return_value = (None, mock)
            if name == "environment":
                mock.return_value = {"test": True}
        with patch.object(lab, "run_job", run), self.assertRaises(KeyboardInterrupt):
            self.cli("exam")
        with self.assertRaisesRegex(ValueError, "same settings"):
            self.cli("exam", "--resume", "--seeds", "2")
        with patch.object(lab, "run_job", side_effect=lambda tok, model, job: sample(job)) as remaining:
            self.cli("exam", "--resume")
            self.assertEqual(remaining.call_count, 212)
        self.cli("pack")
        with ZipFile(next(self.root.glob("*.zip"))) as z:
            self.assertEqual(set(z.namelist()), {"records.jsonl", "plan.json", "metrics.json", "report.html", "SHA256SUMS"})
        folder = self.root/"exam"
        (folder/"metrics.json").write_text("{}")
        (folder/"SHA256SUMS").write_text(lab.manifest(folder, "exam"))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            self.cli("verify", "exam")
