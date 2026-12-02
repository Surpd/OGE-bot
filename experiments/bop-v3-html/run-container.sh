#!/usr/bin/env bash
# Run from the repository root. Postgres and the driver run outside the backend cgroup.
set -euo pipefail

mode=${1:?mode}
slots=${2:?slots}
width=${3:?width}
idle=${4:?idle seconds}
soak=${5:?soak count}
out=${6:?artifact directory}
browser=${7:-shell}
local_smoke=${BOP_LOCAL_SMOKE:-0}
root=$(pwd)
src=experiments/bop-v3-html
mkdir -p "$out"
out=$(realpath "$out")
network=bop-lab-${BASHPID}
pg=${network}-postgres
app=${network}-backend
offline=${network}-offline
driver=${network}-driver
image=oge-bop-$browser
module=lab
comparison=()
if [[ -n "${BOP_COMPARE:-}" ]]; then
  image=oge-compare-$BOP_COMPARE
  module=compare_lab
  comparison=(--comparison)
fi
legacy_visual=true
pilot_ids=
overview=true
if [[ -n "${BOP_RUNTIME:-}" ]]; then
  image=oge-current
  module=lab
  comparison=(--runtime "$BOP_RUNTIME")
  if [[ "$BOP_RUNTIME" != legacy ]]; then legacy_visual=false; fi
  if [[ "$BOP_RUNTIME" == pilot ]]; then
    pilot_ids=$(seq -s, 100 130),$(seq -s, 500 550)
    if [[ -n "${BOP_LESSON:-}" ]]; then pilot_ids=$(seq -s, 10000 10149); fi
  fi
  if [[ "$BOP_RUNTIME" == control && -n "${BOP_LESSON:-}" ]]; then overview=false; fi
fi
channel=
if [[ "$browser" == full ]]; then channel=chromium; fi

cleanup() {
  set +e
  docker inspect "$app" --format '{{json .State}}' > "$out/container-state.json" 2>/dev/null
  docker logs "$app" > "$out/backend.log" 2>&1
  docker cp "$app:/tmp/bop-artifacts/." "$out" >/dev/null 2>&1
  docker rm -f "$app" "$pg" "$offline" "$driver" >/dev/null 2>&1
  docker network rm "$network" >/dev/null 2>&1
}
trap cleanup EXIT

# Offline build of all shipped variants. No runtime page is needed for the catalogue.
if [[ "$mode" != baseline && -z "${BOP_COMPARE:-}" ]]; then
  if [[ "$browser" == direct ]]; then
    docker image inspect "$image" --format '{{range .Config.Env}}{{println .}}{{end}}' |
      grep -Fx 'BOP_DIRECT=1'
  fi
  mkdir -p "$out/static"
  docker run --init --name "$offline" --network none \
    -e PYTHONPATH=. -e BOP_CHANNEL="$channel" "$image" \
    .venv/bin/python "$src/offline.py" /tmp/bop-static
  docker cp "$offline:/tmp/bop-static/." "$out/static"
  chmod -R a+rX "$out/static"
elif [[ -z "${BOP_COMPARE:-}" ]]; then
  image=oge-current
fi
if [[ -n "${BOP_BACKEND_IMAGE:-}" ]]; then
  [[ "$mode" == baseline && -n "${BOP_LESSON:-}" ]]
  image=$BOP_BACKEND_IMAGE
fi

if [[ "$local_smoke" == 1 ]]; then
  docker network create "$network"
else
  docker network create --internal "$network"
fi
docker run -d --name "$pg" --network "$network" \
  -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=bop postgres:17
for _ in {1..30}; do
  if docker exec "$pg" pg_isready -h 127.0.0.1 -U postgres -d bop; then break; fi
  sleep 1
done
runtime_mount=()
allocator=()
if [[ "${BOP_ALLOCATOR:-0}" == 1 ]]; then
  allocator=(-e MALLOC_ARENA_MAX=2 -e MALLOC_TRIM_THRESHOLD_=262144)
fi
python_path=/srv/oge-trainer/$src:/srv/oge-trainer
if [[ "$mode" == baseline ]]; then
  if [[ -z "${BOP_COMPARE:-}" ]]; then
    runtime_mount=(-v "$root/$src:/srv/oge-trainer/$src:ro")
  fi
fi
# Retain a container cgroup and raw logs until after sampling even if the application dies.
publish=()
if [[ "$local_smoke" == 1 ]]; then publish=(--publish 127.0.0.1::8000); fi
docker create --init --name "$app" --network "$network" "${publish[@]}" \
  --memory 512m --memory-swap 512m --cpus .1 \
  "${runtime_mount[@]}" \
  -e "DATABASE_URL=postgresql://postgres:postgres@$pg:5432/bop" \
  -e "PYTHONPATH=${BOP_COMPARE:+/srv/oge-trainer/experiments/bop-v3-compare:}$python_path" \
  -e "BOP_COMPARE=${BOP_COMPARE:-}" -e TELEGRAM_WEBHOOK_SECRET=synthetic-secret \
  -e OGE_PART2_ENABLED=true -e OGE_GRADING_ENABLED=true -e OPENAI_API_KEY=synthetic \
  -e "OGE_VISUAL_LEARNER_ENABLED=$legacy_visual" -e "OGE_VISUAL_V3_USER_IDS=$pilot_ids" \
  -e "OGE_VISUAL_PROGRESS_OVERVIEW_ENABLED=$overview" \
  -e "BOP_RUNTIME=${BOP_RUNTIME:-}" -e "BOP_LESSON=${BOP_LESSON:-}" -e BOP_CHANNEL="$channel" \
  -e "BOP_MATH_LOCK_TRACE=${BOP_MATH_LOCK_TRACE:-0}" \
  -e BOP_MODE="$mode" -e BOP_WIDTH="$width" -e BOP_SLOTS="$slots" -e BOP_IDLE="$idle" \
  -e "BOP_CAPACITY=${BOP_CAPACITY:-4}" -e "BOP_QUEUE_TIMEOUT=${BOP_QUEUE_TIMEOUT:-12}" \
  -e "BOP_SINGLE_PROCESS=${BOP_SINGLE_PROCESS:-0}" \
  -e "BOP_WORKER_THREADS=${BOP_WORKER_THREADS:-0}" "${allocator[@]}" \
  "$image" .venv/bin/uvicorn "$module:app" --host 0.0.0.0 --port 8000 --no-access-log
if [[ "$mode" != baseline ]]; then
  docker cp "${BOP_SHARED_STATIC:-$out/static}" "$app:/tmp/bop-static"
fi
docker image inspect "$image" --format '{"id":"{{.Id}}","bytes":{{.Size}}}' > "$out/image.json"
started_at=$(date +%s.%N)
docker start "$app"
test_flags=("${comparison[@]}")
if [[ -n "${BOP_LESSON:-}" ]]; then
  test_flags+=(--lesson "$BOP_LESSON" --time-scale "${BOP_LESSON_TIME_SCALE:-1}"
              --seed "${BOP_LESSON_SEED:-126}")
  for opt in STUDENTS MINUTES ADMISSION WRITTEN ROLES DRIVER_WORKERS; do
    name=BOP_LESSON_$opt
    flag=${opt,,}
    if [[ -n "${!name:-}" ]]; then test_flags+=("--${flag//_/-}" "${!name}"); fi
  done
fi
if [[ "${BOP_FAULTS:-0}" == 1 ]]; then test_flags+=(--faults); fi
if [[ "$local_smoke" == 1 ]]; then
  port=$(docker port "$app" 8000/tcp)
  python3 "$src/load.py" --cgroup /sys/fs/cgroup --url "http://$port" --out "$out" \
    --started-at "$started_at" --mode "$mode" --idle "$idle" --soak "$soak" \
    --local-smoke "${test_flags[@]}"
else
  pid=$(docker inspect -f '{{.State.Pid}}' "$app")
  cg=/sys/fs/cgroup$(sed -n 's/^0:://p' "/proc/$pid/cgroup")
  printf '%s\n' "$cg" > "$out/cgroup-path.txt"
  docker run --init --name "$driver" --network "$network" --user "$(id -u):$(id -g)" \
    --mount "type=bind,src=$cg,dst=/meter,readonly" \
    --mount "type=bind,src=$root/$src,dst=/lab,readonly" \
    --mount "type=bind,src=$out,dst=/out" \
    oge-current .venv/bin/python /lab/load.py --cgroup /meter --url "http://$app:8000" \
    --started-at "$started_at" --out /out --mode "$mode" --idle "$idle" --soak "$soak" \
    "${test_flags[@]}"
fi
