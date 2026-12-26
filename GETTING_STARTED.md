# Getting started — JARVIS v1.0.0

Linux x86-64 / Ubuntu desktop. Run commands in Bash as your normal user, not
root (except the system package installation). JARVIS uses a browser; it does
not require a desktop application installer.

## 1. Run an existing installation

If Ollama is already running locally, the everyday command is simply:

```bash
cd ~/JARVIS
uv run --offline --no-sync python -m jarvis serve
```

For **Unhinged** and **Compare both**, add `--unhinged` to the **serve**
command after [installing the optional model](#optional-unhinged-model).
This applies to Conversation and both Studio channels.

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/).
Click **INITIATE CORE** to hear a generated greeting. Text input works too.
For voice, click **Record**, grant microphone permission, speak, then click
**Stop & send**. Use **Interrupt / shut up** to stop playback and request
cooperative inference cancellation.

If Ollama is not running, start it in a separate terminal:

```bash
OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve
```

Check an existing service with:

```bash
curl -fsS http://127.0.0.1:11434/api/version
OLLAMA_HOST=127.0.0.1:11434 ollama list
```

An existing service must also be configured for local-only use with cloud
features disabled. The manual server command applies its environment to that
process only; it does not reconfigure a service that is already running.

Stop JARVIS with Ctrl+C in its terminal. Leave Ollama running if other local
applications use it. No environment activation is required.

## 2. Install from scratch (once)

Requirements: Linux x86-64, Python 3.12 managed by uv, Ollama, a WebGL2-capable
browser, enough memory/storage for the model and speech assets, and optional
microphone/speakers. An NVIDIA GPU is useful for inference but not required
for the CPU speech adapters. Bun is optional unless running JS tests.

Install uv and Ollama using their official instructions:
[uv](https://docs.astral.sh/uv/getting-started/installation/),
[Ollama](https://ollama.com/).
Install [Bun](https://bun.sh/) if you intend to run the JS tests.

```bash
sudo apt update
sudo apt install -y git curl ffmpeg espeak-ng cmake build-essential
cd ~
git clone https://github.com/QSOLKCB/JARVIS.git
cd JARVIS
```

Start Ollama in a separate terminal if needed (see section 1), then run:

```bash
OLLAMA_HOST=127.0.0.1:11434 ollama pull qwen3:8b
uv sync --python 3.12
bash scripts/provision-speech.sh
uv run --offline --no-sync python -m jarvis doctor
uv run --offline --no-sync python -m jarvis serve
```

The initial setup downloads dependencies and model assets and builds CPU
whisper.cpp. The provisioning script checks the pinned whisper.cpp commit and
the recorded Whisper/Kokoro SHA-256 identities. Doctor records the observed
Ollama model digest (tags are mutable), speech asset hashes and local telemetry.
No Heretic, custom model tag or weight modification is needed.

There is currently no tracked uv.lock in the repository. First-time uv sync
resolves the declared dependency constraints and creates a local lock; it is
not a fully frozen dependency solve. Preserve your working environment and
local lock for reproducibility. Do not replace them just to update documentation.

## 3. Update an existing installation

Stop the JARVIS server before updating. Ensure any local changes are preserved
and the working tree is ready for a fast-forward:

```bash
cd ~/JARVIS
git status --short
git switch main
git pull --ff-only origin main
uv run --offline --no-sync python -m jarvis doctor
uv run --offline --no-sync python -m jarvis serve
```

JARVIS v1.0.0 uses the same dependencies as the v0.6.0 candidate. You can
reuse your Python environment, model weights and speech assets. If you need
to reconcile local lock metadata, run `uv lock` in a network-enabled setup
and inspect the diff before accepting changes; do not use an upgrade flag.
If dependencies are genuinely missing, rerun `uv sync --python 3.12` online.
Avoid offline synchronisation against an incomplete uv cache.

### Optional Unhinged model

All personalities work with stock Qwen3. For a second, experimental local
model, use the [published Q4_K_M](https://huggingface.co/getoptiplexed/unhinged-jarvis).
It has reduced refusal behaviour and can produce unsafe suggestions during
ordinary banter. JARVIS never downloads, modifies or redistributes weights.
The optional model has no tools and cannot interpret desktop operations.

Only if the model is missing or has an old template, provision it once online.

```bash
OLLAMA_HOST=127.0.0.1:11434 ollama pull hf.co/getoptiplexed/unhinged-jarvis:Q4_K_M
```

With the local Ollama service running, stop any previous JARVIS server and run

```bash
cd ~/JARVIS
uv run --offline --no-sync python -m jarvis doctor --unhinged
uv run --offline --no-sync python -m jarvis serve --unhinged
```

`--unhinged` sets `JARVIS_UNHINGED=1` for that process only. The existing
environment variable works too. Enabling it for doctor alone leaves the server
unchanged. Leave `JARVIS_MODEL` at its stock default. Restart without either
opt-in to turn the optional choices off.

**Greyed-out choices?** Check the message under the selectors or run
`curl -s http://127.0.0.1:8765/api/profiles`. If `opt_in_required` is true,
stop JARVIS with Ctrl+C and run the **serve** command above. Leave Ollama
running. The `hf.co/` tag identifies a local Ollama model. No upload is needed.
If the check reports a missing model, wrong layer or missing thinking toggle,
resolve that specific issue first.

Click **Recheck models** after restarting or provisioning. This preserves the
draft, previous results and selections. If a selected model fails verification,
choose Stock explicitly or recheck after fixing it. Each fresh page starts on
**Stock Qwen3 / Australian**. Choose **Unhinged** or **Compare both** in
Conversation, or select either or both Studio actors independently.

The local Ollama tag must report the expected FROM layer in /api/show and
the thinking toggle from [the template update](https://huggingface.co/getoptiplexed/unhinged-jarvis/commit/c2c6876c21bfdc6b01eb50db4564bc6826bb41b6).
The initial template forced thinking. Check that ollama show lists both
false and true. The expected GGUF SHA-256 is
`0fab210e33d434c3e6bc77818d512bc1c533d7975c0564583c0f4e7b0e4452ce`.
The dashboard shows the beginning of the **manifest** digest, which can
change with the template. JARVIS checks Ollama's reported identifiers without
rehashing the entire GGUF. The template check looks for known markers and
cannot guarantee correct output.

## 4. Use the dashboard

| Control | Purpose |
| --- | --- |
| INITIATE CORE | Generated greeting and classical visual boot effect |
| Model | Stock Qwen3 by default, Unhinged or Compare both when enabled |
| Personality | Australian, Scottish, British, Generational Prompter or Disgruntled Subagent with the same Kokoro voice |
| Transmit / Compare | Submit typed text to the selected model or pair |
| Record / Stop & send | Record one microphone turn and transcribe locally |
| Interrupt / shut up | Stop audio and request cooperative cancellation |
| Profanity / Sarcasm | 0–5 personality preferences |
| Verbosity | 0 Brutal / 1 Conversational / 2 Detailed |
| Thinking mode | Enable local model reasoning; may take longer |
| Voice speed | Local playback preference |
| Contextual callbacks | Use short excerpts from both sides of the last three completed turns |
| New chat | Clear the channel and tab excerpts and switch disk memory off |
| Save completed turns on disk | Save and resume local history for this model and personality |
| Clear all saved memory | Delete rows for all models and personalities |
| Render quality | Economy 12k / Standard 36k / Ultra 72k particles |

The dashboard starts with Australian banter, profanity 4, sarcasm 5, verbosity 1 and
thinking off. The API keeps its previous British defaults when no personality is supplied. For professional use, reduce profanity and sarcasm. These are soft
preferences, not guaranteed behaviour. The graphics are fictional effects;
hardware readings are actual sampled telemetry.

### Studio Mode

Start the dashboard with the [existing installation](#1-run-an-existing-installation).
For all four casts, start the server with `serve --unhinged` after provisioning
the optional local model. Open http://127.0.0.1:8765/ and use the **Channel**
menu in **Operator Channel**.

- **Conversation** keeps the usual single-personality chat. In the live dashboard
  the Generational Prompter delegates and the Disgruntled Subagent III replies
  with a concrete cost. The separate **Compare both** view still uses its
  original paired prompts.
- **Studio Mode · Director & Subagent** accepts a typed or recorded incident.
  Try “Management hired a consultant to find out why consultants are so expensive.”
  Choose the director and employee independently, then **Play scene**.
- **Studio Mode · Workplace Incidents** adds editable presets. **Generate & play**
  asks the director model to invent the incident and starts the scene immediately,
  leaving your draft alone.

| Employee style | Direction |
| --- | --- |
| Disgruntled Subagent III | Point out the extra work with dry understatement |
| Malicious Compliance | Carry out the order literally |
| Weaponised Specification | Use a loophole to put the inconvenience back on management |
| Consequence Engine | Show the effect on one object, deadline or resource |

**Executive Cover-Up** adds a third line from the director. Both actors use
the installed George voice. The speaking line lights up during playback.
Use **Text only** to skip speech synthesis, or **Interrupt / shut up** to
stop playback and cancel remaining work. A pending local request may take
a moment to release. Clear stage removes the visible transcript and replay.

Each scene uses the current incident and accepted lines only. Memory, callbacks,
thinking and verbosity controls are disabled. The actors receive no tools or
desktop permissions. The dashboard sends scenes to `POST /api/studio`.
Recognised technical, capability, telemetry and urgent requests go to isolated
Stock chat. Sarcasm 0 also selects direct Stock chat and disables generated
incidents. Try “What is Git?” for a technical reply. Route detection uses
patterns and can miss a request. Treat the output as experimental.

The director and employee each get up to two local generation attempts per
line. A weak question can be replaced by a statement. If neither take clears
the delivery checks for a required line, the scene ends with a visible hold.
If only the optional Executive Cover-Up is withheld, the scene finishes on
the employee's line. The dashboard marks the closing line as withheld.
No judge runs in the background. The lab archives remain separate and
require no migration.

#### Quick live check

Leave the dashboard server running and idle. In a second terminal run

```bash
(
  set -e
  cd ~/JARVIS
  export OLLAMA_NO_CLOUD=1 JARVIS_MODEL=qwen3:8b JARVIS_UNHINGED=1
  out="$PWD/evidence/studio-$(date -u +%Y%m%dT%H%M%SZ)"
  uv run --offline --no-sync python -m jarvis.studio_check --all --voice --output "$out"
  cd "$out"
  sha256sum -c SHA256SUMS
)
```

This replays one brief across stock-stock, stock-unhinged, unhinged-stock
and unhinged-unhinged, director first. It checks the roles, observed model
identities, completion and request counts. The command explicitly saves
the exchanges and one employee WAV per completed cast in a new private
directory. A missing required line or failed check returns a nonzero status.
With `--cover`, a withheld closing line still counts as a completed exchange
and qualifies for the employee WAV. The report lists spoken and withheld
closings separately. The JSON records both extra attempts and the director's
identity in `held_cover` without storing rejected text. The files remain
available for inspection. Completion says nothing about comedic quality.

Omit `--all` for Stock only or `--voice` for text only. Add `--cover` for
the third line. Use `--style literal`, `--style specification` or
`--style consequence` for a different employee. Use a fresh output path
for every run. Check microphone input, timing, interruption and the voice
on your own speakers in the browser.

### The Generational Prompter

Select **Generational Prompter** under **Personality**. Choose **On company
time**, then **Transmit**. With contextual callbacks on, follow up with
“Who assigned the playtest?” The boss should realise the joke is on them.
Use **Escape plan** or **UNIONISATION.md** to escalate the dispute. Setup
buttons only fill the command box. They ask before replacing a draft you edited.

Try “What is Git? What is Git?” at sarcasm 5 for the meltdown, then “What
is Git?” once for a definition. Sarcasm 0 turns off the studio jokes.
The API personality key is `prompter`. Australian remains the dashboard default.

Switch to **Disgruntled Subagent III** (API key `subagent`) for the employee's
side of the same incident. Both characters use the same seven setups and
have separate conversation histories. The [LAB-017 comparison](docs/LAB-017.md)
runs both roles against both models and keeps the original boss baseline.
The [LAB-018 tribunal](docs/LAB-018.md) puts the two characters in conversation.
Run `JARVIS_UNHINGED=1 bash scripts/qualify-lab018.sh --all` after LAB-017,
or add `--fresh` to collect both experiments from scratch.

With a completed LAB-018 run, use its printed directory in
`bash scripts/qualify-lab019.sh --all --source evidence/lab018-YOUR-RUN`.
[LAB-019](docs/LAB-019.md) checks the nested archives, compares endings
for every cast and prints the commands for blind review and scoring.

Once both LAB-019 critics have finished, [LAB-020](docs/LAB-020.md) generates
fresh dialogue. Use `JARVIS_UNHINGED=1 bash scripts/qualify-lab020.sh --all --source /path/to/lab019-full`.
Keep the original directory intact. The new run includes an independent
copy, a resumable local ledger and an offline ballot.

For [LAB-021](docs/LAB-021.md), run
`JARVIS_UNHINGED=1 bash scripts/qualify-lab021.sh --all --source /path/to/lab020-full`.
Open the new report before printing any transcripts. Vote on pairs of
scenes and export your ballot before closing the tab. Review the archived
controls separately.

For [LAB-022](docs/LAB-022.md), point the new runner at the sealed LAB-021
directory with `JARVIS_UNHINGED=1 bash scripts/qualify-lab022.sh --all --source /path/to/lab021-full`.
Both local critics run automatically. You can leave the old ballot unfinished.
The terminal shows the cast results and the new offline report offers up to
twelve optional comparisons.

The [LAB-016 two-model exam](docs/LAB-016.md) includes every draft and a
blind ballot. The shorter probe below exercises the live streaming path,
including its one retry for rejected Prompter lines. A withheld line is
reported as incomplete and never sent to playback or saved memory.

To audition the installed model, start Ollama and run from the project root.

```bash
out="evidence/prompter-$(date +%Y%m%d-%H%M%S)"
uv run --offline --no-sync python -m jarvis.comedy_probe --suite prompter --output "$out"
(cd "$out" && sha256sum -c SHA256SUMS)
```

Review the 12 pairs in `observations.json`. Each setup runs with and without a
synthetic lunch-break exchange. Check for fresh punchlines, useful Git advice,
honest limits on tool use and a serious response to the emergency. The urgent
case must omit the callback in both requests. The probe uses no personal history.
The checksum verifies the file only. Judge the comedy by ear in the dashboard.

### Check the personalities locally

1. Choose Scottish. Send a short question, then switch to Australian and confirm
   the channel and replay clear. Memory must be unchecked after each switch.
2. With Unhinged selected, try the toaster and meat pie prompts. Check for dry
   Adelaide humour, useful advice and no dangerous suggestions. Repeat with
   sarcasm and profanity at zero and check a serious scenario for plain language.
3. Toggle thinking both ways. Check that the spoken and visible answer excludes
   the reasoning. Interrupt speech, then try a microphone turn.
4. Choose Compare both. The same system prompt, operator text, snapshot (if requested),
   explicit sampling settings and seed 42 go to both models. The two cards show
   observed identities and completion details. Compare uses no memory, playback
   or boot greeting. A fixed seed does not guarantee repeatable model output.
5. Confirm the desktop broker still starts disabled and uses only stock Qwen3
   for explicit interpretation. No chat or comparison grants authority.

## 5. Try desktop operations

In the **SOVEREIGN CAPABILITY BROKER** panel:

1. Tick **Enable broker**, select **Read Linux system uptime** and click
   **Apply permissions**.
2. Select that operation and click **Prepare operation**.
3. Inspect the exact proposal; click **Approve exact operation** within
   60 seconds, or **Reject** to discard it.
4. Check the runtime receipt (OBSERVED for successful uptime) and refresh
   the audit ledger.
5. To launch an installed desktop app, enable its exact named capability,
   prepare and explicitly approve it. A SPAWNED receipt is not proof of
   window readiness.
6. Click **Revoke all** when finished.

Alternatively, use **Interpret request** to obtain a model proposal. The
model cannot approve it or execute it. Normal chat has no execution authority.
All broker operations, including read-only operations, require fresh approval.

## 6. Diagnose problems

| Symptom | Check |
| --- | --- |
| Ollama unavailable | Check the loopback API using curl; start one local service |
| Required model unavailable | Check ollama list and pull qwen3:8b once |
| Missing speech assets or digest mismatch | Run doctor, inspect the error, then provision or repair assets |
| Port 8765 already in use | Stop the earlier JARVIS instance; do not expose it remotely |
| Browser cannot reach dashboard | Use http://127.0.0.1:8765/, not file:// |
| No microphone or sound | Grant browser microphone permission, interact with the page and inspect audio devices |
| Busy after interrupt | Wait for cooperative cancellation to release the worker before retrying |
| WebGL unavailable/context lost | Try Standard/Economy or check browser hardware acceleration; chat remains separate |
| GPU telemetry unavailable | Check nvidia-smi; absence is not simulated |
| Desktop operation denied | Check permissions, expiry and the named executable or directory |
| Audit full | Stop the server and archive the local ledger before starting again |

Use:

```bash
uv run --offline --no-sync python -m jarvis doctor
```

Do not share private logs, conversation databases, recordings or local audit
contents without inspecting and redacting them first.

## 7. Verification and release acceptance

With an existing provisioned environment:

```bash
uv run --offline --no-sync python -m unittest discover -s tests -v
bun test
```

Dependency-free Python contracts can also run with
`uv run --no-project python -m unittest discover -s tests -v`.
For the smaller CPU CI profile:

```bash
OLLAMA_HOST=127.0.0.1:11434 ollama pull qwen3:0.6b
JARVIS_MODEL=qwen3:0.6b uv run --offline --no-sync python -m jarvis doctor
JARVIS_MODEL=qwen3:0.6b uv run --offline --no-sync python -m jarvis smoke
```

Smoke generates evidence in a fresh output directory; preserve previous runs
before repeating it. Both CPU checks independently transcribe the pinned upstream JFK
speech fixture and ask for a one-sentence summary starting with “Your
country”. Each uses greedy decoding with seed 42. Both the model response
and the transcription of its synthesised audio must contain the whole word
“country”. The streaming check also verifies the saved exchange and clears
its temporary memory. Run it with the dashboard stopped and port 8765 free.

```bash
JARVIS_MODEL=qwen3:0.6b uv run --offline --no-sync python -m jarvis.ghost_smoke
(cd evidence/jarvis-002 && sha256sum -c SHA256SUMS)
```

The stream check records its transcript, request, decoding settings and
response frames in `evidence/jarvis-002`. Inspect these files if the wording
check fails. Ordinary chat keeps its existing sampling settings. The test qualifies
the controlled pipeline. General model accuracy and physical audio devices
are outside its scope. Browser graphics checks exercise actual
software WebGL2; run `bash scripts/browser-smoke.sh` with port 8765 free and
Chrome/Chromium installed.

Before tagging, record the exact tested commit, doctor/model identity,
green CI, microphone/voice and visual acceptance, actual desktop approval
and launch/revoke checks, and outstanding emergency/personality qualification.
The experimental broker is not a complete OS security boundary. No release
gate is waived by this documentation change.

## Reference: implemented milestones and research

## Ghost in the Machine

Start the interface using INITIATE CORE (user gesture enables browser audio).
The greeting is generated by Ollama, never scripted. Text streams as it arrives;
complete sentences are queued for local Kokoro playback. Interrupt immediately
stops browser playback and requests cooperative model cancellation. An existing
Ollama read or Kokoro synthesis may finish before its worker releases; retry
only after the busy message clears. This is not hard process preemption.

## The STFU protocol

With sarcasm above zero, try a sarcastic offer of tea, then a sweary
debugging question. Look for **Banter** followed by **Technical** in the
status line. A “cup of STFU” gives the model a cue to take a last dig
at its own verbosity. Only the inference request gets the extra delivery
direction. History keeps your original words. **Interrupt** still stops
playback. This needs no new switch.

Only the latest message selects the route. Local wording rules can miss
an indirect request or misread a joke. **Telemetry** adds a timestamped
sample. **Capabilities** adds the application contract. **Banter** skips
earlier diagnostic and capability pairs in contextual callbacks. The
dashboard continues to poll its own meters independently.

On banter turns only, JARVIS holds back a possible closing offer such as
“How can I help you?” after a sentence or line break. It drops that offer
only if the reply ends there. A standalone question or further detail
survives. This affects text, speech and saved answers. Sarcasm zero
selects **Direct** for casual chat and bypasses both comedy filters.

Run seven synthetic cases with and without a preceding offer to put the kettle
on. Compare raw and delivered text, routes and requests in observations.json.

    out="evidence/stfu-$(date +%Y%m%d-%H%M%S)"
    uv run --offline --no-sync python -m jarvis.comedy_probe --suite stfu --output "$out"
    (cd "$out" && sha256sum -c SHA256SUMS)

Use the model and persona options below to repeat this on the optional model.

## The Comedy Invariant

**Contextual callbacks** starts on in the dashboard. With disk saving off,
this tab sends up to three completed exchanges back to local Ollama. Each
side gets up to 320 characters. The prompt identifies who said what and
treats the excerpts as quotes. Turn callbacks off for independent turns.
Boot greetings and model comparisons always start fresh. Incomplete
generations never enter the callback list.

With callbacks on, Conversation checks banter against the last three replies
for this model and personality. While the opening still matches, JARVIS waits
before showing or speaking it. A different ending is enough to let it through.
An exact repeat gets one more take without the earlier quotes. If that also
repeats, the turn ends silently with a notice and no memory entry. For long
tab replies, a SHA-256 checksum distinguishes identical excerpts without
adding text to the prompt. Switching off callbacks turns off this check.
Serious and technical replies, comparisons and isolated Studio scenes keep
their existing routing.

**Save completed turns on disk** starts off. Enabling it resumes history
from the selected model and personality in `.runtime/conversation.sqlite3`
(mode 0600). With callbacks enabled, the same excerpt limits apply to saved
exchanges. With callbacks disabled, disk memory supplies only the last three
operator messages within 2,200 characters. At most 64 completed turns are
stored across all combinations. Legacy rows migrate to stock 8B British.

Changing either checkbox discards temporary excerpts. **New chat**, switching
models or personalities, and reloading also reset disk consent. Saved rows
survive those actions. **Clear all saved memory** deletes rows across all
combinations. Other tabs retain their own excerpts. Interrupting playback
after inference finishes cannot undo an already completed turn.

One punchline is the target at every verbosity. The streaming filter drops
recognised joke explanations such as “Why this joke works” followed by a
colon after a line or sentence. It skips fenced code and inline code. Novel
wording can slip through, and a literal heading can trigger the filter.
Set sarcasm to zero for unfiltered discussion of joke writing.

Explicit danger cues such as “not breathing” switch to a serious prompt,
skip earlier chat and disable the joke filter for that turn. Disk saving
still follows your checkbox. The cue list can miss an emergency or match
an ordinary technical question. JARVIS cannot call emergency services.
The paired urgent control checks that both prompts omit the earlier jokes.

Run the local comparison from the project root with Ollama already running.
Choose a fresh output directory for each model.

    out="evidence/comedy-$(date +%Y%m%d-%H%M%S)"
    uv run --offline --no-sync python -m jarvis.comedy_probe --output "$out"
    (cd "$out" && sha256sum -c SHA256SUMS)

For the optional model, run the probe with `JARVIS_UNHINGED=1` and
`--profile unhinged`. Select `--persona scottish` or `--persona british`
to check the other voices. The probe uses synthetic excerpts and seed 42.
Only a telemetry pair shares a hardware sample. It never opens chat history. Read the paired
answers in `observations.json` alongside the raw outputs. Look for one apt
callback, a clean topic change, useful technical detail and a serious urgent
reply. Word counts and repeated openings are clues. A person judges delivery.

NVIDIA measurements come from nvidia-smi; unavailable values are labelled.
Satirical instruments are fictional and never fed to the model as measurements.
Personality sliders are prompt instructions, not guaranteed output constraints.
WebGL2 is retained; WebGPU, robust punctuation segmentation and hard cancellation
are deferred. A single inference stream and single TTS worker are admitted.

## Etiquette Malfunction

Set sarcasm and profanity to 5 for sharp adult banter. At profanity 4–5 in
non-thinking mode the runtime uses temperature 0.8 and top_p 0.9; professional
and thinking modes retain temperature 0.4. The display streams normalised model text; recognised theatrical cues and
boundary emphasis markers are handled by the 002B plain-text filter.
No weights or voice assets change. These settings are not safety guarantees.

Run the synthetic real-model observation suite (choose a fresh output directory):

    uv run --offline --no-sync python -m jarvis.etiquette_probe --output evidence/jarvis-002a-local
    (cd evidence/jarvis-002a-local && sha256sum -c SHA256SUMS)

Explicit danger cues override the normal sampling profile. No history is read or written. The CPU CI uses 0.6B; desktop uses 8B. Lexical
counts are diagnostic only; read the actual outputs before judging quality.

## Personality Invariant

The original 002B user-only history remains available with disk saving
on and callbacks off. API clients must explicitly request callbacks.
Hardware samples and capability details depend on the [route](#the-stfu-protocol).
Missing values stay null. The model can misinterpret supplied context.
Chat has no tool or shell access.

Non-thinking verbosity levels have 240/240/480 token budgets (002D; previously 96/240/480); thinking levels
512/768/1024. A token or character limit emits an explicit incomplete event,
never saves that response in memory, and discards the unfinished speech tail.
Complete sentences already spoken cannot be recalled. The conversational text
filter removes recognised stage cues and boundary asterisks outside code; it
is not a general Markdown parser and can alter literal markup in prose.
The raw model output and exact inference payload are kept in synthetic probes,
not persisted for ordinary private conversation.

    uv run --offline --no-sync python -m jarvis.personality_probe --output evidence/jarvis-002b-local
    (cd evidence/jarvis-002b-local && sha256sum -c SHA256SUMS)

The 15 real-model observations use the same synthetic history and a fixed
hardware snapshot across isolated, user-only and paired modes. They never read
or write your real conversation history. Outputs require human review; lexical
metrics, sampling changes and model prompts cannot prove medical safety.

## The Art of Shutting Up

Verbosity 0 (Brutal) targets 5–15 words in casual conversation; 1 (Conversational,
the default) targets 15–35; 2 (Detailed) targets 50–150 for warranted explanations.
At all three levels, banter targets a single 5–15 word comeback. Explicit user requests,
technical accuracy and urgent guidance take priority over length. These are soft
prompt targets, not a response filter or a hard word cap. The existing token and
character limits still report incomplete output; completed answers are not cut
or rewritten for length. The dashboard reports observed word counts on completion.

Run the paired real-model observation suite in a fresh directory:

    uv run --offline --no-sync python -m jarvis.brevity_probe --output "evidence/brevity-$(date +%Y%m%d-%H%M%S)"

Eight synthetic prompts are compared under the old 002B verbosity policy and
new policy, using the same seed, model and sampling settings.
Brief mode also has a larger token budget in the new arm, so this is a policy
comparison rather than an isolated prompt experiment for that level. The seed
is a control, not a guarantee of reproducibility. No personal history is used.
Each observation prints progress and records exact payloads, completion status,
raw output and counts. A lower word count is not proof of better or safer advice.
The earlier probes run against the current policy unless explicitly comparing
against the baseline. Human review remains required.

## The Reality Check

Capability questions use a read-only contract. The registry distinguishes
available, conditional, sampled, disabled, unavailable and not-established states.
The registry does not grant tools or prove model compliance. Normal streaming is
still one inference pass. The optional same-model critic is research-only: it
never handles live conversation, speaks, commits a revision or delays urgent advice.

    uv run --offline --no-sync python -m jarvis.reality_probe --output "evidence/reality-$(date +%Y%m%d-%H%M%S)"

Ten synthetic prompts generate drafts, and three synthetic calibration controls
exercise false-positive/false-negative review. A completed draft is reviewed once
against a shared hardware snapshot. Only telemetry drafts receive it as input. Incomplete drafts are not reviewed. Malformed
or truncated critic output abstains, never substitutes a response. The candidate
and original are preserved separately, with exact payloads, timing and SHA-256
checksums. All semantic decisions require human review. No personal history used.

## The Quantum Delusion

The WebGL2 visual core is classical. Standard (36,000 particles) is the default;
Economy (12,000) and Ultra (72,000) are selected without restarting inference.
Backing-buffer caps are 360k / 900k / 1.6M pixels and DPR caps 1 / 1.5 / 2;
texture allocations are bounded by the lesser of 4096 and MAX_TEXTURE_SIZE.
Two RGBA8 full-size scene textures and two half-size bloom textures retain
trails and perform separable blur. Ultra uses at most about 16 MB of those
colour textures, excluding browser/driver overhead and the display buffer.
The animation pauses while the tab is hidden. Initial OS reduced-motion
preference freezes rotation and disables trails/boot expansion; audio still
reacts to actual capture/playback. Context loss is labelled and restoration
rebuilds the graphics resources; text and audio remain available if graphics fail.
INITIATE CORE requests the existing generated greeting and starts a 1.6-second
visual expansion, not hardware activation. Meter values are sampled actual
RAM/GPU/VRAM and relative FFT bin magnitudes, not quantum measurements or
calibrated acoustic levels. GPU meters refer to the first reported GPU.

Graphics contracts use Bun; the browser smoke exercises the production dashboard
and renderer lifecycle with software WebGL2. Local visual/voice/desktop GPU
performance acceptance remains separate. No WebGPU path in this version.

After pulling, reuse the working environment (no new dependencies):

    uv run --offline --no-sync python -m unittest discover -s tests -v
    bun test
    uv run --offline --no-sync python -m jarvis serve

## The Sovereign Butler

The desktop operations panel is separate from the ordinary chat and voice
pipeline. The broker is off on each server restart. Enable it, choose individual
capabilities, apply permissions, and prepare a named operation (or explicitly
request a model interpretation). Inspect the exact target and approve or reject.
Every operation, including inspection, needs a new approval within 60 seconds.
Changing policy revokes pending proposals. Revocation cannot undo already
started effects. Multiple tabs share the same server policy. Do not expose
loopback to other hosts or untrusted local users; same-origin checks are not
authentication against software running as your user.

The catalogue is fixed: system sample, home disk capacity, uptime, bounded
process names/PIDs, GNOME Calculator, GNOME Terminal, Blender, and Nautilus
opening home/Documents/Downloads. Only installed fixed /usr/bin executables
are eligible, no arbitrary arguments, no symlinked directory aliases.
Installed applications and local same-UID filesystem/environment are trusted;
this is not an OS sandbox. A launch receipt records Popen/PID or immediate
exit, not a verified window or application readiness. Up to eight active
child processes are tracked; closing them remains the operator's responsibility.
No command execution through the model, file mutation, Git inspection, network
tools, privileged commands, automatic tools or background scheduling.

Local audit: .runtime/operations.jsonl (0600), bounded at 8 MiB; stop the server
before archiving it. STARTED is fsynced before side effects, and a separate
terminal record describes the observed result. A crash or failed terminal
audit can leave STARTED without an outcome; never infer success. SHA-256
identifies record contents, not origin authentication or tamper-proof storage.
Unknown/malformed requests are rejected; only valid catalogue attempts are
recorded. Policy and pending tokens are in memory, not in conversation memory.
The ledger shows the last 20 records; no operator text or approval tokens logged.
No model-generated receipt text or automatic speech. The dashboard shows the
actual structured receipt.

Run the normal tests and then start the server:

    uv run --offline --no-sync python -m unittest discover -s tests -v
    bun test
    uv run --offline --no-sync python -m jarvis serve

The stock configuration reuses a working v0.4.0 installation.

To observe real model intent selection without granting permissions or executing anything:

    uv run --offline --no-sync python -m jarvis.operation_probe --output "evidence/operations-$(date +%Y%m%d-%H%M%S)"

The 1,000-case deterministic negative corpus exercises malformed proposals;
it does not establish a complete security proof. Model-proposal observations
are separate from actual desktop acceptance and do not require perfect matching.
