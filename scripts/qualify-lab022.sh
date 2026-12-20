#!/usr/bin/env bash
# Four casts, automated editorial tribunal, offline replay of the archived controls.
set -euo pipefail
usage() {
  echo "Usage: JARVIS_UNHINGED=1 bash scripts/qualify-lab022.sh --all (--source DIR [--output DIR] | --resume DIR) [--expect-run SHA256]" >&2
  exit 1
}
[[ ${1:-} == --all && ${JARVIS_UNHINGED:-} == 1 ]] || usage
shift
src=""
out=""
resume=""
expected=()
while (( $# )); do
  [[ $# -ge 2 && -n $2 ]] || usage
  case "$1" in
    --source) src=$(realpath -e -- "$2") ;;
    --resume) resume=$(realpath -e -- "$2") ;;
    --expect-run) [[ $2 =~ ^[a-f0-9]{64}$ ]] || usage; expected=(--expect-run "$2") ;;
    --output) out=$(realpath -m -- "$2") ;;
    *) usage ;;
  esac
  shift 2
done
cd "$(dirname "$0")/.."
if [[ -n $resume ]]; then
  [[ -z $src && -z $out && -f "$resume/plan.json" ]] || usage
  out=$resume
  mode=(--resume "$out")
else
  [[ -n $src && -f "$src/SHA256SUMS" && -f "$src/baseline/baseline/jury/SHA256SUMS" ]] || usage
  out=${out:-"$PWD/evidence/lab022-$(date -u +%Y%m%dT%H%M%S)-$$"}
  mode=(--source "$src" --output "$out")
fi
export OLLAMA_NO_CLOUD=1 JARVIS_MODEL=qwen3:8b
py=(uv run --offline --no-project --python 3.12 python)
git log -1 --format='%H %s'
"${py[@]}" -m jarvis.lab022 plan
"${py[@]}" -m unittest discover -s tests
bun test
"${py[@]}" -m jarvis.lab022 run --all "${mode[@]}" "${expected[@]}"
(cd "$out" && sha256sum -c SHA256SUMS)
id=$(awk 'NR==2 {print substr($2,1,12)}' "$out/summary.txt")
printf '\nReview with   xdg-open %q\n' "$out/report.html"
printf 'Optional owner score with    uv run --offline --no-project --python 3.12 python -m jarvis.lab022 verify %q --votes ~/Downloads/LAB-022-%s-partial.json --section pairs\n' "$out" "$id"
printf 'Print with    uv run --offline --no-project --python 3.12 python -m jarvis.lab022 print %q --shortlist\n' "$out"
