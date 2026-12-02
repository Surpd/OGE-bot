#!/usr/bin/env bash
# Three isolated copies of the same single-instance backend and database, one CI host.
set -euo pipefail
output=${1:?raw output directory}
: "${BOP_LESSON:?scenario name}"
mkdir -p "$output"
lscpu > "$output/cpu.txt"
uname -a > "$output/kernel.txt"
git rev-parse HEAD > "$output/commit.txt"
runs=()
for profile in legacy control pilot; do
  mkdir -p "$output/$profile"
  BOP_RUNTIME="$profile" bash experiments/bop-v3-html/run-container.sh \
    baseline 1 1000 0 0 "$output/$profile" > "$output/$profile/run.log" 2>&1 &
  runs+=("$!")
done
outcome=0
for pid in "${runs[@]}"; do
  if ! wait "$pid"; then outcome=1; fi
done
exit "$outcome"
