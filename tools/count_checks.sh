#!/usr/bin/env bash
# Count the automated checks from their printed "ok" lines. Exits nonzero,
# and says the count is not valid, if any suite failed or printed FAIL.
set -uo pipefail
cd "$(dirname "$0")/.."

C_OUT=$(cd firmware && make test 2>&1);                      C_RC=$?
PY_OUT=$(PYTHONPATH=. python3 -m pytest -q -s 2>&1);          PY_RC=$?
K_OUT=$(PYTHONPATH=. python3 firmware/test/test_shared_constants.py 2>&1); K_RC=$?

count() { grep -cE "$1" <<<"$2" || true; }
C=$(count "\bok\b" "$C_OUT")
PY=$(count "\bok\b" "$PY_OUT")
K=$(count "^[A-Z][A-Z0-9_]* " "$K_OUT")
FAILS=$(( $(count "\bFAIL\b" "$C_OUT") + $(count "\bFAIL\b" "$PY_OUT") ))

printf "  C unit checks       (make test)      %4d\n" "$C"
printf "  Python unit checks  (pytest -q -s)   %4d\n" "$PY"
printf "  shared constants    (one test case)  %4d\n" "$K"
printf "  %-36s %4d\n" "TOTAL" "$((C + PY + K))"

if (( C_RC || PY_RC || K_RC || FAILS )); then
    printf "\n  NOT A VALID COUNT: %d FAIL line(s); exit status make=%d " \
        "$FAILS" "$C_RC"
    printf "pytest=%d constants=%d\n" "$PY_RC" "$K_RC"
    exit 1
fi
