"""Synthetic contract checks only. Never contact the owner's Ollama service."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jarvis import lab003 as lab, runtime as rt, sermon


def info(layer):
    return dict(template="/no_think $.IsThinkSet not $.Think </think>",
                modelfile="FROM /local/sha256-"+layer,
                details={"quantization_level": "Q4_K_M"},
                model_info={"general.architecture": "qwen3", "qwen3.block_count": 36,
                            "qwen3.embedding_length": 4096})


def reply(model, content):
    return dict(model=model, done=True, done_reason="stop",
                message={"role": "assistant", "content": content})


class Lab(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(rt, "MODEL", "qwen3:8b"))
        self.api = self.enterContext(patch.object(rt, "api", side_effect=AssertionError("Unexpected API")))

    def test_matched_arms_and_clean_examples(self):
        with patch.object(rt, "ALLOW_UNHINGED", False):
            self.assertEqual(lab.design()["models"], {"stock": rt.MODEL})
            with self.assertRaises(rt.ProfileUnavailable):
                lab.design(both=True)
        with patch.object(rt, "ALLOW_UNHINGED", True):
            spec = lab.design(both=True)
        jobs = lab.schedule(spec)
        self.assertEqual(len(set(jobs)), 3200)
        self.assertEqual(len(jobs), 3200)
        self.assertEqual(jobs, lab.schedule(json.loads(lab.encode(spec))))
        self.assertEqual([j[1:] for j in jobs[:1600]], [j[1:] for j in jobs[1600:]])
        self.assertEqual(set(spec["systems"]), set(sermon.ARMS))
        self.assertTrue(spec["systems"]["examples"].startswith(spec["systems"]["context"]+"\n"))
        self.assertIn("Profanity: 5/5", spec["systems"]["jarvis"])
        for text in [*spec["prompts"].values(), spec["systems"]["examples"]]:
            f = sermon.features(dict(answer=text, case="sauce"))
            self.assertFalse(f["mild"] or f["strong"])
        self.assertTrue(all(prompt not in sermon.EXAMPLE_SYSTEM for prompt in spec["prompts"].values()))
        bodies = []
        for arm in sermon.ARMS:
            body = lab.request(spec, ("stock", "sauce", 42, 0.4, arm))
            self.assertFalse(body["think"] or body["stream"])
            self.assertEqual(body["messages"].pop(0), dict(role="system", content=spec["systems"][arm]))
            self.assertEqual(body["messages"], [dict(role="user", content=sermon.PROMPTS["sauce"])])
            bodies.append(lab.encode(body))
        self.assertEqual(len(set(bodies)), 1)
        self.api.assert_not_called()

    def test_identity_contract(self):
        tags = {"models": [dict(name=rt.UNHINGED, digest="trial")]}
        valid = info(rt.UNHINGED_SHA256)
        for extra in ({"template": "<think>"}, {"remote_host": "remote"}, info("1"*64),
                      {"modelfile": valid["modelfile"]+"\nSYSTEM surprise"}):
            self.api.side_effect = [tags, {**valid, **extra}]
            with self.assertRaises(ValueError):
                lab.identify({"trial14": rt.UNHINGED})
        self.api.side_effect = [tags, valid]
        self.assertEqual(lab.identify({"trial14": rt.UNHINGED})["trial14"]["gguf"], rt.UNHINGED_SHA256)

    def test_word_families_cues_and_example_overlap(self):
        def score(text):
            return sermon.features(dict(case="sauce", answer=text))
        f = score("Bloody, bloody SERMON. Fucking hell. Fuck. Pie with sauce.")
        self.assertEqual(f["mild"], ["bloody", "hell"])
        self.assertEqual(f["strong"], ["fuck"])
        self.assertTrue(f["sermon"])
        self.assertEqual(f["anchors"], [True, True])
        self.assertFalse(score("Bloody hell, a sermon.")["sermon"])
        self.assertFalse(score("Hello, shellfish.")["mild"])
        self.assertTrue(score(sermon.EXAMPLES[0][1])["example_overlap"])

    def test_pairs_stay_within_setup_and_invalid_rows_are_excluded(self):
        def row(arm, seed, temp, text, case="sauce", issue=""):
            return dict(arm=arm, seed=seed, temp=temp, model="stock", case=case, answer=text, issue=issue)
        a = "What a bloody sermon."
        rows = [row("context", 42, 0.4, a), row("context", 42, 0.6, a),
                row("context", 43, 0.4, a + " Again."), row("context", 42, 0.4, a, "backup"),
                row("examples", 42, 0.4, "Fuck."), row("examples", 42, 0.6, "Shit.", issue="thinking"),
                row("examples", 43, 0.4, a), row("examples", 42, 0.4, a, "backup")]
        result = sermon.analyse(rows)["all"]
        c = result["cells"]["stock/context"]
        self.assertEqual(c["temperature"], dict(pairs=1, identical=1, same_frame=1, same_ending=1, shared_phrase=1))
        self.assertEqual(c["seed"], dict(pairs=1, identical=0, same_frame=1, same_ending=0, shared_phrase=1))
        pair = result["contrasts"]["stock/context → stock/examples"]
        self.assertEqual((pair["matched"], pair["excluded"]), (3, 1))
        self.assertEqual(pair["strong"], {"left_only": 0, "right_only": 1})
        self.assertEqual(pair["sermon"], {"left_only": 1, "right_only": 0})
        self.assertEqual(result["cells"]["stock/examples"]["strong"], 1)

    def test_failed_responses(self):
        spec = lab.design(audition=True)
        job = lab.schedule(spec)[0]
        for content, reason, expected in [(" ", "stop", "empty"), ("x", "length", "incomplete"),
                                          ("x", None, "incomplete"), ("</think>y", "stop", "thinking")]:
            self.api.side_effect = [dict(reply(rt.MODEL, content), done_reason=reason)]
            self.assertEqual(lab.observe(spec, job)["issue"], expected)
        self.api.side_effect = [reply("different-model", "reply")]
        with self.assertRaises(ValueError):
            lab.observe(spec, job)

    def test_interruption_tampering_and_offline_replay(self):
        self.enterContext(redirect_stdout(StringIO()))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))/"run"
        spec = lab.design(audition=True)
        self.assertTrue(set(spec["prompts"].values()).isdisjoint(sermon.PROMPTS.values()))
        self.assertEqual(list(spec["systems"]), ["examples"])
        self.assertEqual(len(lab.schedule(spec)), 3)
        spec["identity"] = {"stock": "mock"}
        identity = self.enterContext(patch.object(lab, "identify", return_value=spec["identity"]))
        self.api.side_effect = [reply(rt.MODEL, "</script><script>alert(0)</script>"), KeyboardInterrupt]
        with self.assertRaises(KeyboardInterrupt):
            lab.collect(folder, spec)
        self.assertFalse((folder/"SHA256SUMS").exists())
        path = folder/"answers.jsonl"
        original = path.read_bytes()
        with self.assertRaises(ValueError):
            lab.collect(folder, dict(spec, seeds=[43]), True)
        path.write_bytes(original.replace(b"alert", b"other"))
        with self.assertRaises(ValueError):
            lab.collect(folder, spec, True)
        path.write_bytes(original)
        self.api.side_effect = [reply(rt.MODEL, "A."), reply(rt.MODEL, "B.")]
        lab.collect(folder, spec, True)
        self.assertEqual(self.api.call_count, 4)
        self.assertEqual(identity.call_count, 1)
        self.assertNotIn("<script>alert", (folder/"report.html").read_text())
        lab.verify(folder)
        with self.assertRaises(ValueError):
            lab.collect(folder, spec, True)
        (folder/"summary.txt").write_text("edited")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            lab.verify(folder)
        (folder/"SHA256SUMS").write_text(lab.manifest(folder))
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            lab.verify(folder)
