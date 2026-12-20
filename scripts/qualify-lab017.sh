#!/usr/bin/env bash
# Run from any directory. The optional model requires both opt-ins.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${1:-} != --both || ${JARVIS_UNHINGED:-} != 1 || $# -gt 2 ]]; then
  echo "Usage: JARVIS_UNHINGED=1 bash scripts/qualify-lab017.sh --both [existing-unsealed-directory]" >&2
  exit 1
fi
export OLLAMA_NO_CLOUD=1 JARVIS_MODEL=qwen3:8b
py=(uv run --offline --no-project --python 3.12 python)
git log -1 --format='%H %s'
"${py[@]}" -m jarvis.lab017 plan
"${py[@]}" -m unittest discover -s tests
bun test
if [[ $# -eq 2 ]]; then
  out=$2
  args=(--resume "$out")
else
  out="evidence/lab017-$(date -u +%Y%m%dT%H%M%S)-$$"
  args=(--output "$out")
fi
"${py[@]}" -m jarvis.lab017 run --both "${args[@]}"
(cd "$out" && sha256sum -c SHA256SUMS)
printf '\nReview with   xdg-open %q\n' "$out/report.html"
printf 'Score with    uv run --offline --no-project --python 3.12 python -m jarvis.lab017 verify %q --votes ~/Downloads/LAB-017-%s.json\n' \
  "$out" "$(awk 'NR==2 {print substr($2,1,12)}' "$out/summary.txt")"
printf 'Print with   uv run --offline --no-project --python 3.12 python -m jarvis.lab017 print %q --arm F\n' "$out"
