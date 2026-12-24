#!/bin/sh
# Runs the test files at the same time. PYTHON=/usr/bin/python3 tests/run.sh picks a Python.
cd "$(dirname "$0")" || exit 1
logs=$(mktemp -d) || exit 1
trap 'rm -rf "$logs"' EXIT
pids=
for file in test_*.py; do
    "${PYTHON:-python3}" -B "$file" >"$logs/$file" 2>&1 &
    pids="$pids $!:$file"
done
status=0
for entry in $pids; do
    file=${entry#*:}
    if wait "${entry%%:*}"; then
        echo "ok   $file: $(grep '^Ran ' "$logs/$file")"
    else
        status=1
        echo "FAIL $file"
        cat "$logs/$file"
    fi
done
exit $status
