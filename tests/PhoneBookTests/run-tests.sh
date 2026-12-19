#!/bin/sh
# Runs the phone book tests against a mock of BlueZ's OBEX service on a private bus.
# Usage: dbus-run-session -- tests/PhoneBookTests/run-tests.sh
cd "$(dirname "$0")"
python3 -I ./mock_obex.py 30 > build/mock.log 2>&1 &
MOCK=$!
for i in 1 2 3 4 5 6 7 8 9 10; do grep -q READY build/mock.log 2>/dev/null && break; sleep 0.2; done
./build/linux-x64/phonebooktests
RC=$?
kill $MOCK 2>/dev/null
grep -q RemoveSession build/mock.log || { echo "  FAIL  session not removed"; RC=1; }
for f in $(sed -n 's/^FILE //p' build/mock.log); do
  [ -e "$f" ] && { echo "  FAIL  temporary file left: $f"; RC=1; }
done
echo "--- mock log ---"; cat build/mock.log
exit $RC
