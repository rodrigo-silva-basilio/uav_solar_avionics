#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
C=$(cd firmware && make test 2>&1 | grep -cE "\bok\b")
PY=$(PYTHONPATH=. python3 -m pytest -q -s 2>&1 | grep -cE "\bok\b")
K=$(PYTHONPATH=. python3 firmware/test/test_shared_constants.py | grep -cE "^[A-Z][A-Z0-9_]* ")
printf "  C unit checks       (make test)      %4d\n" "$C"
printf "  Python unit checks  (pytest -q -s)   %4d\n" "$PY"
printf "  shared constants    (one test case)  %4d\n" "$K"
printf "  %-36s %4d\n" "TOTAL" "$((C + PY + K))"
