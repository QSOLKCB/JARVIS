# J.A.R.V.I.S.

**Just A Rather Vexed Insult System**

*Artificial Intelligence. Genuine Contempt. Actual Functionality.*

**v0.4.0 — THE SOVEREIGN BUTLER** · Experimental local desktop assistant · Linux x86-64

[![Verification](https://github.com/QSOLKCB/JARVIS/actions/workflows/verification.yml/badge.svg?branch=main)](https://github.com/QSOLKCB/JARVIS/actions/workflows/verification.yml)

JARVIS is a QSOL-IMC parody of cinematic AI dashboards, powered by real local
language inference, British neural speech and a deliberately excessive classical
GPU visualisation. Stock Qwen3 weights, no canned conversational responses, no
cloud inference, and no arbitrary shell access.

## Run JARVIS

Already installed? If your local Ollama service is running, open a terminal:

```bash
cd ~/JARVIS
uv run --offline --no-sync python -m jarvis serve
```

Open **[http://127.0.0.1:8765/](http://127.0.0.1:8765/)** in your browser.
Click **INITIATE CORE**, then type a message or use **Record** and **Stop & send**.
Press Ctrl+C in the server terminal to stop JARVIS.

If Ollama is not already running, start it in a separate terminal first:

```bash
OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve
```

Do not start a second Ollama server on the same port. The local service must
already have the required model. See [Getting started](GETTING_STARTED.md)
for first-time setup, model provisioning, updates, troubleshooting and tests.

## First installation

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
[Ollama](https://ollama.com/) using their official Linux instructions.
Start local Ollama as above. On Ubuntu, run:

```bash
sudo apt update
sudo apt install -y git curl ffmpeg espeak-ng cmake build-essential
cd ~
git clone https://github.com/QSOLKCB/JARVIS.git
cd JARVIS
OLLAMA_HOST=127.0.0.1:11434 ollama pull qwen3:8b
uv sync --python 3.12
bash scripts/provision-speech.sh
uv run --offline --no-sync python -m jarvis doctor
uv run --offline --no-sync python -m jarvis serve
```

First-time setup requires internet access and sufficient disk space. Subsequent
runs reuse local assets. Bun is only needed for JavaScript tests; no Node.js/npm,
Docker or Kubernetes is required. Dependency resolution is not yet frozen by a
committed uv.lock; see the installation guide for this limitation.

## What JARVIS can do

| Feature | Implementation |
| --- | --- |
| Local intelligence | Stock Qwen3 8B through loopback Ollama; 0.6B CPU test profile |
| Listening | CPU whisper.cpp, tiny.en model, explicitly recorded microphone audio |
| Speaking | CPU Kokoro neural speech, British George voice (bm_george) |
| Conversation | Streamed answers, sentence playback, interruption and optional bounded memory |
| Personality | Adjustable profanity, sarcasm, verbosity, thinking and voice speed |
| Graphics | WebGL2, 12k/36k/72k particles, plasma, orbital rings, trails and bloom |
| Measurements | Actual Linux RAM/CPU-load and NVIDIA GPU/VRAM snapshots; measured audio bands |
| Desktop broker | Separately authorised system inspection and fixed application/directory launches |
| Research | Synthetic observations, exact model identities and SHA-256 evidence |

## The Sovereign Butler

The desktop operations panel is separate from normal conversation. It starts
disabled. Enable the broker, select capabilities, apply permissions, prepare
a named operation (or ask the local model to interpret one), inspect its target
and approve it explicitly within 60 seconds.

Available operations include reading a system snapshot, home disk capacity,
uptime and bounded process names/PIDs; launching GNOME Calculator, GNOME
Terminal or Blender; and opening Home, Documents or Downloads in Nautilus.
The relevant fixed /usr/bin executable must be installed.

The model proposes; the classical broker authorises and executes. The dashboard
displays actual runtime receipts. A SPAWNED receipt confirms process creation,
not a visible window or completed task. No automatic operations, arbitrary
paths/arguments, file mutation, privileged commands or unrestricted shell access.
Permissions and pending approvals reset on server restart. Revocation cannot
undo an already-started effect. The broker is not an OS sandbox; it trusts the
local user and installed applications.

## Project history

| Milestone | Contribution |
| --- | --- |
| 001 — THE AWAKENING | Real local speech-to-speech, text and graphical core |
| 002 — THE GHOST IN THE MACHINE | Streaming, cooperative interruption, memory and telemetry |
| 002A — THE ETIQUETTE MALFUNCTION | Personality settings and cleaner speech |
| 002B — THE PERSONALITY INVARIANT | Runtime grounding, bounded history and incomplete dispositions |
| 002D — THE ART OF SHUTTING UP | Soft conversational length targets |
| 002E — THE REALITY CHECK | Capability registry and research-only critic |
| 003 — THE QUANTUM DELUSION | Cinematic classical GPU visualisation |
| 004 — THE SOVEREIGN BUTLER | Permission-controlled desktop operations |

The 002C endurance/attractor investigation is deferred. The same-model critic
remains research-only; no automatic correction or additional critic latency
is introduced into ordinary chat.

## Verify and explore

```bash
uv run --offline --no-sync python -m jarvis doctor
uv run --offline --no-sync python -m unittest discover -s tests -v
bun test
```

[Getting started](GETTING_STARTED.md) covers operation, research probes and
desktop acceptance. [Roadmap](ROADMAP.md) records planned milestones and release
gates. [Engineering invariants](AGENTS.md) records the development constraints.

This is experimental software, not a medical or emergency service. Model
outputs can be wrong; conversational claims are not evidence of execution.
Use loopback only, never expose the server to a network. The core is a
classical GPU visualisation, not quantum computing. CI does not establish
desktop acceptance, general safety or a complete security proof.

See [LICENSE](LICENSE) for licensing.

**Your computer. Your intelligence. Your permissions. His attitude.**
