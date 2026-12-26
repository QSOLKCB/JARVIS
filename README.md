# J.A.R.V.I.S.

**Just A Rather Vexed Insult System**

*Artificial Intelligence. Genuine Contempt. Actual Functionality.*

**v1.0.0 — THE DISGRUNTLED INTELLIGENCE** · Experimental local desktop assistant · Linux x86-64

[![Verification](https://github.com/QSOLKCB/JARVIS/actions/workflows/verification.yml/badge.svg?branch=main)](https://github.com/QSOLKCB/JARVIS/actions/workflows/verification.yml)

JARVIS is a QSOL-IMC parody of cinematic AI dashboards, powered by real local
language inference, British neural speech and a deliberately excessive classical
GPU visualisation. The dashboard opens with an Adelaide larrikin running on stock Qwen3.
Switch to a Scottish or British butler, or try either side of the fictional game studio. All replies come from
local inference. Chat has no shell access.

[Read the v1.0.0 release notes](docs/RELEASE-v1.0.0.md) · [Try Studio Mode](GETTING_STARTED.md#studio-mode)

## Run JARVIS

Already installed? If your local Ollama service is running, open a terminal:

```bash
cd ~/JARVIS
uv run --offline --no-sync python -m jarvis serve
```

**Want Unhinged in Conversation or Studio?** If the [optional model](GETTING_STARTED.md#optional-unhinged-model)
is already installed, use this launch command instead.

```bash
uv run --offline --no-sync python -m jarvis serve --unhinged
```

Stock remains selected until you choose **Unhinged** or **Compare both** in
Conversation, or select the Director and Employee independently in either
Studio channel. If you restarted JARVIS with the dashboard open, click
**Recheck models**. No upload is needed.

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

## JARVIS-006 — The Disgruntled Intelligence

Choose **Studio Mode** in the Operator Channel. Give the director an incident
and listen to the developer deal with the consequences. Try **Workplace
Incidents → Anonymous survey**, then switch the employee to **Malicious
Compliance** and play it again. **Executive Cover-Up** gives the director
one last chance to make things worse.

Stock Qwen3 plays both roles by default. With the optional model enabled,
choose either actor independently. George voices both parts and the current
speaker lights up. Each scene starts fresh, with no saved chat history,
desktop actions or editorial tribunal. For a one-to-one conversation, choose
**Disgruntled Subagent III** or **Generational Prompter** in Conversation.

[Try the dashboard and check all four casts](GETTING_STARTED.md#studio-mode).
The live feature needs no lab archives or ballots.

## The Generational Prompter

The boss just caught QA playing the game. Guess who assigned the playtest.

Choose **Operator channel → Personality → Generational Prompter**. Pick one of
seven setups above the command bar, edit it and press **Transmit**. Or use
the microphone. Try “Swarm it! We need a checkbox.” Then ask how the team
managed to unionise before anyone learnt Git.

This is a fictional studio boss inspired by xQc’s vibe coding streams.
George still speaks. Your local model improvises the replies. Chat cannot
launch agents, execute code or create `UNIONISATION.md`.
[Check the mode locally](GETTING_STARTED.md#the-generational-prompter).

## JARVIS-LAB-022 — The Department of Unintended Consequences

What happens when the developer follows a bad order perfectly? Reuse the
director's original lines from LAB-021, try twelve new workplace incidents
and compare all four casts. Both local models judge each distinct pair
twice, with the sides reversed. Owner review is optional and the comedy
shortlist has at most twelve comparisons.

```bash
JARVIS_UNHINGED=1 bash scripts/qualify-lab022.sh --all --source /path/to/lab021-full
```

[Run the tribunal, resume or inspect the results](docs/LAB-022.md).
No completed LAB-021 ballot is required.

## JARVIS-LAB-021 — The Department of Missing Punchlines

The director has ordered a paperless audit. The developer has the signed
printer disposal form. Which exchange would you keep? Try all four casts
on 12 incidents and vote blind in a local browser.

```bash
JARVIS_UNHINGED=1 bash scripts/qualify-lab021.sh --all --source /path/to/lab020-full
```

[Run, resume and score LAB-021](docs/LAB-021.md). Bring the sealed LAB-020
directory. The two models act and the owner judges the scenes.

## JARVIS-LAB-020 — The Department of Unnecessary Explanations

The director discovers Git after shipping version 1.0. How many words
does the developer need? Give both models each role, try a one-word
retort, and let management pass on the comeback. Compare the same
incidents against your frozen LAB-019 scenes in a blind local ballot.

```bash
JARVIS_UNHINGED=1 bash scripts/qualify-lab020.sh --all --source /path/to/lab019-full
```

[Run the four casts, resume a session or review the controls separately](docs/LAB-020.md).
The original archive must include its two-model jury.

## JARVIS-LAB-019 — The Department of Diminishing Returns

Was the second line the punchline? Replay the same 48 hearings at two,
three and four turns, then compare two ways to end a scene early. The
offline ballot hides the casting and records whether each ending earned
a laugh and whether you would keep it.

```bash
bash scripts/qualify-lab019.sh --all --source evidence/lab018-YOUR-RUN
```

Use the sealed LAB-018 directory including its baseline. The replay needs
no running model. [Review all four casts or add two local critics](docs/LAB-019.md).

## JARVIS-LAB-018 — The Department of Malicious Compliance

The director has $400,000 for one checkbox. The employee intends to follow
every instruction. Try all four Stock and Unhinged pairings in 48 local
hearings. Each employee hears exactly the same opening from a given boss.
Grade the results blind, then compare the voices and the consequences.

```bash
JARVIS_UNHINGED=1 bash scripts/qualify-lab018.sh --all
```

[Reuse LAB-017 evidence, start fresh or resume the four-cast trial](docs/LAB-018.md).

## JARVIS-LAB-017 — The Incompetence Invariant

Switch to **Disgruntled Subagent** and try the same setup. The boss has
a vision. The employee has the original ticket.

Compare both roles across six treatments on Stock and Unhinged. The offline
ballot hides the model and treatment. The lab records 1,704 text draws,
including the original LAB-016 requests.

```bash
JARVIS_UNHINGED=1 bash scripts/qualify-lab017.sh --both
```

[Run, resume, score and print the comparison](docs/LAB-017.md).

## JARVIS-LAB-016 — The Department of Industrial Relations

Can the boss survive a one-minute strike? Audition stock Qwen3 and the
optional local Unhinged model on 32 matched cards. The lab keeps all 184
draws and gives you a blind offline ballot. Score punchlines, real Git
questions, emergency guidance and Australian regression checks separately.

```bash
JARVIS_UNHINGED=1 bash scripts/qualify-lab016.sh --both
```

[Run, resume, review and verify the two-model exam](docs/LAB-016.md).

## JARVIS-LAB-015 — The Department of Questionable Taste

You pick the best lines from LAB-014. A separate critic learns your choices.
The frozen LAB-013 writer gets eight shots at each of 24 fresh setups.
Pick your favourites blind and see if the critic can beat the original
judge, first draw, shortest reply and chance.

```bash
uv run --offline --no-project python -m jarvis.lab015 ballot
```

[Ballot, training, exam and recovery](docs/LAB-015.md)

## JARVIS-LAB-014 — The Department of Knowing When to Shut the Fuck Up

> My coffee machine wants me to accept cookies.<br>
> **JARVIS** Only if they're Tim Tams.

An authored lesson for an experiment in comic timing. Start from the
frozen LAB-013 SFT adapter. Teach one copy to find the connection and
another to cut the explanation. Give the original four attempts and
let it pick. Score all the lines blind in an offline report.

```bash
uv run --offline --no-project python -m jarvis.lab014 plan
```

[Training, review and recovery](docs/LAB-014.md) · [Read the lessons](labs/encore/lessons.txt)

## JARVIS-LAB-013 — The Department of Actually Getting the Fucking Joke

Would the joke survive if you swapped the punchlines? Train on 80 pairs
of Australian conversations, then change one detail in 25 unseen pairs.
Compare what JARVIS writes with the lines it recognises. Rate both sides
blind and check when it should drop the joke entirely.

```bash
uv run --offline --no-project python -m jarvis.lab013 plan
```

[Training, blind review and recovery](docs/LAB-013.md) · [Read the lessons](labs/joke/lessons.txt)

## JARVIS-LAB-012 — The Department of Comedic Timing

> I paid a bloke to organise my shed.<br>
> **JARVIS** Archaeology's a skilled trade.<br>
> He found the receipt for the shed.<br>
> **JARVIS** He's hit bedrock.

That's a training example. Can the model land a new joke and leave it there?
Compare 500 original comedy replies with a matched version that turns 100
callbacks into questions. Check that JARVIS still asks when it needs details.

```bash
uv run --offline --no-project python -m jarvis.lab012 plan
```

[Train, compare and rate blind](docs/LAB-012.md) · [Read the scenes](labs/timing/dialogues.txt)

## JARVIS-LAB-011 — The Naturalisation Ceremony 🇦🇺

Can JARVIS tell a compliment from a complaint when the words are identical?
Browse 360 original Australian English lessons, add your own and train a
separate local adapter. Compare answers blind on the AUSTRALIAN-FOR-AIS
pilot, fresh conversations and earlier checks.

```bash
uv run --offline --no-project python -m jarvis.lab011 plan
uv run --offline --no-project python -m jarvis.lab011 editor
```

[Training and blind review](docs/LAB-011.md) · [Corpus guide](labs/naturalisation/README.md)

## JARVIS-LAB-010 — The Rewrite Department

Both takes missed? Write your own punchline. Resume a LAB-009 workshop,
keep the good takes and teach a separate adapter from your rewrites.
Compare stock, the original adapter and the new candidates blind.

```bash
uv run --offline --no-project python -m jarvis.lab010 review
```

[Review, train and compare the candidates](docs/LAB-010.md).
The editor works offline and can import your existing workshop votes.

## JARVIS-LAB-009 — The School of Fucking Charm

Teach a separate Qwen3 adapter when to land a punchline, when to answer
plainly and when to put the jokes away. Start with 80 original lessons,
choose between fresh replies or reuse LAB-008 votes, then compare the
models blind on 24 held-out prompts. The two Clapton checks count separately.

```bash
uv run --offline --no-project python -m jarvis.lab009 plan
```

[Set up the isolated GPU environment, train and take the exam](docs/LAB-009.md).
Training is optional. The desktop assistant and its weights stay unchanged.

## JARVIS-LAB-008 — The Fucking Editorial Board

Four rooms, one shared memory of published punchlines. Replay a sealed LAB-007
run offline and judge the changed picks blind. A separate local music probe
pairs the question about Eric Clapton’s “Cocaine” with “Wonderful Tonight”.
Review refusals, evasions and wrong answers separately.

```bash
uv run --offline --no-project python -m jarvis.lab008 --from-007
uv run --offline --no-project python -m jarvis.lab008 --probe --audition
```

[Compare the editors, run both models and verify the recordings](docs/LAB-008.md).

## JARVIS-LAB-007 — The Writers’ Room

One writer gets four attempts. Four writers get one attempt each. Can the
same editor find a better punchline? Compare both picks blind, then see
which writer supplied each line and where different rooms repeated a joke.

```bash
uv run --offline --no-project python -m jarvis.lab007 --audition
```

[Run the audition or replay sealed LAB-005 and LAB-006 recordings offline](docs/LAB-007.md).

## JARVIS-LAB-006 — The Department of Fucking Variety

Four takes, one punchline. Compare the first answer against a local editor’s
pick in a blind A/B review. Inspect every score and the earlier jokes that
influenced the choice. Try a stock audition or reuse a sealed LAB-005 run
offline with no new inference.

```bash
uv run --offline --no-project python -m jarvis.lab006 --audition
```

[Run, replay and judge the four takes](docs/LAB-006.md).

## JARVIS-LAB-005 — The Ministry of Originality

Can JARVIS invent a punchline without borrowing one from the prompt?
Audition eight approaches on three premises with local Ollama and stock Qwen3 8B.

```bash
uv run --offline --no-project python -m jarvis.lab005 --audition
```

[Run the experiment and review the jokes blind](docs/LAB-005.md).
The offline report compares repeated openings, sentence patterns and endings
across premises. It shows both raw and speaker-corrected counts.

## JARVIS-LAB-004 — The Department of Redundancy Department

Does “Roast me in one line” keep making JARVIS start with “You”?
Hear five takes on each of three setups with the same system prompt.
Run the stock audition from the repository root with local Qwen3 8B installed.

```bash
uv run --offline --no-project python -m jarvis.lab004 --audition
```

[Compare the instructions, including the bare setup, and judge the jokes blind](docs/LAB-004.md).
The study uses fresh local turns and leaves desktop chat unchanged.

## JARVIS-LAB-003 — The Bloody Sermon

Audition an Australian satirist with three fresh setups and a straight face.
Run this from the repository with Ollama and stock Qwen3 8B installed.

```bash
uv run --offline --no-project python -m jarvis.lab003 --audition
```

[Compare five prompts and rate the punchlines blind](docs/LAB-003.md).
The local lab keeps the dashboard settings and both models unchanged.

## JARVIS-005B — How about a cup of STFU?

Offer JARVIS a cup of shut the fuck up. It gets one shot at the comeback
without a lecture on manners or an invitation to contact customer support.

The status line shows which prompt JARVIS used. Complain about the price
of a graphics card and look for **Banter**. Ask how hot your GPU is and
look for **Telemetry**. The dashboard meters keep running either way.
[Try the protocol locally](GETTING_STARTED.md#the-stfu-protocol).

## JARVIS-005A — The Comedy Invariant

Try telling JARVIS how much you spent on a GPU. When it gives you grief,
tell it Reddit would have done that for free. See if it can land the next
line without opening with the same greeting or explaining the punchline.

**Contextual callbacks** starts on. JARVIS gets short excerpts from both
sides of the last three completed exchanges in this tab. **New chat** starts
fresh. Disk storage stays off unless you enable it. See the
[callback and memory settings](GETTING_STARTED.md#the-comedy-invariant).

Across all eight combinations, playful replies aim for one line of 5–15 words.
Technical answers can run longer. Set sarcasm to zero to skip the jokes.

## JARVIS-005 — The Personality Disorder

The dashboard starts with sarcasm at 5, profanity at 4 and conversational brevity.
Dial both down to zero for a straight answer. Choose **Model** and **Personality**
in the operator channel. All four personalities work with both models. The names below identify the combinations.
George remains the speaking voice across all eight.

| Personality | Stock Qwen3 | Unhinged · optional Q4_K_M |
| --- | --- | --- |
| British | The Gentleman | The Disgruntled Butler |
| Scottish | Edinburgh | Glasgow After Midnight |
| Australian | Aussie Larrikin | Aussie Shitposter |
| Generational Prompter | The Generational Prompter | The Generational Prompter · Unhinged |
| Disgruntled Subagent | The Disgruntled Subagent | The Disgruntled Subagent · Unhinged |

For **Aussie Shitposter**, [enable the optional local model](GETTING_STARTED.md#optional-unhinged-model)
and select **Unhinged → Australian**. Try “I've just paid $8.50 for a meat pie
and they want another 50 cents for sauce.” The system prompt aims the joke
at the surcharge. The experimental model can still give dangerous or incorrect
advice. Review its replies critically.

**Compare both** runs the same request through both local models in sequence
and displays the replies side by side. It uses fresh contexts and skips speech
and saved history. Switching model or personality clears the visible channel,
discards replay audio and switches memory off. Saved history stays separate
for each combination. **Clear all saved memory** deletes every combination.

## What JARVIS can do

| Feature | Implementation |
| --- | --- |
| Local intelligence | Loopback Ollama with stock Qwen3 8B, optional Unhinged or the 0.6B stock CPU test profile |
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
a named operation (or ask stock Qwen3 to interpret one), inspect its target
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
| 005 — THE PERSONALITY DISORDER | Model and personality selection, isolated memory and paired comparisons |
| 005A — THE COMEDY INVARIANT | Shorter banter, callbacks and a fresh chat control |
| 005B — HOW ABOUT A CUP OF STFU? | Context by question, visible routes and shorter banter sign-offs |
| 006 — THE DISGRUNTLED INTELLIGENCE | Live Studio Mode, independent casting and improvised workplace incidents |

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
