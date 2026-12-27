#!/bin/zsh
# (Re)start the Mac clock. Safe to run any time.
BASE="${0:A:h:h}"
pkill -f "$BASE/worker/clock.py" 2>/dev/null
sleep 1
nohup "$BASE/env/bin/python" "$BASE/worker/clock.py" >> "$BASE/logs/clock.out" 2>&1 &
echo "clock started, pid $!"
