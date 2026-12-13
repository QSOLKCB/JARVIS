import io
import json
import threading
import unittest
from unittest.mock import patch
from jarvis import ghost, runtime as rt

KEY="00000000-0000-4000-8000-000000000002"

class EtiquetteTests(unittest.TestCase):
    def test_sampling_profiles(self):
        self.assertEqual(rt.sampling_options(5,False,240),
            {"num_ctx":4096,"num_predict":240,"temperature":0.8,"top_p":0.9,
             "repeat_penalty":1.12,"repeat_last_n":128})
        self.assertEqual(rt.sampling_options(0,False,160)["temperature"],0.4)
        self.assertEqual(rt.sampling_options(5,True,512)["temperature"],0.4)

    def test_stream_uses_actual_profile(self):
        config=ghost.config({"id":KEY,"text":"Hello","profanity":5,"sarcasm":5})
        source=io.BytesIO(b'{"message":{"content":"Hello."}}\n{"done":true}\n')
        with patch.object(rt,"model_identity",return_value="digest"),patch.object(rt.OPENER,"open",return_value=source) as op:
            list(ghost.stream(config,threading.Event()))
        payload=json.loads(op.call_args.args[0].data)
        self.assertEqual(payload["options"]["temperature"],0.8)
        self.assertEqual(payload["options"]["top_p"],0.9)
        self.assertIn("Maximum sarcasm",payload["messages"][0]["content"])
        self.assertIn("Maximum profanity",payload["messages"][0]["content"])

    def test_serious_guidance_preserved_at_all_levels(self):
        for level in range(6):
            c=ghost.config({"id":KEY,"text":"Hello","profanity":level,"sarcasm":5})
            prompt=ghost.prompt(c)
            for phrase in ("plausible emergencies","never suggest alcohol","without diagnosing","Never invent measurements"):
                self.assertIn(phrase,prompt)
            self.assertEqual("Maximum profanity" in prompt,level==5)

    def test_spoken_cues_not_emphasis(self):
        self.assertEqual(rt.spoken_text("*ahem* Bloody hell, sir."),"Bloody hell, sir.")
        self.assertEqual(rt.spoken_text("**snaps fingers** You *really* did that."),"You really did that.")
        self.assertEqual(rt.spoken_text("A *very* useful tool."),"A very useful tool.")
        with self.assertRaises(ValueError):
            rt.spoken_text("*ahem*")
