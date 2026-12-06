#!/bin/zsh
set -o pipefail
task_dir="${0:A:h}"
project_dir="${task_dir:h:h}"
repo_dir="${E1_REPO_DIR:-${project_dir}/negotiation-memory-assistant}"
python_bin="${repo_dir}/.venv/bin/python"
if [[ ! -x "$python_bin" ]]; then
  print -u2 "Cannot find the project's Python environment: $python_bin"
  exit 1
fi
cd -- "$task_dir" || exit 1
"$python_bin" -u "$task_dir/run_e1.py" "$@" 2>&1 | tee -a "$task_dir/run.log"
exit $?
