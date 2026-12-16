import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from jarvis import comedy, comedy_probe, context, dialogue, ghost, plain, runtime as rt


def turn(text, **options):
    return ghost.config({"id":"00000000-0000-4000-8000-000000000005", "text":text,
                         "persona":"australian", "sarcasm":5, "profanity":4, **options})


RAW = "Great. But seriously, how can I help you?"


def response(*args, **kwargs):
    chunks = [{"message":{"content":c}} for c in RAW] + [{"done":True}]
    return io.BytesIO(b"\n".join(json.dumps(c).encode() for c in chunks))


class DialogueTests(unittest.TestCase):
    def test_current_utterance_selects_context(self):
        cases = {
            "banter": ("Morning!", "How about a nice cup of shut the fuck up?",
                       "Would you like some haggis?", "You absolute wanker.",
                       "I installed Kubernetes on the toaster.", "How much did my GPU cost?",
                       "My GPU is hot garbage.", "My graphics card costs more than my car."),
            "telemetry": ("How hot is my GPU?", "GPU temp?", "What's the temperature of the GPU?",
                          "Show CPU load", "How much RAM is free?", "Current VRAM usage?"),
            "technical": ("Help me debug this bloody script", "How do I measure GPU usage?",
                          "What is telemetry?", "Explain how GPU temperature works", "What is the difference between RAM and VRAM?",
                          "Why the fuck does my Python script keep crashing?", "Write a Python test"),
            "capabilities": ("What can you do?", "Is your quantum core real?", "Open Firefox",
                             "Can you make me breakfast?", "What did I tell you yesterday?"),
            "urgent": ("An emergency! Show my current GPU temperature.", "She's not breathing."),
        }
        for kind, examples in cases.items():
            for example in examples:
                with self.subTest(example=example):
                    self.assertEqual(ghost.turn_kind(turn(example, route="telemetry")),kind)
        self.assertEqual(dialogue.route("Hello", boot=True),"greeting")
        self.assertEqual(dialogue.route("Bollocks", sarcasm=0),"direct")

    @patch.object(rt,"model_identity",return_value="digest")
    @patch.object(rt.OPENER,"open",side_effect=response)
    @patch.object(rt,"api",return_value={"message":{"content":RAW}})
    def test_mixed_live_request_and_explanation(self,*mocks):
        sample={"captured_at_utc":"mixed-marker", "host":None}
        for text in ("What's my current GPU temperature? Explain whether it's too hot.",
                     "Check CPU and GPU usage and explain the readings.",
                     "Explain thermal throttling, then show my current GPU temperature.",
                     "Explain the difference between RAM and VRAM. How much RAM is available?"):
            with self.subTest(text=text), patch.object(context,"snapshot",return_value=sample) as snap:
                trace={}
                frames=list(ghost.stream(turn(text),threading.Event(),trace=trace))
                single=rt.chat(text)
                self.assertEqual(snap.call_count,2)
                self.assertEqual(frames[-1]["route"],"telemetry")
                self.assertEqual(single["route"],"telemetry")
                for payload in (trace["payload"],single["prompt"]):
                    self.assertIn("mixed-marker",payload["messages"][0]["content"])
                    self.assertNotIn(comedy.DELIVERY,str(payload))
        with patch.object(context,"snapshot",side_effect=AssertionError):
            for text in ("Explain how to check my current GPU temperature.",
                         "How do I read CPU and GPU usage? Explain the units.",
                         "Explain CPU load. How do I read it?"):
                self.assertEqual(rt.chat(text)["route"],"technical")

    def test_quiet_cue_is_specific_and_yields_to_real_requests(self):
        for text in ("How about a nice cup of STFU?", "Make me a cup of shut the hell up.",
                     "Oh, shut the fuck up.", "A mug of S.T.F.U. for you."):
            self.assertIn(comedy.QUIET_CUE, ghost.prompt(turn(text)))
            self.assertNotIn(comedy.QUIET_CUE, ghost.prompt(turn(text,sarcasm=0)))
        for text in ("Would you like tea?", "Explain what STFU means.", "Shut up and debug this.",
                     "What does STFU mean?", "STFU and open Firefox.",
                     "STFU. My house is on fire."):
            self.assertNotIn(comedy.QUIET_CUE, ghost.prompt(turn(text)))
        c=turn("STFU. My apartment is on fire.", callbacks=True, recent=comedy_probe.TEA)
        payload,_=ghost.prepare(c)
        system,user=payload["messages"]
        self.assertIn("immediate evacuation",system["content"])
        self.assertNotIn("kettle",str(payload))
        self.assertEqual(user["content"],c["text"])

    def test_parting_shot_direction_never_reaches_chat_history_or_serious_turns(self):
        text="How about a nice cup of STFU?"
        with tempfile.TemporaryDirectory() as tmp, patch.object(rt,"model_identity",return_value="digest"), \
             patch.object(rt.OPENER,"open",side_effect=response), patch.object(rt,"api",return_value={"message":{"content":RAW}}):
            path=Path(tmp)/"history"
            trace={}
            c=turn(text,memory=True)
            list(ghost.stream(c,threading.Event(),path,trace=trace))
            last=trace["payload"]["messages"][-1]
            self.assertEqual(last,rt.chat(text)["prompt"]["messages"][-1])
            self.assertIn("Roast yourself",last["content"])
            self.assertEqual(ghost.history(path,ghost.scope(c))[0]["content"],text)
            self.assertEqual(rt.chat(text,sarcasm=0)["prompt"]["messages"][-1]["content"],text)
            self.assertEqual(rt.chat("Explain STFU")["prompt"]["messages"][-1]["content"],"Explain STFU")

    def test_gpu_temperature_distinguishes_zero_and_missing_values(self):
        c=turn("How hot is my GPU?")
        for values,missing in (([],True),([None],True),([None,0],False),([55],False)):
            sample={"gpu":{"devices":[{"temperature_c":v} for v in values]}}
            payload,_=ghost.prepare(c,observation=sample)
            self.assertEqual("GPU temperature is unavailable" in payload["messages"][0]["content"],missing)

    def test_only_requested_facts_reach_system_prompt(self):
        sample={"captured_at_utc":"sample-marker", "host":None}
        with patch.object(context,"snapshot",side_effect=AssertionError):
            for text in ("Bugger.", "What can you do?", "Is your quantum core real?",
                         "Explain caching", "How hot is my GPU?", "Emergency!"):
                c=turn(text)
                kind=ghost.turn_kind(c)
                body,used=ghost.prepare(c,observation=sample)
                system=body["messages"][0]["content"]
                self.assertEqual(used,sample if kind=="telemetry" else None)
                self.assertEqual("sample-marker" in system, kind=="telemetry")
                self.assertEqual("Capability contract" in system, kind=="capabilities")
                self.assertEqual("WebGL2" in system, "quantum core" in text)
                self.assertEqual(comedy.DELIVERY in system, kind=="banter")
                self.assertNotIn("tools",body)
                if kind!="banter":
                    self.assertNotIn("sharpens a punchline",system)
                if kind=="capabilities":
                    self.assertIn('"gpu_measurements":"conditional"',system)
                if kind=="banter":
                    self.assertNotIn("quantum",system)
                    self.assertIn("playful swearing",system)
                    self.assertIn("Swear naturally",system)
                    self.assertNotIn(text,system)

    def test_no_stale_reading_in_banter_but_preserve_setup_and_disk(self):
        recent=[{"user":"Current GPU temp?", "assistant":"sample-marker"},
                {"user":"Any news?", "assistant":"Fancy a cuppa?"}]
        with tempfile.TemporaryDirectory() as tmp, patch.object(context,"snapshot",side_effect=AssertionError):
            path=Path(tmp)/"history"
            for memory in (False,True):
                c=turn("How about a cup of STFU?",callbacks=True,memory=memory,recent=[] if memory else recent)
                if memory:
                    for row in recent:
                        ghost.save(row["user"],row["assistant"],path,ghost.scope(c))
                body,_=ghost.prepare(c,path)
                self.assertNotIn("sample-marker",str(body))
                self.assertIn("Fancy a cuppa?",str(body))
            self.assertIn("sample-marker",str(ghost.history(path,ghost.scope(c))))

    def test_closings_across_all_boundaries_and_lookalikes(self):
        for closing in comedy.SIGNOFFS+("What’s really on your mind?",):
            raw="Good one. "+closing+"\n"
            for cut in range(len(raw)+1):
                stream=plain.PlainStream(banter=True)
                result=stream.feed(raw[:cut])+stream.feed(raw[cut:])+stream.feed("",final=True)
                self.assertEqual(result.strip(),"Good one.")
        for raw in ("How can I help you?", RAW+" Here's what I tried.", "Answer. How can I help you debug it?",
                    "Example. `How can I help you?`", "Example.\n```\nHow can I help you?\n```"):
            stream=plain.PlainStream(banter=True)
            self.assertEqual("".join(stream.feed(c) for c in raw)+stream.feed("",final=True),raw)

    @patch.object(context,"snapshot",side_effect=AssertionError)
    @patch.object(rt,"model_identity",return_value="digest")
    @patch.object(rt.OPENER,"open",side_effect=response)
    @patch.object(rt,"api",return_value={"message":{"content":RAW}})
    @patch.object(rt,"ALLOW_UNHINGED",True)
    def test_consistent_stream_memory_single_and_comparison(self,*mocks):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"history"
            text="Bloody bollocks."
            c=turn(text,memory=True)
            trace={}
            frames=list(ghost.stream(c,threading.Event(),path,trace=trace))
            self.assertEqual(trace["raw_answer"],RAW)
            self.assertEqual(trace["route"],"banter")
            self.assertEqual(frames[-1]["route"],"banter")
            self.assertEqual("".join(f.get("text","") for f in frames).strip(),"Great.")
            self.assertEqual(ghost.history(path,ghost.scope(c))[-1]["content"],"Great.")
            single=rt.chat(text,persona="australian",sarcasm=5,profanity=4)
            self.assertEqual(single["prompt"]["messages"],trace["payload"]["messages"])
            self.assertEqual(single["answer"],"Great.")
            results=ghost.compare(turn(text),threading.Event())["results"]
            self.assertEqual([(r["route"],r["answer"]) for r in results],[("banter","Great.")]*2)
            for config in (turn(text,sarcasm=0),turn("Explain caching."),turn("Emergency!")):
                frames=list(ghost.stream(config,threading.Event()))
                self.assertEqual("".join(f.get("text","") for f in frames),RAW)
                self.assertEqual(rt.chat(config["text"],sarcasm=config["sarcasm"])["answer"],RAW)

    def test_observation_probe_has_no_live_history_and_one_paired_reading(self):
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
             patch.object(rt,"model_identity",return_value="digest"), \
             patch.object(ghost,"database",side_effect=AssertionError), \
             patch.object(context,"snapshot",return_value={"host":None}) as snapshot, \
             patch.object(rt.OPENER,"open",side_effect=response):
            out=Path(tmp)/"probe"
            comedy_probe.probe(out,suite="stfu")
            snapshot.assert_called_once()
            rows=json.loads((out/"observations.json").read_text())
            self.assertEqual(len(rows),2*len(comedy_probe.STFU))
            for a,b in zip(rows[::2],rows[1::2]):
                kind=a["terminal"]["route"]
                self.assertEqual(b["request"]["route"],kind)
                self.assertEqual(b["request"]["observation"] is not None,kind=="telemetry")
                self.assertEqual("kettle" in str(b["request"]),kind!="urgent")
                self.assertEqual(b["answer"],"Great." if kind=="banter" else RAW)
