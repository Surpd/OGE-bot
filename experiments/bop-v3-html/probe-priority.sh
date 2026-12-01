#!/usr/bin/env bash
# Change one actual backend policy at a time in throwaway derivatives of the same image.
set -euo pipefail
output=${1:?raw output directory}
context=$(mktemp -d)
trap 'rm -rf "$context"' EXIT
mkdir -p "$output"
lscpu > "$output/cpu.txt"
uname -a > "$output/kernel.txt"
git rev-parse HEAD > "$output/commit.txt"

python3 - "$context" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])
for variant in ("nice0", "learning_routes"):
    source = Path("app/bot/bop_v3") / ("service.py" if variant == "nice0" else "priority.py")
    original = source.read_text()
    if variant == "nice0":
        previous = "os.setpriority(os.PRIO_PROCESS, 0, 5)"
        candidate = "os.setpriority(os.PRIO_PROCESS, 0, 0)"
    else:
        previous = '''    return bool(callback and callback.data and callback.data.startswith((
        "nav:begin:", "p2:check:", "ad:next:", "ad:skip:",
    )))'''
        candidate = '''    if not callback or not callback.data:
        return False
    return callback.data in {"train:personal", "train:mixed", "train:resume", "nav:resume"} or (
        callback.data.startswith((
            "nav:begin:", "p2:check:", "ad:next:", "ad:skip:", "ad:continue:", "ad:similar:",
            "train:number:", "train:family:", "train:story-all:",
        ))
    )'''
    assert original.count(previous) == 1, (variant, source)
    directory = root / variant
    directory.mkdir()
    patched = directory / source.name
    patched.write_text(original.replace(previous, candidate))
    patched.chmod(0o644)
    (directory / "Dockerfile").write_text(
        f"FROM oge-current\nCOPY {source.name} /srv/oge-trainer/{source}\n"
    )
PY

for variant in nice0 learning_routes; do
  docker build -t "oge-priority-$variant" "$context/$variant" > "$output/build-$variant.log" 2>&1
  cp "$context/$variant/"*.py "$output/$variant.py"
done

export BOP_RUNTIME=pilot BOP_LESSON=collision_png
runs=()
for variant in current nice0 learning_routes; do
  image=oge-current
  if [[ "$variant" != current ]]; then image=oge-priority-$variant; fi
  mkdir -p "$output/$variant"
  BOP_BACKEND_IMAGE="$image" bash experiments/bop-v3-html/run-container.sh \
    baseline 1 1000 0 0 "$output/$variant" > "$output/$variant/run.log" 2>&1 &
  runs+=("$!")
done
outcome=0
for pid in "${runs[@]}"; do
  if ! wait "$pid"; then outcome=1; fi
done
exit "$outcome"
