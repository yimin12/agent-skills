#!/usr/bin/env bash
# Start whichever vconvert services are not running. Idempotent; prints one line per service.
set -u
HOME_DIR="${VCONVERT_HOME:-/Users/user/project/vedio-converter}"
cd "$HOME_DIR" || { echo "no project at $HOME_DIR"; exit 1; }
. .local/env.sh
export WHISPER_THREADS="${WHISPER_THREADS:-2}"
PGP="${VC_PG_PORT:-5434}"
PG=/opt/homebrew/opt/postgresql@16/bin
mkdir -p .local/logs

up() { nc -z localhost "$1" >/dev/null 2>&1; }

if up "$PGP"; then echo "postgres: up"; else
  $PG/pg_ctl -D .local/pg -o "-p $PGP -k /tmp" -l .local/logs/postgres.log start >/dev/null 2>&1; sleep 2
  up "$PGP" && echo "postgres: started" || echo "postgres: FAILED"; fi

if up 6380; then echo "redis: up"; else
  /opt/homebrew/bin/redis-server --port 6380 --daemonize yes --dir .local --logfile "$PWD/.local/logs/redis.log" >/dev/null; sleep 1
  up 6380 && echo "redis: started" || echo "redis: FAILED"; fi

if up 8000; then echo "api: up"; else
  nohup .venv/bin/uvicorn vconvert.server.api:app --host 127.0.0.1 --port 8000 > .local/logs/api.log 2>&1 &
  sleep 5; up 8000 && echo "api: started" || echo "api: FAILED"; fi

# count the python workers only (each is wrapped by a caffeinate process with the same command line)
n=$(ps -Ao command | grep '[b]in/rq worker videos' | grep -vc caffeinate)
if [ "$n" -ge 4 ]; then echo "workers: $n up"; else
  for i in $(seq 1 $((4 - n))); do
    nohup caffeinate -i .venv/bin/rq worker videos --url "$REDIS_URL" --worker-class rq.worker.SimpleWorker \
      --name "w$i-$(date +%s)" > ".local/logs/worker$i.log" 2>&1 &
  done; sleep 3; echo "workers: had $n, started $((4 - n))"; fi

# one download worker (YouTube imports): network-bound, kept off the whisper workers
d=$(ps -Ao command | grep '[b]in/rq worker downloads' | grep -vc caffeinate)
if [ "$d" -ge 1 ]; then echo "downloader: up"; else
  nohup caffeinate -i .venv/bin/rq worker downloads --url "$REDIS_URL" --worker-class rq.worker.SimpleWorker \
    --name "dl-$(date +%s)" > .local/logs/downloader.log 2>&1 &
  sleep 2; echo "downloader: started"; fi

if up 8080; then echo "web: up"; else
  (cd frontend && nohup npx vite --port 8080 --strictPort > ../.local/logs/frontend.log 2>&1 &)
  sleep 5; up 8080 && echo "web: started" || echo "web: FAILED"; fi

if up 8000 && up "$PGP" && up 6380; then exit 0; else exit 1; fi
