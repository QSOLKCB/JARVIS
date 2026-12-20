#!/usr/bin/env bash
# Archive replay by default. Only --jury enables local critic requests.
set -euo pipefail
usage() {
  echo "Usage: bash scripts/qualify-lab019.sh --all --source DIR [--expect-run SHA256] [--output DIR] [--jury]" >&2
  exit 1
}
[[ ${1:-} == --all ]] || usage
shift
source_dir=""
out=""
expected=()
jury=""
while (( $# )); do
  if [[ $1 == --jury ]]; then
    [[ ${JARVIS_UNHINGED:-} == 1 ]] || { echo "The jury requires JARVIS_UNHINGED=1" >&2; exit 1; }
    jury="--jury"
    shift
    continue
  fi
  [[ $# -ge 2 && -n $2 ]] || usage
  case "$1" in
    --source) source_dir=$(realpath -e -- "$2") ;;
    --expect-run) [[ $2 =~ ^[a-f0-9]{64}$ ]] || usage; expected=(--expect-run "$2") ;;
    --output) out=$(realpath -m -- "$2") ;;
    *) usage ;;
  esac
  shift 2
done
[[ -f "$source_dir/SHA256SUMS" && -n "$source_dir" ]] || usage
cd "$(dirname "$0")/.."
export OLLAMA_NO_CLOUD=1 JARVIS_MODEL=qwen3:8b
unset JARVIS_UNHINGED
py=(uv run --offline --no-project --python 3.12 python)
out=${out:-"$PWD/evidence/lab019-$(date -u +%Y%m%dT%H%M%S)-$$"}
git log -1 --format='%H %s'
"${py[@]}" -m jarvis.lab019 plan
"${py[@]}" -m unittest discover -s tests
bun test
"${py[@]}" -m jarvis.lab019 run --all --source "$source_dir" "${expected[@]}" --output "$out"
(cd "$out" && sha256sum -c SHA256SUMS)
if [[ -n "$jury" ]]; then
  JARVIS_UNHINGED=1 "${py[@]}" -m jarvis.lab019 jury "$out" --both
  (cd "$out/jury" && sha256sum -c SHA256SUMS)
fi
id=$(awk 'NR==2 {print substr($2,1,12)}' "$out/summary.txt")
printf '\nReview with   xdg-open %q\n' "$out/report.html"
printf 'Score with    uv run --offline --no-project --python 3.12 python -m jarvis.lab019 verify %q %s --votes ~/Downloads/LAB-019-%s.json\n' "$out" "$jury" "$id"
printf 'Print with    uv run --offline --no-project --python 3.12 python -m jarvis.lab019 print %q\n' "$out"
