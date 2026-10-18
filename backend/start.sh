#!/usr/bin/env bash
set -euo pipefail

python manage.py migrate --noinput

# One backend instance runs the web server, Celery worker and its Beat scheduler.
# Exit if either service dies so Docker can restart the whole backend.
pids=()
cleanup() {
    trap - EXIT TERM INT
    kill -TERM "${pids[@]}" 2>/dev/null || true
    wait "${pids[@]}" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 0' TERM INT

celery -A core worker --beat --loglevel=info \
    --concurrency="${CELERY_WORKER_CONCURRENCY:-2}" \
    --schedule=/tmp/unimarket-celerybeat &
pids+=("$!")
"$@" &
pids+=("$!")
set +e
wait -n "${pids[@]}"
status=$?
# A clean but unexpected service exit must also restart the container.
if [ "$status" -eq 0 ]; then status=1; fi
exit "$status"
