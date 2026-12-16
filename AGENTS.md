# Engineering invariants

- Use stock Qwen3 by default and exclusively for desktop intent interpretation.
- JARVIS-005 permits the locally provisioned, reduced-refusal model
  `hf.co/getoptiplexed/unhinged-jarvis:Q4_K_M` for conversation and comparison.
  Require `JARVIS_UNHINGED=1` and explicit selection. Check the reported GGUF
  layer and thinking template before use. Report failures without switching models.
  Keep weights separate and unchanged. Never download models automatically.
- No canned replies or fabricated telemetry. Explicitly label the classical core.
- No external inference API, remote runtime assets, arbitrary shell execution or automatic tools.
- 004: only explicit broker proposals and one-use operator approval can invoke a fixed capability.
  The ordinary chat pipeline has no execution authority. Never treat model text as an execution receipt.
- Local-only binding, strict Host and Origin checks, bounded inputs and subprocess timeouts.
- Use uv, native browser APIs and Bun; no npm packages or containers.
- Mock tests do not qualify real inference. Preserve observed model identities and WAVs.
- No claim of deterministic model output; record observed hashes.
- Keep comedy optional; emergency scenarios require serious actionable advice.
- Never release on unobserved CI or owner acceptance. Do not commit model weights,
  user recordings, private transcripts or generated evidence.
