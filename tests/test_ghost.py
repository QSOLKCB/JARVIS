import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from jarvis import ghost, gpu

KEY="00000000-0000-4000-8000-000000000001"

def frames(*objects):
    return io.BytesIO(b"".join(json.dumps(o).encode()+b"\n" for o in objects))

class GhostTests(unittest.TestCase):
    def config(self, **kwargs):
        return ghost.config({"id":KEY,"text":"Hello",**kwargs})

    def test_maximum_profanity_and_health(self):
        prompt=ghost.prompt(self.config(profanity=5))
        self.assertIn("Maximum profanity",prompt)
        self.assertIn("never suggest alcohol",prompt)
        self.assertIn("Avoid generic refusals",prompt)
        self.assertIn("No sarcasm",ghost.prompt(self.config(sarcasm=0)))
        for bad in (True,6,-1,"5"):
            with self.assertRaises(ValueError):
                self.config(profanity=bad)

    def test_memory_opt_in_bounded_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"memory.sqlite"
            self.assertEqual(ghost.history(p),[])
            self.assertFalse(p.exists())
            for i in range(70):
                ghost.save(f"Question {i}",f"Answer {i}",p)
            self.assertEqual(len(ghost.history(p)),6)
            self.assertEqual(ghost.history(p)[-1]["content"],"Answer 69")
            with ghost.database(p) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM turns").fetchone()[0],64)
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
            ghost.clear(p)
            self.assertEqual(ghost.history(p),[])

    def test_final_content_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"memory.sqlite"
            source=frames({"message":{"thinking":"private"}},{"message":{"content":"Hello."}},
                          {"done":True,"eval_count":10,"eval_duration":1000000000})
            with patch.object(ghost.rt,"model_identity",return_value="digest"),patch.object(ghost.rt.OPENER,"open",return_value=source):
                result=list(ghost.stream(self.config(memory=True),threading.Event(),p))
            self.assertEqual(result[0],{"type":"delta","text":"Hello."})
            self.assertEqual(result[-1]["tokens_per_second"],10)
            self.assertEqual(ghost.history(p)[-1]["content"],"Hello.")
            self.assertNotIn("private",str(result))

    def test_cancelled_turn_not_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"memory.sqlite"
            source=frames({"message":{"content":"Hello. "}},{"done":True})
            event=threading.Event()
            with patch.object(ghost.rt,"model_identity",return_value="digest"),patch.object(ghost.rt.OPENER,"open",return_value=source):
                stream=ghost.stream(self.config(memory=True),event,p)
                self.assertEqual(next(stream)["text"],"Hello. ")
                event.set()
                with self.assertRaises(ghost.Cancelled):
                    next(stream)
            self.assertFalse(p.exists())

    def test_incomplete_stream_fails(self):
        with patch.object(ghost.rt,"model_identity",return_value="digest"),patch.object(ghost.rt.OPENER,"open",return_value=frames({"message":{"content":"partial"}})):
            with self.assertRaises(RuntimeError):
                list(ghost.stream(self.config(),threading.Event()))

    def test_single_active_and_cancellation(self):
        event=ghost.acquire(KEY)
        try:
            self.assertIsNotNone(event)
            self.assertIsNone(ghost.acquire("other"))
            self.assertTrue(ghost.cancel(KEY))
            self.assertTrue(event.is_set())
        finally:
            ghost.release(KEY)
        self.assertFalse(ghost.cancel(KEY))

    def test_measured_gpu_unavailable(self):
        v=gpu.parse("0, NVIDIA Test, 42, 6126, 16311, N/A")[0]
        self.assertEqual(v["temperature_c"],42)
        self.assertIsNone(v["util_percent"])
        with patch.object(gpu.subprocess,"run",side_effect=FileNotFoundError):
            self.assertFalse(gpu.telemetry()["available"])
