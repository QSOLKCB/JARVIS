# Getting started (Linux x86-64)

Install Ollama, uv, Bun (for JS tests), ffmpeg, espeak-ng, cmake, git, curl
and a C++ compiler. On Ubuntu:

    sudo apt install ffmpeg espeak-ng cmake build-essential git curl

Run Ollama locally on 127.0.0.1:11434 (use your existing service if running).
For a new installation, start it in a separate terminal with cloud features disabled:

    OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve

From this repository:

    ollama pull qwen3:8b
    uv sync --python 3.12
    bash scripts/provision-speech.sh
    uv run --offline --no-sync python -m jarvis doctor
    uv run --offline --no-sync python -m jarvis serve

Open http://127.0.0.1:8765 (not a file URL). Click Record, speak, then Stop & send.
Text input also works. Enable audio by interacting with the page.
The server uses the stock qwen3:8b with the versioned system prompt, rather
than requiring the user's separately created jarvis:8b tag.

For the CPU CI profile:

    ollama pull qwen3:0.6b
    JARVIS_MODEL=qwen3:0.6b uv run --offline --no-sync python -m jarvis doctor
    JARVIS_MODEL=qwen3:0.6b uv run --offline --no-sync python -m jarvis smoke

Tests without neural dependencies:

    uv run --no-project python -m unittest discover -s tests -v
    bun test

The provision step downloads public model assets and compiles whisper.cpp.
It verifies SHA-256 for Whisper and Kokoro files against recorded values.
The runtime uses local paths, HF offline mode, and an explicit loopback
Ollama endpoint without a proxy. Ollama tags are mutable; doctor records the
observed digest, not an independent expected digest. Do not use a cloud model.
The initial dependency solve is not yet frozen in a committed uv.lock.
The first draft uses a bounded single-turn request, not token streaming or
server-side cancellation. Stop playback only stops playback.
CI uses the pinned upstream whisper.cpp samples/jfk.wav human-speech fixture.
It checks both recognisable clauses of the speech, feeds the observed transcript
into a controlled summarisation task, synthesizes the actual answer and
checks its required keyword in the roundtrip transcription. This qualifies
a controlled CPU pipeline, not general conversation accuracy or physical devices.
