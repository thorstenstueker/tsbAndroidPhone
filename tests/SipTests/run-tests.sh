#!/bin/sh
# Runs the SIP tests against a simulated registrar on this computer.
cd "$(dirname "$0")"
PORT=${PORT:-25061}
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=localhost -addext subjectAltName=DNS:localhost \
  -addext basicConstraints=critical,CA:FALSE -keyout build/key.pem -out build/cert.pem 2>/dev/null
python3 -I ./mock_sip.py "$PORT" build/cert.pem build/key.pem > build/mock.log 2>&1 &
MOCK=$!
for i in 1 2 3 4 5 6 7 8 9 10; do grep -q READY build/mock.log && break; sleep 0.2; done
./build/linux-x64/siptests "$PORT" "$PWD/build/cert.pem"
RC=$?
sleep 0.3; kill $MOCK 2>/dev/null
expect() { grep -q "$1" build/mock.log && echo "  ok    server: $2" || { echo "  FAIL  server: $2"; RC=1; }; }
expect "ANSWER good SIP/2.0 200 OK 7 OPTIONS" "OPTIONS answered"
expect "ANSWER good SIP/2.0 480 .* 7 INVITE" "INVITE refused while nobody handles calls"
expect "KEEPALIVE good" "keep-alive"
expect "LOGOUT good" "logged out on Stop, confirmed with the password"
expect "TLS-REFUSED" "unknown certificate refused by the client"
[ $(grep -c "REGISTER wrong" build/mock.log) = 2 ] && echo "  ok    server: wrong password tried once" || { echo "  FAIL  wrong password retried"; RC=1; }
[ $(grep -c LOGOUT build/mock.log) = 5 ] && echo "  ok    server: all five accounts logged out" || { echo "  FAIL  not all logged out"; RC=1; }
[ $(grep -c "REGISTER good auth expires 600" build/mock.log) -ge 2 ] && echo "  ok    server: registration renewed" || { echo "  FAIL  not renewed"; RC=1; }
[ $RC = 0 ] || cat build/mock.log
exit $RC
