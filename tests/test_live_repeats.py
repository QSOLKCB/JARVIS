"""Live callback boundaries with synthetic Ollama frames. No model or speech assets."""
from contextlib import closing
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from jarvis import comedy, ghost, live_studio as live, runtime as rt

OLD = "Same opening. Same ending."
NEW = "Same opening. A different ending."
PAIRS = [{"user":"one", "assistant":OLD}, {"user":"two", "assistant":"An unrelated answer."}]


def config(**kwargs):
    return live.chat_config({"id":"00000000-0000-4000-8000-000000000006", "text":"The last invoice",
                             "persona":"scottish", "profile":"unhinged", "callbacks":True,
                             "recent":PAIRS, **kwargs})


def response(*parts, reason="stop"):
    rows = [dict(message=dict(content=part)) for part in parts]
    rows.append(dict(done=True, done_reason=reason))
    return io.BytesIO(b"".join(json.dumps(row).encode()+b"\n" for row in rows))


class LiveRepeats(unittest.TestCase):
    def setUp(self):
        self.event = threading.Event()
        self.enterContext(patch.object(rt, "ALLOW_UNHINGED", True))
        self.identity = self.enterContext(patch.object(rt, "model_identity", return_value="manifest"))
        self.open = self.enterContext(patch.object(rt.OPENER, "open"))
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(ghost, "HISTORY", Path(tmp)/"turns.sqlite"))

    def test_same_reply_two_turns_back_never_leaks_a_sentence(self):
        for persona in rt.PERSONAS:
            for profile in ("stock", "unhinged"):
                with self.subTest(persona=persona, profile=profile):
                    self.open.reset_mock()
                    self.open.side_effect = [response(" Same opening. ", "Same ending. "), response(NEW)]
                    frames = list(live.chat(config(persona=persona, profile=profile), self.event))
                    self.assertEqual([f["text"] for f in frames if "text" in f], [NEW])
                    self.assertEqual((frames[-1]["type"], frames[-1]["attempts"]), ("done", 2))
                    first, retry = [json.loads(call.args[0].data) for call in self.open.call_args_list]
                    self.assertIn(OLD, str(first["messages"]))
                    self.assertNotIn(OLD, str(retry["messages"]))
                    self.assertEqual(first["messages"][-1], retry["messages"][-1])
                    self.assertEqual(first["model"], rt.model_name(profile))
                    self.assertEqual(first["model"], retry["model"])
        self.assertFalse(ghost.HISTORY.exists())

    def test_shared_opening_streams_on_divergence_without_retry(self):
        self.open.return_value = response("Same opening. ", "A different ", "ending.")
        stream = live.chat(config(), self.event)
        self.assertEqual(next(stream)["text"], "Same opening. A different ")
        self.assertEqual(next(stream)["text"], "ending.")
        self.assertEqual(next(stream)["attempts"], 1)
        self.open.assert_called_once()

    def test_saved_history_scoped_and_retry_saved_only_on_success(self):
        c = config(memory=True, recent=[])
        ghost.save("first", OLD, bucket=ghost.scope(c))
        ghost.save("other", NEW, bucket=ghost.scope(config(persona="british")))
        self.open.side_effect = [response(OLD), response(OLD)]
        frames = list(live.chat(c, self.event))
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["reason"], "repeated_line")
        self.assertFalse(frames[0]["memory_saved"])
        self.assertNotIn("text", frames[0])
        self.assertEqual(self.open.call_count, 2)
        self.open.side_effect = [response(OLD), response(NEW)]
        frames = list(live.chat(c, self.event))
        self.assertTrue(frames[-1]["memory_saved"])
        with closing(ghost.database()) as db:
            rows = db.execute("SELECT assistant FROM turns WHERE scope=? ORDER BY id", (ghost.scope(c),))
            self.assertEqual(list(rows), [(OLD,), (NEW,)])

    def test_long_tab_reply_uses_full_digest_without_expanding_prompt(self):
        old = "A long first sentence. "*18+"Original ending."
        new = old.replace("Original", "Another")
        digest = hashlib.sha256(old.encode()).hexdigest()
        pair = dict(user="previous", assistant=comedy.excerpt(old), assistant_sha256=digest)
        c = config(recent=[pair])
        self.open.side_effect = [response(old[:350], old[350:]), response(new)]
        frames = list(live.chat(c, self.event))
        self.assertEqual([f["text"] for f in frames if "text" in f], [new])
        for call in self.open.call_args_list:
            prompt = json.loads(call.args[0].data)["messages"]
            self.assertNotIn(digest, str(prompt))
            self.assertNotIn("Original ending", str(prompt))
        for invalid in (None, True, "b"*65, "../"):
            self.assertRaises(ValueError, config, recent=[dict(pair, assistant_sha256=invalid)])
        self.assertRaises(ValueError, config, recent=[dict(pair, assistant="not clipped")])

    def test_no_retry_on_incomplete_cancellation_or_model_change(self):
        self.open.return_value = response(OLD, reason="length")
        frames = list(live.chat(config(), self.event))
        self.assertEqual([f["type"] for f in frames], ["incomplete"])
        self.open.assert_called_once()
        self.open.reset_mock()
        self.open.side_effect = [response(OLD)]
        self.identity.side_effect = ["one", "one", "two"]
        with self.assertRaisesRegex(RuntimeError, "identity changed"):
            next(live.chat(config(), self.event))
        self.open.assert_called_once()
        self.open.reset_mock()
        self.identity.side_effect = None
        self.open.side_effect = [response(OLD), response(NEW)]
        c = config(memory=True, recent=[])
        ghost.save("first", OLD, bucket=ghost.scope(c))
        stream = live.chat(c, self.event)
        self.assertEqual(next(stream)["text"], NEW)
        self.event.set()
        self.assertRaises(ghost.Cancelled, next, stream)
        self.assertEqual(len(ghost.history(bucket=ghost.scope(c))), 2)

    def test_no_history_check_for_serious_turns_or_independent_chat(self):
        for cfg in [config(text="Explain gears"), config(text="Emergency, someone is unresponsive."),
                    config(sarcasm=0), config(recent=[], callbacks=False), config()]:
            with patch.object(ghost, "database", side_effect=AssertionError):
                self.open.return_value = response(OLD if not cfg["callbacks"] else NEW)
                list(live.chat(cfg, self.event))
                self.open.assert_called_once()
                self.open.reset_mock()
