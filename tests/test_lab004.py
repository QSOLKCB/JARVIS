"""LAB-004 contracts, using synthetic replies and no Ollama service."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jarvis import lab003, lab004 as lab, redundancy as measures, runtime as rt, sermon


class Department(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(rt, "MODEL", "qwen3:8b"))
        self.api = self.enterContext(patch.object(rt, "api", side_effect=AssertionError("Unexpected API")))

    def test_balanced_and_opt_in(self):
        with patch.object(rt, "ALLOW_UNHINGED", False):
            self.assertEqual(len(lab.schedule(lab.design())), 1600)
            with self.assertRaises(rt.ProfileUnavailable):
                lab.design(both=True)
        with patch.object(rt, "ALLOW_UNHINGED", True):
            spec = lab.design(both=True)
            preview = lab.design(both=True, audition=True)
        jobs = lab.schedule(spec)
        self.assertEqual(len(jobs), 3200)
        self.assertEqual(len(set(jobs)), 3200)
        self.assertEqual(jobs, lab.schedule(json.loads(lab.encode(spec))))
        self.assertEqual([j[1:] for j in jobs[:1600]], [j[1:] for j in jobs[1600:]])
        self.assertEqual(spec["system"], sermon.EXAMPLE_SYSTEM)
        self.assertEqual(len(lab.schedule(preview)), 30)
        self.assertTrue(set(preview["setups"]).isdisjoint(spec["setups"]))
        self.api.assert_not_called()

    def test_control_matches_lab003_and_only_user_suffix_changes(self):
        previous = lab003.design()
        for system in sermon.ARMS:
            spec = lab.design(system=system)
            for case, setup in spec["setups"].items():
                old = lab003.request(previous, ("stock", case, 42, 0.7, system))
                prompts = set()
                for arm in measures.INSTRUCTIONS:
                    job = ("stock", case, 42, 0.7, arm)
                    body = lab003.request(lab.turn(spec, job), job)
                    if arm == "roast":
                        self.assertEqual(body, old)
                    user = body["messages"][-1]
                    prompts.add(user["content"])
                    self.assertEqual(user["content"], (setup+" "+spec["instructions"][arm]).rstrip())
                    user["content"] = old["messages"][-1]["content"]
                    self.assertEqual(body, old)
                self.assertEqual(len(prompts), 5)
        self.api.assert_not_called()

    def test_openings_and_exact_four_word_echo(self):
        setup = sermon.CASES["sauce"][0]

        def flags(text):
            return measures.enrich(dict(case="sauce", answer=text, issue=""), setup)["flags"]

        for prefix in ("“You’ll", "YOU", "You've", "you’d", "You’re"):
            self.assertTrue(flags(prefix+" pay.")["you"])
        for prefix in ("young", "your", "yours", "yourself", "Mate, you", "..."):
            self.assertFalse(flags(prefix)["you"])
        self.assertTrue(flags("YOUR pie.")["your"])
        self.assertTrue(flags("Charged EXTRA for tomato!")["restates"])
        self.assertFalse(flags("Extra for tomato, mate.")["restates"])
        self.assertFalse(flags("Roast me in one line.")["restates"])

    def test_matching_missing_pairs_and_denominators(self):
        def row(seed, text):
            return measures.enrich(dict(case="queue", seed=seed, temp=0.7, issue="" if text else "empty",
                                        answer=text), sermon.AUDITION["queue"][0])

        left = [row(1, "You did."), row(2, "Queue."), row(3, "You waited.")]
        right = [row(3, ""), row(2, "Queue."), row(1, "Your queue.")]
        c = measures.contrast(left, right)
        self.assertEqual((c["matched"], c["excluded"], c["identical"]), (2, 1, 1))
        self.assertEqual(c["you"], dict(left_only=1, right_only=0, delta_pp=-50))
        self.assertEqual(c["your"]["delta_pp"], 50)
        self.assertIsNone(measures.contrast(left[2:], right[:1])["you"]["delta_pp"])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            measures.contrast(left + left, right)
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            measures.contrast(left, right[1:])

    def test_interrupted_preview_resume_and_offline_replay(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "preview"
        spec = dict(lab.design(audition=True), identity={"stock": {}})
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(lab003, "identify", return_value=spec["identity"]))
        reply = dict(model=rt.MODEL, done=True, done_reason="stop",
                     message=dict(role="assistant", content="You're waiting. </script>"))
        self.api.side_effect = [reply, KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            lab.collect(folder, spec)
        with self.assertRaisesRegex(ValueError, "Run settings"):
            lab.collect(folder, dict(spec, system="different"), resume=True)
        self.api.side_effect = [reply]*14
        lab.collect(folder, spec, resume=True)
        self.api.reset_mock()
        lab.verify(folder)
        self.api.assert_not_called()
        with self.assertRaisesRegex(ValueError, "Already sealed"):
            lab.collect(folder, spec, resume=True)
        metrics = json.loads((folder/"metrics.json").read_bytes())["all"]
        self.assertEqual(len(metrics["contrasts"]), 10)
        self.assertEqual(metrics["cells"]["stock/none"]["you"], 3)
        self.assertEqual(metrics["contrasts"]["stock/roast → stock/none"]["identical"], 3)
        report = (folder/"report.html").read_text()
        self.assertIn(r"waiting. \u003c/script>", report)
        self.assertNotIn("__DATA__", report)
        lab.save(folder/"summary.txt", "changed")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            lab.verify(folder)
        lab.save(folder/"SHA256SUMS", lab003.manifest(folder))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            lab.verify(folder)
        path = folder/"answers.jsonl"
        lab.save(path, path.read_text().replace("waiting", "different", 1))
        lab.save(folder/"SHA256SUMS", lab003.manifest(folder))
        with self.assertRaisesRegex(ValueError, "Evidence mismatch"):
            lab.verify(folder)
