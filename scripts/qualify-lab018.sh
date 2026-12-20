#!/usr/bin/env bash
# The user must explicitly enable the second model and request all four casts.
set -euo pipefail
cd "$(dirname "$0")/.."
usage() {
  echo "Usage: JARVIS_UNHINGED=1 bash scripts/qualify-lab018.sh --all [--baseline DIR | --resume DIR | --fresh]" >&2
  exit 1
}
[[ ${1:-} == --all && ${JARVIS_UNHINGED:-} == 1 ]] || usage
shift
export OLLAMA_NO_CLOUD=1 JARVIS_MODEL=qwen3:8b
py=(uv run --offline --no-project --python 3.12 python)
stamp="$(date -u +%Y%m%dT%H%M%S)-$$"
out="evidence/lab018-$stamp"
fresh=0
if [[ $# == 0 ]]; then
  # Choose by seal time. Never substitute another run when verification fails.
  base=""
  for seal in evidence/lab017-*/SHA256SUMS; do
    [[ -f "$seal" ]] || continue
    if [[ -z "$base" || "$seal" -nt "$base/SHA256SUMS" ]]; then
      base=$(dirname "$seal")
    fi
  done
  [[ -n "$base" ]] || { echo "No sealed LAB-017 run. Specify --baseline DIR or --fresh." >&2; exit 1; }
elif [[ $# == 1 && $1 == --fresh ]]; then
  fresh=1
  base="evidence/lab017-$stamp"
elif [[ $# == 2 && $1 == --baseline ]]; then
  base=$2
elif [[ $# == 2 && $1 == --resume ]]; then
  out=$2
  base=""
else
  usage
fi
git log -1 --format='%H %s'
"${py[@]}" -m jarvis.lab018 plan
"${py[@]}" -m unittest discover -s tests
bun test
if [[ $fresh == 1 ]]; then
  "${py[@]}" -m jarvis.lab017 run --both --output "$base"
fi
if [[ -n "$base" ]]; then
  echo "Frozen evidence $base"
  "${py[@]}" -m jarvis.lab018 run --all --baseline "$base" --output "$out"
else
  "${py[@]}" -m jarvis.lab018 run --all --resume "$out"
fi
(cd "$out" && sha256sum -c SHA256SUMS)
printf '\nReview with   xdg-open %q\n' "$out/report.html"
printf 'Score with    uv run --offline --no-project --python 3.12 python -m jarvis.lab018 verify %q --votes ~/Downloads/LAB-018-%s.json\n' \
  "$out" "$(awk 'NR==2 {print substr($2,1,12)}' "$out/summary.txt")"
printf 'Print with    uv run --offline --no-project --python 3.12 python -m jarvis.lab018 print %q\n' "$out"
