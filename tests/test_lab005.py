"""Offline laboratory contracts using synthetic replies. No live inference."""
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from jarvis import lab003, lab004, lab005 as lab, originality as study, runtime as rt, sermon


def sample(text, case="automation", seed=42, arm="control"):
    return dict(model="stock", case=case, seed=seed, temp=0.7, arm=arm, answer=text, issue="")


def score(*rows):
    group = [study.enrich(r, sermon.CASES[r["case"]][0]) for r in rows]
    study.mark_reuse(group)
    return group


def error(code):
    return HTTPError("http://127.0.0.1:11434/api/chat", code, "synthetic", {}, None)


class Ministry(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(rt, "MODEL", "qwen3:8b"))
        self.api = self.enterContext(patch.object(rt, "api", side_effect=AssertionError("Unexpected API")))
        self.output = self.enterContext(redirect_stdout(StringIO()))

    def test_plans_and_model_gate(self):
        with patch.object(rt, "ALLOW_UNHINGED", False):
            self.assertEqual(len(lab.schedule(lab.design())), 2560)
            with self.assertRaises(rt.ProfileUnavailable):
                lab.design(both=True)
        with patch.object(rt, "ALLOW_UNHINGED", True):
            spec = lab.design(both=True)
            audition = lab.design(both=True, audition=True)
        self.assertEqual(len(lab.schedule(audition)), 48)
        self.assertTrue(set(audition["prompts"]).isdisjoint(spec["prompts"]))
        self.assertEqual(audition["seeds"], [42])
        self.assertEqual(audition["temperatures"], [0.7])
        jobs = lab.schedule(spec)
        self.assertEqual(len(jobs), 5120)
        self.assertEqual(len(set(jobs)), len(jobs))
        self.assertEqual(jobs, lab.schedule(json.loads(lab.encode(spec))))
        self.assertEqual([j[1:] for j in jobs[:2560]], [j[1:] for j in jobs[2560:]])
        self.assertEqual(len(set(spec["systems"].values())), 8)
        for arm, system in spec["systems"].items():
            if arm != "control":
                for prompt, line in sermon.EXAMPLES:
                    self.assertNotIn(prompt, system)
                    self.assertNotIn(line, system)
        self.api.assert_not_called()

    def test_control_is_004_none_and_only_system_varies(self):
        with patch.object(rt, "ALLOW_UNHINGED", True):
            old = lab004.design(True)
            spec = lab.design(True)
        for job in lab.schedule(spec):
            m, case, seed, temp, arm = job
            previous = (m, case, seed, temp, "none")
            baseline = lab003.request(lab004.turn(old, previous), previous)
            body = lab003.request(spec, job)
            if arm == "control":
                self.assertEqual(body, baseline)
            self.assertEqual(body["messages"][0], dict(role="system", content=study.SYSTEMS[arm]))
            body["messages"][0] = baseline["messages"][0]
            self.assertEqual(body, baseline)
        self.api.assert_not_called()

    def test_role_leakage_keeps_raw_text_and_ignores_inline_mentions(self):
        for tag in ["JARVIS:", "JARVS:", " **JARVIS:**", "**Jarvis**:"]:
            raw = tag+" You’ve got time."
            r, bare = score(sample(raw), sample("You’ve got time."))
            self.assertEqual(r["answer"], raw)
            self.assertEqual(r["key"], bare["key"])
            self.assertTrue(r["flags"]["leading"] and r["flags"]["you"])
            self.assertFalse(r["flags"]["raw_you"])
            self.assertEqual(r["length"], 3)
        second, inline, label, excluded = score(sample("Wait.\nJARVIS: Your call."),
                                              sample("Ask JARVIS: how?"), sample("JARVS:"),
                                              dict(sample("You did."), issue="thinking"))
        self.assertTrue(second["flags"]["label"])
        self.assertFalse(second["flags"]["leading"] or second["flags"]["you"])
        self.assertEqual(inline["clean"], inline["answer"])
        self.assertEqual(study.describe([label, excluded])["valid"], 0)
        self.assertEqual(study.describe([label, excluded])["label_only"], 1)

    def test_cross_premise_and_imitation(self):
        phrase = "Congratulations on outsourcing the work."
        rows = score(sample(phrase), sample(phrase, seed=43))
        self.assertEqual(study.describe(rows)["cross_text"], 0)
        rows = score(sample(phrase), sample("JARVIS: Congratulations on outsourcing the work!", "backup"),
                     sample("Congratulations on installing a conscience.", "sauce"))
        c = study.describe(rows)
        self.assertEqual((c["cross_text"], c["cross_end"], c["demo_start"], c["example_overlap"]), (2, 2, 3, 2))
        self.assertEqual(c["distinct"], 2)
        rows = score(sample("You've got more time."), sample("You’ve saved three days.", "printer"))
        self.assertEqual(study.describe(rows)["cross_frame"], 2)
        self.assertEqual(study.describe(rows)["cross_end"], 0)
        spec = lab.design(seeds=2)
        logs = [dict(sample(phrase, case=case, arm=arm)) for arm in study.SYSTEMS
                for case in ("backup", "printer")]
        logs[1]["answer"] = "Some other thought."
        _, stats = study.analyse(spec, logs)
        self.assertEqual(stats["all"]["cells"]["stock/control"]["cross_text"], 0)
        self.assertEqual(stats["printer"]["cells"]["stock/ministry"]["cross_text"], 1)

    def test_hdd_and_paired_exclusions(self):
        self.assertIsNone(study.diversity(Counter(a=41)))
        self.assertEqual(study.diversity(Counter(a=50)), round(1/42, 5))
        self.assertEqual(study.diversity(Counter(range(100))), 1)
        left = score(sample("JARVIS: You did."), sample("One.", seed=43))
        right = score(sample("JARVIS:", seed=43), sample("One."))
        c = study.compare(left, right)
        self.assertEqual((c["matched"], c["excluded"]), (1, 1))
        self.assertEqual(c["you"], dict(lost=1, gained=0, delta_pp=-100))
        self.assertEqual(c["raw_you"]["lost"], 0)
        self.assertIsNone(study.compare(left[1:], right[:1])["you"]["delta_pp"])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            study.compare(left+left, right)
        with self.assertRaisesRegex(ValueError, "Mismatched"):
            study.compare(left, right[1:])

    def test_retry_resume_and_evidence_integrity(self):
        folder = Path(self.enterContext(TemporaryDirectory())) / "run"
        spec = dict(lab.design(audition=True), identity={"stock": {}})
        self.enterContext(patch.object(lab003, "identify", return_value=spec["identity"]))
        pause = self.enterContext(patch.object(lab.time, "sleep"))
        good = dict(model=rt.MODEL, done=True, done_reason="stop",
                    message=dict(role="assistant", content="JARVIS: You're waiting. </script>"))
        self.api.side_effect = [good, error(500), error(503), error(500)]
        with self.assertRaises(HTTPError):
            lab.collect(folder, spec)
        self.assertEqual(pause.call_count, 2)
        first = (folder/"answers.jsonl").read_bytes()
        self.assertEqual(len(first.splitlines()), 1)
        failed = self.api.call_args
        with self.assertRaisesRegex(ValueError, "Settings"):
            lab.collect(folder, dict(spec, identity={}), resume=True)
        self.api.side_effect = [error(500)]+[good]*23
        lab.collect(folder, spec, resume=True)
        self.assertEqual(self.api.call_args_list[4:6], [failed, failed])
        self.assertEqual(self.api.call_count, 28)
        log = (folder/"answers.jsonl").read_bytes()
        self.assertTrue(log.startswith(first))
        self.assertEqual(json.loads(log.splitlines()[1])["retries"], [500])
        self.assertIn(r"waiting. \u003c/script>", (folder/"report.html").read_text())
        self.api.reset_mock()
        lab.verify(folder)
        self.api.assert_not_called()
        with self.assertRaisesRegex(ValueError, "Already sealed"):
            lab.collect(folder, spec, resume=True)
        lab.save(folder/"summary.txt", "tampered")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            lab.verify(folder)
        lab.save(folder/"SHA256SUMS", lab003.manifest(folder))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            lab.verify(folder)
        lab.save(folder/"answers.jsonl", log.decode().replace("waiting", "changed", 1))
        lab.save(folder/"SHA256SUMS", lab003.manifest(folder))
        with self.assertRaisesRegex(ValueError, "Evidence mismatch"):
            lab.verify(folder)

    def test_no_retry_on_client_error_or_changed_identity(self):
        spec = dict(lab.design(audition=True), identity={"stock": {}})
        job = lab.schedule(spec)[0]
        self.api.side_effect = [error(400), error(500)]
        with self.assertRaises(HTTPError):
            lab.observe(spec, job)
        with patch.object(lab.time, "sleep"), patch.object(lab003, "identify", return_value={}):
            with self.assertRaisesRegex(ValueError, "identity changed"):
                lab.observe(spec, job)
        self.assertEqual(self.api.call_count, 2)
