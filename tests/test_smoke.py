import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from jarvis import smoke

class SmokeContracts(TestCase):
    def test_real_fixture_clauses(self):
        smoke.require_fixture_transcript(
            "And so, my fellow Americans, ask not what your country can do for you. "
            "Ask what you can do for your country.")
        for bad in ("Please say the word below.", "country",
                    "Ask not what your country can do for you."):
            with self.assertRaises(RuntimeError):
                smoke.require_fixture_transcript(bad)

    def test_roundtrip_requires_whole_word(self):
        smoke.require_country("Serve your COUNTRY.", "roundtrip")
        for bad in ("countrywide", "county", ""):
            with self.assertRaises(RuntimeError):
                smoke.require_country(bad, "roundtrip")

    def test_fixture_identity_refuses_other_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "fixture.wav"
            p.write_bytes(b"not the upstream fixture")
            with patch.object(smoke, "FIXTURE", p):
                with self.assertRaises(RuntimeError):
                    smoke.fixture_bytes()
