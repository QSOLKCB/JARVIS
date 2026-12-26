import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from jarvis import context, ghost, intent, runtime as rt

KEY = "00000000-0000-4000-8000-000000000005"

def config(**settings):
    return ghost.config({"id": KEY, "text": "Test request", **settings})

def response(content, reason="stop"):
    frames = [{"message": {"thinking": "hidden", "content": content}},
              {"done": True, "done_reason": reason, "eval_count": 5, "eval_duration": 1000000000}]
    return io.BytesIO(b"".join(json.dumps(f).encode()+b"\n" for f in frames))

class Profiles(unittest.TestCase):
    def test_serve_opt_in_precedes_runtime_import_and_keeps_stock_default(self):
        # Exercise a fresh interpreter as the launcher does. Stop before asset checks or binding.
        probe = """
import sys
from types import SimpleNamespace
from jarvis.__main__ import main
def serve():
    from jarvis import runtime
    print(runtime.ALLOW_UNHINGED, runtime.model_name())
sys.modules["jarvis.server"] = SimpleNamespace(serve=serve)
main()
"""
        env = dict(os.environ, JARVIS_MODEL="qwen3:8b")
        env.pop("JARVIS_UNHINGED", None)
        for flags, settings, enabled in (([], {}, False), (["--unhinged"], {}, True),
                                         ([], {"JARVIS_UNHINGED":"1"}, True)):
            run = subprocess.run([sys.executable, "-c", probe, "serve", *flags], cwd=rt.ROOT,
                                 env={**env, **settings}, capture_output=True, text=True, timeout=10, check=True)
            self.assertEqual(run.stdout.strip(), f"{enabled} qwen3:8b")

    @patch.object(rt, "ALLOW_UNHINGED", False)
    def test_default_and_rejection_before_inference(self):
        with patch.object(rt, "api") as api:
            self.assertFalse(rt.profiles()["unhinged"])
            self.assertEqual(config()["profile"], "stock")
            self.assertEqual(config()["persona"], "british")
            with self.assertRaises(rt.ProfileUnavailable):
                config(profile="unhinged")
            with self.assertRaises(rt.ProfileUnavailable):
                ghost.compare(config(), threading.Event())
            for field in ("profile", "persona"):
                for invalid in (True, None, [], "custom", rt.UNHINGED):
                    with self.assertRaises(ValueError):
                        config(**{field: invalid})
            api.assert_not_called()

    @patch.object(rt, "ALLOW_UNHINGED", True)
    def test_local_manifest_layer_and_toggle(self):
        tags = {"models": [{"name": rt.UNHINGED, "digest": "manifest"}]}
        info = {"modelfile": "# generated\nFROM /models/blobs/sha256-"+rt.UNHINGED_SHA256+"\nTEMPLATE ...",
                "template": "/no_think {{ if and $.IsThinkSet (not $.Think) }}<think>\n\n</think>{{ end }}"}
        with patch.object(rt, "api", side_effect=[tags, info]) as api:
            self.assertEqual(rt.model_identity("unhinged"), "manifest")
            api.assert_called_with("/api/show", {"model": rt.UNHINGED})
        for invalid in ({"template": "<think>"}, {"modelfile": "FROM /other"},
                        {"remote_model": "remote"}, {"remote_host": "remote"}):
            with patch.object(rt, "api", side_effect=[tags, {**info, **invalid}]):
                self.assertFalse(rt.profiles()["unhinged"])
        with patch.object(rt, "api", return_value={"models":[]}) as api:
            self.assertIn("ollama pull", rt.profiles()["reason"])
            api.assert_called_once_with("/api/tags")

    @patch.object(rt, "ALLOW_UNHINGED", True)
    def test_every_pair_is_scoped_and_grounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"memory"
            configs = [config(profile=m, persona=v, memory=True, sarcasm=0, profanity=0)
                       for m in ("stock","unhinged") for v in rt.PERSONAS]
            for i,c in enumerate(configs):
                with patch.object(rt, "model_identity", return_value="digest"), \
                     patch.object(rt.OPENER,"open",return_value=response("Test reply.")):
                    frames = list(ghost.stream(dict(c,text=f"fact-{i}"),threading.Event(),p,observation={}))
                    self.assertTrue(frames[-1]["memory_saved"])
            for i,c in enumerate(configs):
                payload,_ = ghost.prepare(c,p,observation={})
                self.assertEqual(payload["model"],rt.model_name(c["profile"]))
                system = payload["messages"][0]["content"]
                for rule in (rt.PERSONAS[c["persona"]], "No sarcasm", "no profanity",
                             "plausible emergencies", "threats", "cannot call"):
                    self.assertIn(rule,system)
                self.assertEqual(str(payload).count("fact-"),1)
                self.assertIn(f"fact-{i}",payload["messages"][1]["content"])
                self.assertNotIn("Test reply",str(payload))
                self.assertNotIn("tools",payload)
            ghost.clear(p)
            for c in configs:
                self.assertEqual(ghost.history(p,ghost.scope(c)),[])

    def test_legacy_rows_stay_stock_british(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"memory"
            with sqlite3.connect(p) as db:
                db.execute("CREATE TABLE turns (id INTEGER PRIMARY KEY, user TEXT, assistant TEXT)")
                db.execute("INSERT INTO turns VALUES (1,'old','reply')")
            db.close()
            self.assertEqual(ghost.history(p,"qwen3:8b|british")[0]["content"],"old")
            self.assertFalse(ghost.history(p,"qwen3:8b|australian"))
            self.assertFalse(ghost.history(p,rt.UNHINGED+"|british"))

    @patch.object(rt,"ALLOW_UNHINGED",True)
    def test_paired_requests_identical_except_model(self):
        with patch.object(rt,"model_identity",side_effect=lambda profile: "digest-"+profile), \
             patch.object(context,"snapshot",return_value={"host":None}) as snap, \
             patch.object(ghost,"database",side_effect=AssertionError), \
             patch.object(rt.OPENER,"open",side_effect=[response("One."),response("Two","length")]) as op:
            result = ghost.compare(config(text="What is my GPU temperature?",persona="australian",think=True),threading.Event())
        snap.assert_called_once()
        requests = [json.loads(call.args[0].data) for call in op.call_args_list]
        self.assertEqual([p.pop("model") for p in requests],[rt.MODEL,rt.UNHINGED])
        self.assertEqual(requests[0],requests[1])
        self.assertTrue(requests[0]["think"])
        self.assertEqual(requests[0]["options"]["seed"],result["seed"])
        self.assertIn("Adelaide",requests[0]["messages"][0]["content"])
        a,b = result["results"]
        self.assertEqual((a["answer"],a["tokens_per_second"]),("One.",5))
        self.assertEqual((b["type"],b["reason"]),("incomplete","token_budget"))
        self.assertFalse(a["memory_saved"] or b["memory_saved"])
        self.assertNotIn("hidden",str(result))

    @patch.object(rt,"ALLOW_UNHINGED",True)
    def test_cancel_or_identity_change_stops_pair(self):
        event = threading.Event()
        def first(*args, **kwargs):
            event.set()
            yield {"type":"done"}
        with patch.object(rt,"model_identity",return_value="digest"), patch.object(ghost,"stream",side_effect=first) as stream:
            with self.assertRaises(ghost.Cancelled):
                ghost.compare(config(),event)
            stream.assert_called_once()
        with patch.object(rt,"model_identity",side_effect=["a","b"]), patch.object(rt.OPENER,"open",return_value=response("Reply.")):
            with self.assertRaisesRegex(RuntimeError,"identity changed"):
                list(ghost.stream(config(profile="unhinged"),threading.Event()))
        for flag in ("memory","boot"):
            with self.assertRaises(ValueError):
                ghost.compare(config(**{flag:True}),threading.Event())

    @patch.object(rt,"ALLOW_UNHINGED",True)
    def test_broker_keeps_stock_identity(self):
        with patch.object(rt,"model_identity",return_value="digest") as identity, patch.object(rt,"api",return_value={}) as api:
            self.assertIsNone(intent.propose("Open Blender", ["blender"]))
            self.assertEqual(api.call_args.args[1]["model"],rt.MODEL)
            self.assertTrue(all(not call.args for call in identity.call_args_list))

    @patch.object(rt,"ALLOW_UNHINGED",True)
    def test_banter_dials_change_delivery_without_changing_models(self):
        for profile in ("stock","unhinged"):
            settings = dict(profile=profile,persona="australian")
            loud,_ = ghost.prepare(config(**settings,sarcasm=5,profanity=4),observation={})
            quiet,_ = ghost.prepare(config(**settings,sarcasm=0,profanity=0),observation={})
            self.assertEqual(loud["model"],quiet["model"])
            self.assertIn("Adelaide shitposter",loud["messages"][0]["content"])
            self.assertIn("Swear naturally",loud["messages"][0]["content"])
            self.assertNotIn("shitposter",quiet["messages"][0]["content"])
            self.assertIn("skip the jokes",quiet["messages"][0]["content"])
            for request in (loud,quiet):
                self.assertIn("plausible emergencies",request["messages"][0]["content"])
                self.assertNotIn("tools",request)
