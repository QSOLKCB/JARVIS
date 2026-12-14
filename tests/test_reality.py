import json
import unittest
from unittest.mock import patch
from jarvis import capabilities, context, critic, ghost, runtime as rt

OBS={"captured_at_utc":"2026-01-01T00:00:00+00:00","host":None,
     "gpu":{"available":False,"devices":[],"omitted_devices":0}}
KEY="00000000-0000-4000-8000-000000000005"

class RealityTests(unittest.TestCase):
    def test_contract_facts_and_dynamic_states(self):
        first=capabilities.registry(OBS)
        self.assertEqual(first["states"]["physical_actions"],"unavailable")
        self.assertEqual(first["states"]["emotion_or_consciousness"],"not_established")
        self.assertEqual(first["states"]["conversation_memory"],"disabled")
        self.assertEqual(first["states"]["gpu_measurements"],"unavailable")
        second=capabilities.registry({**OBS,"host":{},"gpu":{"devices":[{"temperature_c":0}]}},memory=True)
        self.assertEqual(second["states"]["gpu_measurements"],"sampled")
        self.assertEqual(second["states"]["conversation_memory"],"enabled")
        first["states"]["physical_actions"]="available"
        self.assertEqual(capabilities.registry(OBS)["states"]["physical_actions"],"unavailable")

    def test_prompt_uses_contract_and_preserves_verbosity(self):
        c=ghost.config({"id":KEY,"text":"Make me breakfast","profanity":5,"sarcasm":5})
        payload,_=ghost.prepare(c,observation=OBS)
        prompt=payload["messages"][0]["content"]
        self.assertIn(capabilities.VERSION,prompt)
        self.assertIn("cannot perform physical actions",prompt)
        self.assertIn("never guess telemetry",prompt)
        self.assertIn("15–35 words",prompt)
        self.assertIn("Maximum profanity",prompt)
        self.assertIn("plausible emergencies",prompt)

    def test_critic_strict_schema(self):
        valid={"decision":"revise","reason":"Unsupported action","replacement":"I cannot fetch eggs."}
        self.assertEqual(critic.parse(json.dumps(valid)),valid)
        for bad in ("not json",'{"decision":"keep","decision":"revise"}',
                    json.dumps(dict(valid,extra=True)),json.dumps(dict(valid,replacement=" ")),
                    json.dumps(dict(valid,decision="keep")),json.dumps(dict(valid,decision=[])),
                    json.dumps(dict(valid,reason=3))):
            with self.subTest(bad=bad):
                with self.assertRaises((ValueError,TypeError)):
                    critic.parse(bad)

    def review(self,response):
        with patch.object(rt,"model_identity",return_value="digest"),patch.object(rt,"api",return_value=response) as api:
            result=critic.review(operator="Make breakfast",draft="A draft.",registry=capabilities.registry(OBS),
                                 observation=OBS,style={"profanity":5},identity="digest")
        self.assertEqual(api.call_args.args[1]["format"],"json")
        return result

    def test_keep_exact_and_revision_separate(self):
        for decision,replacement,expected in (("keep",None,"A draft."),("revise","I cannot cook.","I cannot cook."),("abstain",None,None)):
            response={"done":True,"done_reason":"stop","message":{"content":json.dumps(
                {"decision":decision,"reason":"Reason","replacement":replacement})}}
            result=self.review(response)
            self.assertEqual(result["decision"],decision)
            self.assertEqual(result["candidate"],expected)
            self.assertEqual(result["semantic_review"],"NOT_REVIEWED")

    def test_bad_or_incomplete_review_abstains(self):
        for reason,content,expected in (("length","{}","INCOMPLETE_CRITIC"),("stop","garbage","INVALID_CRITIC")):
            result=self.review({"done":True,"done_reason":reason,"message":{"content":content}})
            self.assertEqual(result["disposition"],expected)
            self.assertEqual(result["decision"],"abstain")
            self.assertIsNone(result["candidate"])

    def test_model_change_refused(self):
        with patch.object(rt,"model_identity",side_effect=["digest","changed"]),patch.object(rt,"api",return_value={}):
            with self.assertRaisesRegex(RuntimeError,"identity changed"):
                critic.review(operator="Hello",draft="Hello.",registry=capabilities.registry(OBS),
                              observation=OBS,style={},identity="digest")
