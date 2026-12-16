import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from jarvis import context, ghost, plain, runtime as rt

KEY="00000000-0000-4000-8000-000000000003"
OBS={"captured_at_utc":"2026-01-01T00:00:00+00:00","host":None,
     "gpu":{"available":False,"devices":[],"omitted_devices":0}}

def config(**kwargs):
    return ghost.config({"id":KEY,"text":"Hello",**kwargs})

def stream_frames(*frames):
    return io.BytesIO(b"".join(json.dumps(f).encode()+b"\n" for f in frames))

class InvariantTests(unittest.TestCase):
    def test_normalization_is_chunk_independent(self):
        text="*Ah*, *brilliant*. **snaps fingers** You *really* did that. 2 * 2 and 2*2. x_y #42. \x60*p\x60."
        expected="Ah, brilliant.  You really did that. 2 * 2 and 2*2. x_y #42. \x60*p\x60."
        self.assertEqual(plain.normalize(text),expected)
        for split in range(len(text)+1):
            f=plain.PlainStream()
            self.assertEqual(f.feed(text[:split])+f.feed(text[split:])+f.feed("",final=True),expected)
        f=plain.PlainStream()
        self.assertEqual("".join(f.feed(ch) for ch in text)+f.feed("",final=True),expected)

    def test_preserve_code_and_arithmetic(self):
        text="Example: \x60\x60\x60\n*p = x*y;\n**p = 2;\n\x60\x60\x60\n2 * 2"
        self.assertEqual(plain.normalize(text),text)

    def test_grounding_records_missing_values(self):
        with patch.object(rt,"telemetry",side_effect=OSError),patch.object(context.gpu,"telemetry",return_value={"available":False,"devices":[]}):
            snap=context.snapshot()
        self.assertIsNone(snap["host"])
        self.assertFalse(snap["gpu"]["available"])
        self.assertIn("cannot perform physical actions",context.grounding(snap))
        self.assertIn("Null means unavailable",context.grounding(snap))

    def test_grounding_only_measured_gpu_fields(self):
        host={"ram_total_bytes":100,"ram_available_bytes":40,"load_1m":0.1,"logical_cpus":2}
        device={"index":"0","name":"untrusted text","temperature_c":53,"used_mib":6104,"total_mib":16311,"util_percent":None}
        with patch.object(rt,"telemetry",return_value=host),patch.object(context.gpu,"telemetry",return_value={"available":True,"devices":[device]}):
            snap=context.snapshot()
        self.assertEqual(snap["gpu"]["devices"][0]["temperature_c"],53)
        self.assertIsNone(snap["gpu"]["devices"][0]["util_percent"])
        self.assertNotIn("untrusted text",context.grounding(snap))

    def test_memory_modes_and_actual_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"history.sqlite"
            ghost.save("Earlier operator fact","Assistant catchphrase",p)
            c=config(memory=True)
            isolated,_=ghost.prepare(c,p,"isolated",OBS)
            users,_=ghost.prepare(c,p,"user_only",OBS)
            paired,_=ghost.prepare(c,p,"paired",OBS)
            self.assertEqual(len(isolated["messages"]),2)
            self.assertIn("Earlier operator fact",users["messages"][1]["content"])
            self.assertNotIn("Assistant catchphrase",str(users))
            self.assertEqual(paired["messages"][2],{"role":"assistant","content":"Assistant catchphrase"})
            self.assertNotIn(OBS["captured_at_utc"],users["messages"][0]["content"])
            ghost.save("Newest user fact","x"*3000,p)
            self.assertIn("Newest user fact",str(ghost.conditioning(p)))
            self.assertNotIn("x"*100,str(ghost.conditioning(p)))

    def test_verbosity_budgets(self):
        self.assertEqual([ghost.token_budget(config(verbosity=v)) for v in range(3)],[240,240,480])
        self.assertEqual([ghost.token_budget(config(verbosity=v,think=True)) for v in range(3)],[512,768,1024])

    def test_token_limit_explicit_and_not_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"history.sqlite"
            trace={}
            source=stream_frames({"message":{"content":"*Hello*. Partial answer"}},
                                 {"done":True,"done_reason":"length"})
            with patch.object(rt,"model_identity",return_value="digest"),patch.object(rt.OPENER,"open",return_value=source):
                frames=list(ghost.stream(config(memory=True),threading.Event(),p,observation=OBS,trace=trace))
            self.assertEqual("".join(f["text"] for f in frames[:-1]),"Hello. Partial answer")
            self.assertEqual(frames[-1]["type"],"incomplete")
            self.assertEqual(frames[-1]["reason"],"token_budget")
            self.assertFalse(frames[-1]["memory_saved"])
            self.assertFalse(p.exists())
            self.assertEqual(trace["raw_answer"],"*Hello*. Partial answer")
            self.assertEqual(trace["disposition"],"INCOMPLETE")

    def test_character_limit_not_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"history.sqlite"
            source=stream_frames({"message":{"content":"word "*700}},{"done":True})
            with patch.object(rt,"model_identity",return_value="digest"),patch.object(rt.OPENER,"open",return_value=source):
                frames=list(ghost.stream(config(memory=True),threading.Event(),p,observation=OBS))
            self.assertEqual(frames[-1]["reason"],"character_budget")
            self.assertFalse(p.exists())
            self.assertLessEqual(sum(len(f.get("text","")) for f in frames),rt.MAX_ANSWER)

    def test_complete_normalized_history_and_raw_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"history.sqlite"
            trace={}
            source=stream_frames({"message":{"content":"*Ah"}},{"message":{"content":"*, sir."}},{"done":True})
            with patch.object(rt,"model_identity",return_value="digest"),patch.object(rt.OPENER,"open",return_value=source):
                frames=list(ghost.stream(config(memory=True),threading.Event(),p,observation=OBS,trace=trace))
            self.assertEqual("".join(f["text"] for f in frames[:-1]),"Ah, sir.")
            self.assertEqual(ghost.history(p)[-1]["content"],"Ah, sir.")
            self.assertEqual(trace["raw_answer"],"*Ah*, sir.")
            self.assertTrue(frames[-1]["memory_saved"])

    def test_legacy_chat_does_not_report_truncation_as_success(self):
        with patch.object(rt,"model_identity",return_value="digest"),patch.object(context,"snapshot",return_value=OBS),patch.object(rt,"api",return_value={"done_reason":"length","message":{"content":"partial"}}):
            with self.assertRaisesRegex(RuntimeError,"incomplete"):
                rt.chat("Hello")
