#!/bin/sh
# Calls against a simulated exchange. Needs python3-cryptography.
cd "$(dirname "$0")"
PORT=${PORT:-25161}; D=build/calls; mkdir -p $D
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=localhost -addext subjectAltName=DNS:localhost \
  -addext basicConstraints=critical,CA:FALSE -keyout $D/key.pem -out $D/cert.pem 2>/dev/null
python3 ./mock_pbx.py "$PORT" $D/cert.pem $D/key.pem > $D/mock.log 2>&1 &
MOCK=$!
for i in 1 2 3 4 5 6 7 8 9 10; do grep -q READY $D/mock.log && break; sleep 0.2; done
timeout 40 ./build/linux-x64/siptests "$PORT" "$PWD/$D/cert.pem" calls
RC=$?
sleep 0.2; kill $MOCK 2>/dev/null
expect() { grep -q "$1" $D/mock.log && echo "  ok    exchange: $2" || { echo "  FAIL  exchange: $2"; RC=1; }; }
expect "bad 0 tones 1\*9#" "our packets decrypted, key tones 1*9#"
expect "ACK-ROUTE <sip:p2;lr>,<sip:p1;lr>" "route set in the right order"
expect "GOT 487 1 INVITE" "CANCEL answered"
expect "HOLD-ANSWER recvonly" "hold answered"
[ $RC = 0 ] || cat $D/mock.log
exit $RC
