import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from jarvis import ghost, runtime as rt

KEY="00000000-0000-4000-8000-000000000004"
OBS={"captured_at_utc":"2026-01-01T00:00:00+00:00","host":None,
     "gpu":{"available":False,"devices":[],"omitted_devices":0}}

def config(**kwargs):
    return ghost.config({"id":KEY,"text":"Hello",**kwargs})

class BrevityStreamTests(unittest.TestCase):
    def test_paired_prompt_profiles_keep_other_settings(self):
        c=config(profanity=5,sarcasm=5,verbosity=1)
        old,_=ghost.prepare(c,observation=OBS,style="baseline",seed=42)
        new,_=ghost.prepare(c,observation=OBS,seed=42)
        self.assertEqual(old["options"],new["options"])
        self.assertEqual(new["options"]["seed"],42)
        self.assertEqual(old["messages"][1:],new["messages"][1:])
        self.assertIn("Concise spoken answer.",old["messages"][0]["content"])
        self.assertIn("5–15 words",new["messages"][0]["content"])
        self.assertIn("Maximum profanity",new["messages"][0]["content"])
        self.assertIn("plausible emergencies",new["messages"][0]["content"])
        self.assertNotIn(OBS["captured_at_utc"],new["messages"][0]["content"])
        for seed in (True,-1,2147483648):
            with self.assertRaises(ValueError):
                ghost.prepare(c,observation=OBS,seed=seed)

    def test_no_word_cap_or_memory_truncation(self):
        answer=" ".join(["word"]*80)+"."
        source=io.BytesIO((json.dumps({"message":{"content":answer}})+"\n"+json.dumps({"done":True})+"\n").encode())
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"history.sqlite"
            with patch.object(rt,"model_identity",return_value="digest"),patch.object(rt.OPENER,"open",return_value=source):
                frames=list(ghost.stream(config(verbosity=0,memory=True),threading.Event(),path,observation=OBS))
            self.assertEqual("".join(f["text"] for f in frames[:-1]),answer)
            self.assertEqual(frames[-1]["type"],"done")
            self.assertEqual(frames[-1]["words"],80)
            self.assertEqual(ghost.history(path)[-1]["content"],answer)

    def test_live_configuration_cannot_select_research_baseline(self):
        c=config(style="baseline",seed=42)
        payload,_=ghost.prepare(c,observation=OBS)
        self.assertNotIn("seed",payload["options"])
        self.assertIn("one sharp comeback and stop",payload["messages"][0]["content"])
