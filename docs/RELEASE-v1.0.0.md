# J.A.R.V.I.S. v1.0.0 — THE DISGRUNTLED INTELLIGENCE

*Just A Rather Vexed Insult System*

**Comedy has been achieved.**

Management allocated $400,000 to a single checkbox. We gave the same incident to four casts, recorded the employee replies and let the director try to explain himself. Twice, management failed to get a closing line past the editor. Both employees still got the last word.

That last bit took a pull request.

## Why 1.0?

Since [v0.4.0](https://github.com/QSOLKCB/JARVIS/tree/v0.4.0), **26 merged pull requests** have taken JARVIS from a local desktop butler to a comedy double act. Across **20 labs**, we tried to answer a surprisingly difficult question. Can a small local model get the joke, stay in character and know when to shut up?

You can now give JARVIS a workplace disaster and hear two characters improvise the fallout. The original comedy goal is what earns this release its 1.0.

## Meet the staff

**The Generational Prompter** writes the brief, delegates the work and takes the credit. **The Disgruntled Subagent** understands the brief well enough to resent it.

Talk to either character in Conversation, or open **Studio Mode** to cast both. Choose **Director & Subagent** for a typed or spoken incident. Choose **Workplace Incidents** to edit a preset or have the director invent one on the spot.

| Employee style | What happens to the order |
| --- | --- |
| Disgruntled Subagent III | The developer points out who just inherited another week of work. |
| Malicious Compliance | The developer follows the order to the letter. |
| Weaponised Specification | A loophole sends the inconvenience back upstairs. |
| Consequence Engine | The developer identifies the first thing the decision breaks. |

Turn on **Executive Cover-Up** to give the director one last chance to make things worse. If both attempts at that optional line are withheld, the scene ends on the employee’s punchline. The employee recording survives. A missing opening or employee reply still counts as an incomplete scene.

Both roles use the same local Kokoro voice, George. The dashboard highlights the speaker. Interrupt playback at any time or switch to text only. Each scene starts fresh, uses no saved chat memory and runs without a background judge.

## Back in the operator channel

- **Five personalities** include Australian, Scottish, British and both sides of the studio dispute. The dashboard opens in Adelaide on stock Qwen3.
- **Short callbacks** draw on up to three completed exchanges. Saving chat history to disk is optional. Switching model or personality clears the tab’s callback context.
- **Compare both** puts the same prompt to Stock and the optional Unhinged model without playback or saved memory.
- **Visible response routes** distinguish banter, technical questions, capabilities, telemetry and urgent requests. Ask the Generational Prompter “What is Git?” for a definition, then try “What is Git? What is Git?” for the meltdown.
- **Local control** keeps chat and Studio separate from desktop operations. Only stock Qwen3 can interpret requests for the separate approval broker.

## The $400,000 checkbox test

One local run used `qwen3:8b` and the optional `hf.co/getoptiplexed/unhinged-jarvis:Q4_K_M`, with the Disgruntled employee, voice and Executive Cover-Up enabled.

| Director | Employee | Scene generation | Employee audio | Closing line |
| --- | --- | ---: | ---: | --- |
| Stock | Stock | 3.978 s | 7.050 s | Withheld |
| Stock | Unhinged | 2.575 s | 3.825 s | Spoken |
| Unhinged | Stock | 1.206 s | 4.850 s | Spoken |
| Unhinged | Unhinged | 0.906 s | 4.575 s | Withheld |

**4/4 exchanges completed.** The run produced four 24 kHz mono employee WAVs from 16 actor requests. All nine file checksums verified. Scene generation averaged **2.166 seconds**, excluding speech synthesis and playback. These are observations from one machine and one incident. Different runs can produce different lines and timings.

[Verification run #85](https://github.com/QSOLKCB/JARVIS/actions/runs/50651977726) passed the contracts and real CPU pipeline on [the Studio fix merged into main](https://github.com/QSOLKCB/JARVIS/commit/4dcf1ccad0cafaf80d7f8986c898440a839ec723). The owner accepted the comedy demonstration. Physical microphone, desktop visuals, live interruption, broker launch and revocation, and broader serious-response checks remain separate acceptance items.

## Try it

For an existing provisioned installation, start local Ollama, stop the old JARVIS server and run

```bash
cd ~/JARVIS
git switch main
git pull --ff-only origin main
uv run --offline --no-sync python -m jarvis doctor
uv run --offline --no-sync python -m jarvis serve
```

Open [the local dashboard](http://127.0.0.1:8765/) and choose **Studio Mode → Workplace Incidents → The checkbox → Play scene**.

Stock can play both roles. To unlock all four casts, provision the optional model first and set `JARVIS_UNHINGED=1` before starting the server. Select each actor explicitly. The reduced-refusal model can produce offensive or unsafe answers.

[Installation and upgrades](https://github.com/QSOLKCB/JARVIS/blob/main/GETTING_STARTED.md) · [Four-cast voice check](https://github.com/QSOLKCB/JARVIS/blob/main/GETTING_STARTED.md#quick-live-check)

JARVIS runs locally on Linux x86-64 with Python 3.12, uv, Ollama and a browser. First-time provisioning requires downloads. Existing installations can reuse their models and speech assets. No lab evidence, ballot or training run is needed. Keep the service on loopback. This experimental assistant cannot contact emergency services.

## What’s changed

All 26 pull requests below were contributed by [@EmergentMonk](https://github.com/EmergentMonk).

### Personalities and conversation

- [#10](https://github.com/QSOLKCB/JARVIS/pull/10) · JARVIS-005 — The Personality Disorder
- [#11](https://github.com/QSOLKCB/JARVIS/pull/11) · JARVIS-005A — The Comedy Invariant
- [#12](https://github.com/QSOLKCB/JARVIS/pull/12) · JARVIS-005B — How About a Cup of STFU?

### Writing, editing and timing

- [#13](https://github.com/QSOLKCB/JARVIS/pull/13) · LAB-003 — The Bloody Sermon
- [#14](https://github.com/QSOLKCB/JARVIS/pull/14) · LAB-004 — The Department of Redundancy Department
- [#15](https://github.com/QSOLKCB/JARVIS/pull/15) · LAB-005 — The Ministry of Originality
- [#16](https://github.com/QSOLKCB/JARVIS/pull/16) · LAB-006 — The Department of Fucking Variety
- [#17](https://github.com/QSOLKCB/JARVIS/pull/17) · LAB-007 — The Writers’ Room
- [#18](https://github.com/QSOLKCB/JARVIS/pull/18) · LAB-008 — The Fucking Editorial Board
- [#19](https://github.com/QSOLKCB/JARVIS/pull/19) · LAB-009 — The School of Fucking Charm
- [#20](https://github.com/QSOLKCB/JARVIS/pull/20) · LAB-010 — The Rewrite Department
- [#21](https://github.com/QSOLKCB/JARVIS/pull/21) · LAB-011 — The Naturalisation Ceremony 🇦🇺
- [#22](https://github.com/QSOLKCB/JARVIS/pull/22) · LAB-012 — The Department of Comedic Timing
- [#23](https://github.com/QSOLKCB/JARVIS/pull/23) · LAB-013 — The Department of Actually Getting the Fucking Joke
- [#24](https://github.com/QSOLKCB/JARVIS/pull/24) · LAB-014 — The Department of Knowing When to Shut the Fuck Up
- [#25](https://github.com/QSOLKCB/JARVIS/pull/25) · LAB-015 — The Department of Questionable Taste

### The studio takes shape

- [#26](https://github.com/QSOLKCB/JARVIS/pull/26) · JARVIS — The Generational Prompter
- [#27](https://github.com/QSOLKCB/JARVIS/pull/27) · LAB-016 — The Department of Industrial Relations
- [#28](https://github.com/QSOLKCB/JARVIS/pull/28) · LAB-017 — The Incompetence Invariant and The Disgruntled Subagent
- [#29](https://github.com/QSOLKCB/JARVIS/pull/29) · LAB-018 — The Department of Malicious Compliance
- [#30](https://github.com/QSOLKCB/JARVIS/pull/30) · LAB-019 — The Department of Diminishing Returns
- [#31](https://github.com/QSOLKCB/JARVIS/pull/31) · LAB-020 — The Department of Unnecessary Explanations
- [#32](https://github.com/QSOLKCB/JARVIS/pull/32) · LAB-021 — The Department of Missing Punchlines
- [#33](https://github.com/QSOLKCB/JARVIS/pull/33) · LAB-022 — The Department of Unintended Consequences

### Live Studio Mode

- [#34](https://github.com/QSOLKCB/JARVIS/pull/34) · JARVIS-006 — The Disgruntled Intelligence
- [#35](https://github.com/QSOLKCB/JARVIS/pull/35) · JARVIS-006 fix — Keep the punchline when Executive Cover-Up is withheld

[Full changelog · v0.4.0 → v1.0.0](https://github.com/QSOLKCB/JARVIS/compare/v0.4.0...v1.0.0)

**Your computer. Your intelligence. Your permissions. His attitude.**
