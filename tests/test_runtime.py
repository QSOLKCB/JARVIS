import unittest
from unittest.mock import patch
from jarvis import runtime as rt

class RuntimeTests(unittest.TestCase):
    def test_text(self):
        self.assertEqual(rt.validate_text(" hello "), "hello")
        for bad in ("", " ", None, "x"*1601):
            with self.assertRaises(ValueError):
                rt.validate_text(bad)

    def test_personality(self):
        self.assertIn("no profanity", rt.prompt_for(0))
        self.assertIn("5/5", rt.prompt_for(5))
        for bad in (-1, 6, True, "3"):
            with self.assertRaises(ValueError):
                rt.prompt_for(bad)

    def test_thinking_not_spoken(self):
        with patch.object(rt, "model_identity", return_value="digest"), patch.object(rt, "api",
                return_value={"message":{"content":"Hello, sir.", "thinking":"private"}}) as api:
            response = rt.chat("hello")
            self.assertEqual(response["answer"], "Hello, sir.")
            self.assertFalse(api.call_args.args[1]["think"])
            self.assertNotIn("thinking", response)
    def test_changed_model_refuses(self):
        with patch.object(rt,"model_identity",side_effect=["a","b"]), patch.object(rt,"api",
                return_value={"message":{"content":"Hello"}}):
            with self.assertRaises(RuntimeError):
                rt.chat("hello")
    def test_absent_local_model_refuses(self):
        with patch.object(rt,"api",return_value={"models":[]}):
            with self.assertRaises(RuntimeError):
                rt.model_identity()
    def test_audio_bounds(self):
        for bad in (b"", b"x"*(rt.MAX_AUDIO+1)):
            with self.assertRaises(ValueError):
                rt.transcribe(bad)

if __name__ == "__main__":
    unittest.main()
