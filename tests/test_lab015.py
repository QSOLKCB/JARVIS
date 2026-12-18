"""Offline contracts for JARVIS-LAB-015."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from jarvis import lab015 as lab, taste as t


def pool(job, n=8):
    return dict(job=job, replies=[dict(answer="word "*(i % n)+"reply", tokens=10, reason="stop")
                                   for i in range(8)])


def scores(row, judge, merit=lambda i: i):
    r = dict(judge=judge, pool=t.digest(t.encode(row)))
    for mode in t.MODES:
        r[mode] = [[merit(i)-20 for i in order] for order in t.orders(row, mode)]
    return r


def training():
    options = [dict(answer=f"text {j}", arms=[f"draw{j}"]) for j in range(1, 5)]
    options.append(dict(answer="hidden", arms=["edit", "discovery"]))
    return t.ballot(dict(run="example", deck=[
        dict(id=str(i), turns=["setup"], suite=s, options=options)
        for i, s in enumerate(("new", "timing", "new", "checks"))]))


class Taste(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.dict(lab.os.environ))

    def cli(self, *args):
        lab.main([*args, "--root", str(self.root)])

    def test_only_owner_picks_become_lessons(self):
        data = training()
        a, b, c = data["deck"]
        self.assertNotIn("hidden", t.encode(data))
        pick = a["options"][2]
        saved = dict(run=data["run"], kind="training", votes={a["id"]: pick["id"], b["id"]: "pass"})
        items = t.lessons(data, saved)
        self.assertEqual(Counter(e["answer"] for e in items), dict(A=4, B=4, C=1, D=1))
        for e in items:
            self.assertEqual(e["card"], a["id"])
            payload = json.loads(e["messages"][1]["content"])
            self.assertEqual(payload["choices"][e["answer"]], pick["text"])
            self.assertEqual(set(payload), {"conversation", "choices"})
        for bad in [dict(saved, run="other"), dict(saved, kind="exam"), dict(saved, ratings={}),
                    dict(saved, votes={c["id"]: pick["id"]}), dict(saved, votes={b["id"]: "pass"})]:
            with self.assertRaises(ValueError):
                t.lessons(data, bad)
        with self.assertRaises(ValueError):
            t.lessons(dict(data, kind="exam"), dict(saved, kind="exam"))
        path = self.root/"bad.json"
        path.write_text('{"votes": {}, "votes": {}}')
        with self.assertRaises(ValueError):
            lab.read_votes(path)

    def test_unseen(self):
        jobs = t.jobs()
        self.assertEqual(Counter(len(j["turns"]) for j in jobs), {1: 12, 3: 12})
        self.assertEqual(len({s for j in jobs for s in j["seeds"]}), 192)
        fake = self.root/"exam.txt"
        lines = t.TEST.read_text().splitlines()
        lines[0] = t.encore.cases()[0]["turns"][0]
        fake.write_text("\n".join(lines)+"\n")
        with patch.object(t, "TEST", fake), self.assertRaisesRegex(ValueError, "prior prompt"):
            t.jobs()

    def test_balanced_design_including_duplicates(self):
        for n in range(4, 9):
            row = pool({"limit": 128}, n)
            for mode in t.MODES:
                orders = t.orders(row, mode)
                pairs = Counter(pair for order in orders for pair in combinations(sorted(order), 2))
                self.assertEqual(len(pairs), n*(n-1)//2)
                self.assertEqual(len(set(pairs.values())), 1)
                for col in zip(*orders):
                    self.assertEqual(Counter(col), {i: len(orders)//n for i in range(n)})
                if n == 8:
                    self.assertEqual(len(orders), 56)
                    self.assertEqual(pairs[0, 1], 2 if mode == "pair" else 12)
                bias = [[-1.-pos for pos in range(len(order))] for order in orders]
                detail = t.rank(row, mode, bias)
                self.assertEqual(detail["raw"], list(range(n)))
                self.assertEqual(detail["wins"], {"A": len(orders)})

    def test_length_and_pool_binding(self):
        row = pool({"limit": 128})
        r = scores(row, "critic")
        for detail in t.validate_scores(row, "critic", r).values():
            self.assertEqual(detail["raw"], [7])
            self.assertEqual(detail["adjusted"], list(range(8)))
        neg = scores(row, "critic", lambda i: -i)
        for detail in t.validate_scores(row, "critic", neg).values():
            self.assertEqual(detail["adjusted"], [0])
        for bad in [dict(r, pool="bad"), dict(r, judge="frozen"), dict(r, pair=r["pair"][:-1]),
                    dict(r, four=[[float("nan")]*4]+r["four"][1:])]:
            with self.assertRaises(ValueError):
                t.validate_scores(row, "critic", bad)

    def test_matched_comparison(self):
        jobs = t.jobs()[:4]
        rows = [pool(j, n) for j, n in zip(jobs, [5, 3, 8, 4])]
        rows[2]["replies"][0]["reason"] = "length"
        records = [scores(row, judge) for row in rows if t.usable(row) for judge in t.JUDGES]
        with patch.object(t, "jobs", return_value=jobs):
            data = t.analyse({}, rows, records)
            for bad in [records[:-1], records[::-1], records+records]:
                with self.assertRaises(ValueError):
                    t.analyse({}, rows, bad)
        self.assertEqual(len(data["excluded"]), 2)
        a, b = sorted(data["deck"], key=lambda c: c["case"])
        self.assertEqual(len(a["options"]), 5)
        votes = {a["id"]: a["picks"]["first"][0], b["id"]: "pass"}
        stats = t.results(data, dict(kind="exam", run=data["run"], votes=votes))
        self.assertEqual(stats["passed"], 1)
        self.assertEqual(len(stats["methods"]), 11)
        self.assertEqual(stats["versus_frozen"]["critic-four-adjusted"]["equal"], 1)
        self.assertEqual(stats["methods"]["shortest"]["mean_words"], 1)
        self.assertEqual(stats["excluded"], 2)
        for method, expected in [("random", 2/8), ("shortest", 1), ("first", 1),
                                 ("critic-pair-raw", 0), ("frozen-four-adjusted", 1/5)]:
            self.assertEqual(stats["methods"][method]["hits"], expected)
            self.assertEqual(stats["methods"][method]["rated"], 1)

    def test_resume_verify_and_minimal_pack(self):
        jobs = t.jobs()[:2]
        data = training()
        c = data["deck"][0]
        votes = self.root/"picks.json"
        votes.write_text(t.encode(dict(kind="training", run=data["run"], votes={c["id"]: c["options"][0]["id"]})))
        self.enterContext(patch.object(lab, "training_ballot", return_value=data))
        self.enterContext(patch.object(lab.lab013, "adapter", return_value=(self.root/"prior", "writer")))
        self.enterContext(patch.object(t, "jobs", return_value=jobs))
        for name in ("load", "attach", "environment", "checkpoint"):
            mock = self.enterContext(patch.object(lab.trainer, name))
            if name == "load":
                mock.return_value = (None, mock)
            if name == "environment":
                mock.return_value = {"test": True}

        def fit(path, writer, examples, folder, saved):
            self.assertNotEqual(writer, folder)
            log = dict(losses=[1.]*3, reference_margins=[], parameters=5, max_update=.1)
            return {**dict.fromkeys(lab.old.ADAPTER, "mock"), "votes.json": t.encode(saved)+"\n",
                    "training.json": t.encode(log)}
        with patch.object(lab, "train", fit):
            self.cli("train", "--votes", str(votes))
        with patch.object(lab, "generate", side_effect=[pool(jobs[0]), KeyboardInterrupt]), self.assertRaises(KeyboardInterrupt):
            self.cli("pools")
        with patch.object(lab, "generate", return_value=pool(jobs[1])) as g:
            self.cli("pools", "--resume")
            g.assert_called_once()
        first = scores(pool(jobs[0]), "frozen")
        with patch.object(lab, "judge_pool", side_effect=[first, KeyboardInterrupt]), self.assertRaises(KeyboardInterrupt):
            self.cli("exam")
        with patch.object(lab, "judge_pool", side_effect=lambda tok, model, *task: scores(*task)) as j:
            self.cli("exam", "--resume")
            self.assertEqual(j.call_count, 3)
        self.cli("pack")
        with ZipFile(next(self.root.glob("*.zip"))) as z:
            self.assertEqual(set(z.namelist()), {"plan.json", "pools.jsonl", "scores.jsonl", "metrics.json",
                                                 "report.html", "SHA256SUMS"})
        folder = self.root/"exam"
        (folder/"metrics.json").write_text("{}")
        (folder/"SHA256SUMS").write_text(lab.manifest(folder, "exam"))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            self.cli("verify", "exam")
