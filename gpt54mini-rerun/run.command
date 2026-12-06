#!/bin/zsh
set -eu
TASK_DIR="${0:A:h}"
TASK_PYTHON="$TASK_DIR/../../negotiation-memory-assistant/.venv/bin/python"
if [[ ! -x "$TASK_PYTHON" ]]; then
  TASK_PYTHON="python3"
fi
exec "$TASK_PYTHON" "$TASK_DIR/run_experiments.py" --run
