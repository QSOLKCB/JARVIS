from contextlib import chdir
import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from jarvis import smoke

class SmokeContracts(TestCase):
    def test_speech_task_keeps_observed_transcript_and_rejects_synonym(self):
        transcript = ("And so my fellow Americans ask not what your country can do for you, "
                      "ask what you can do for your country.")
        # A plausible summary can still miss the word required for the audio check.
        reply = "The speech asks individuals to contribute to their nation."
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.enterContext(patch.object(smoke, "fixture_bytes", return_value=b"fixture"))
        self.enterContext(patch.object(smoke.rt, "doctor", return_value={}))
        self.enterContext(patch.object(smoke.rt, "transcribe", return_value=transcript))
        self.enterContext(patch.object(smoke.rt, "model_identity", return_value="test"))
        voice = self.enterContext(patch.object(smoke.rt, "Voice"))
        api = self.enterContext(patch.object(smoke.rt, "api",
                                           return_value={"message": {"content": reply}}))
        with self.assertRaisesRegex(RuntimeError, "Model response missing required word: country"):
            smoke.smoke()
        api.assert_called_once()
        voice.assert_not_called()
        out = Path("evidence/jarvis-001")
        evidence = json.loads((out/"response.json").read_text())
        self.assertEqual(evidence["answer"], reply)
        self.assertEqual(evidence["route"], "technical")
        self.assertEqual(json.loads((out/"receipt.json").read_text())["status"], "FAIL")
        payload = evidence["prompt"]
        self.assertEqual(payload, api.call_args.args[1])
        task = payload["messages"][-1]["content"]
        self.assertIn("Speech: " + transcript, task)
        self.assertTrue(task.endswith('Begin your sentence with the exact words "Your country".'))
        self.assertEqual(payload["options"]["temperature"], 0)
        self.assertEqual(payload["options"]["seed"], 42)
        ordinary = smoke.rt.chat(task, profanity=0)
        self.assertEqual(ordinary["prompt"]["options"]["temperature"], 0.4)
        self.assertNotIn("seed", ordinary["prompt"]["options"])

    def test_real_fixture_clauses(self):
        smoke.require_fixture_transcript(
            "And so, my fellow Americans, ask not what your country can do for you. "
            "Ask what you can do for your country.")
        for bad in ("Please say the word below.", "country",
                    "Ask not what your country can do for you."):
            with self.assertRaises(RuntimeError):
                smoke.require_fixture_transcript(bad)

    def test_roundtrip_requires_whole_word(self):
        smoke.require_country("Serve your COUNTRY.", "roundtrip")
        for bad in ("countrywide", "county", ""):
            with self.assertRaises(RuntimeError):
                smoke.require_country(bad, "roundtrip")

    def test_fixture_identity_refuses_other_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "fixture.wav"
            p.write_bytes(b"not the upstream fixture")
            with patch.object(smoke, "FIXTURE", p):
                with self.assertRaises(RuntimeError):
                    smoke.fixture_bytes()
