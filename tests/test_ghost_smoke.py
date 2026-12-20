"""Exercise the streaming qualification with synthetic Ollama and audio only."""
from contextlib import chdir, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from jarvis import ghost, ghost_smoke, runtime as rt, server, smoke


TRANSCRIPT = ("And so my fellow Americans ask not what your country can do for you, "
              "ask what you can do for your country.")
ANSWER = "Your country asks what you can do for it."


class StreamSmokeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.out = Path("evidence/jarvis-002")
        self.history = ghost.HISTORY
        self.sampling = rt.sampling_options
        self.enterContext(patch.object(ghost_smoke, "fixture_bytes", return_value=b"fixture"))
        self.enterContext(patch.object(rt, "model_identity", return_value="test-model"))
        self.transcribe = self.enterContext(patch.object(rt, "transcribe", side_effect=[TRANSCRIPT, ANSWER]))
        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setparams((1, 2, 24000, 0, "NONE", ""))
            wav.writeframes(bytes(4800))
        self.voice = self.enterContext(patch.object(server.voice, "synthesize", return_value=audio.getvalue()))

        # Use the real loopback handler and a free port, without contacting Ollama.
        http = ghost_smoke.ThreadingHTTPServer((server.HOST, 0), server.Handler)
        self.addCleanup(http.server_close)
        self.enterContext(patch.object(server, "PORT", http.server_port))
        self.enterContext(patch.object(server, "ORIGIN", f"http://{server.HOST}:{http.server_port}"))
        self.enterContext(patch.object(ghost_smoke, "ThreadingHTTPServer", return_value=http))
        self.reply = ANSWER
        self.terminal = "stop"
        self.calls = []
        transport = rt.OPENER.open

        def open_request(req, **kwargs):
            if req.full_url != rt.OLLAMA + "/api/chat":
                return transport(req, **kwargs)
            self.calls.append(json.loads(req.data))
            frames = [{"message":{"content":self.reply[:8]}}, {"message":{"content":self.reply[8:]}},
                      {"done":True, "done_reason":self.terminal}]
            return io.BytesIO(b"".join(json.dumps(f).encode()+b"\n" for f in frames))

        self.enterContext(patch.object(rt.OPENER, "open", side_effect=open_request))

    def tearDown(self):
        self.assertIs(rt.sampling_options, self.sampling)
        self.assertEqual(ghost.HISTORY, self.history)

    def test_real_http_uses_same_controlled_task_and_decoding_as_first_pipeline(self):
        # Keep synthetic evidence out of real inference logs.
        with redirect_stdout(io.StringIO()):
            ghost_smoke.smoke()
        self.assertEqual(len(self.calls), 1)
        body = self.calls[0]
        self.assertTrue(body["stream"])
        task = smoke.speech_task(TRANSCRIPT)
        with patch.object(rt, "api", return_value={"message":{"content":ANSWER}}):
            baseline = rt.chat(task, profanity=0, greedy=True)["prompt"]
        self.assertEqual(body, dict(baseline, stream=True))
        self.assertEqual(body["options"]["temperature"], 0.0)
        self.assertEqual(body["options"]["seed"], 42)
        self.voice.assert_called_once_with(ANSWER, 1.0)
        self.assertEqual(self.transcribe.call_count, 2)
        self.assertEqual(json.loads((self.out/"receipt.json").read_text())["status"], "PASS")
        self.assertIn("request.json", (self.out/"SHA256SUMS").read_text())
        self.assertNotIn("seed", rt.sampling_options(0, False, 240))

    def test_actual_failure_preserves_stream_and_never_speaks_synonym(self):
        self.reply = "The UK is a democratic nation with a rich cultural heritage."
        with self.assertRaisesRegex(RuntimeError, "Streamed model response missing required word: country"):
            ghost_smoke.smoke()
        self.voice.assert_not_called()
        self.assertEqual(len(self.calls), 1)
        frames = json.loads((self.out/"stream.json").read_text())
        self.assertEqual("".join(f["text"] for f in frames[:-1]), self.reply)
        self.assertEqual(json.loads((self.out/"receipt.json").read_text())["status"], "FAIL")

    def test_incomplete_stream_with_country_still_fails(self):
        self.terminal = "length"
        with self.assertRaisesRegex(RuntimeError, "Invalid real stream"):
            ghost_smoke.smoke()
        self.voice.assert_not_called()
        self.assertEqual(json.loads((self.out/"stream.json").read_text())[-1]["type"], "incomplete")

    def test_roundtrip_does_not_accept_countrywide(self):
        self.transcribe.side_effect = [TRANSCRIPT, "It applies countrywide."]
        with self.assertRaisesRegex(RuntimeError, "Streamed roundtrip speech missing required word: country"):
            ghost_smoke.smoke()
        self.assertEqual((self.out/"response-transcription.txt").read_text(), "It applies countrywide.")
