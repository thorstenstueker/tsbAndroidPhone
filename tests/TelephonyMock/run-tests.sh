#!/bin/sh
# Runs the tsbTelephony tests against the mock service on a private session bus.
# Usage: dbus-run-session -- tests/TelephonyMock/run-tests.sh
cd "$(dirname "$0")"
python3 -I ./mock_telephony.py 40 > build/mock.log 2>&1 &
MOCK=$!
for i in 1 2 3 4 5 6 7 8 9 10; do grep -q READY build/mock.log 2>/dev/null && break; sleep 0.2; done
./build/linux-x64/telephonytests
RC=$?
kill $MOCK 2>/dev/null
echo "--- mock log ---"; cat build/mock.log
exit $RC
