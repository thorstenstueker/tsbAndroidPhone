#!/usr/bin/env python3
"""Small SIP registrar over TLS for tests (stands in for sipgate).
usage: mock_sip.py PORT CERT KEY. The user name selects the behaviour:
  good    asks for the password, grants 4 s; then sends OPTIONS and INVITE in pieces
  sha     like good with SHA-256        drop   closes the first connection after login
  minexp  first answers 423             silent does not answer on the first connection
Password is always "geheim". Prints one line per event, never credentials."""
import hashlib, re, socket, ssl, sys, threading, time

conns = {}


def log(*a):
    print(*a, flush=True)


def hdr(msg, name):
    m = re.search(r"^%s:\s*(.*?)\r$" % name, msg, re.M | re.I)
    return m.group(1) if m else ""


def check(auth, sha):
    f = dict((k, a or b) for k, a, b in re.findall(r'(\w+)=(?:"([^"]*)"|([^,\s]+))', auth))
    h = lambda s: (hashlib.sha256 if sha else hashlib.md5)(s.encode()).hexdigest()
    ha1 = h("%s:%s:geheim" % (f["username"], f["realm"]))
    want = h(":".join([ha1, f["nonce"], f["nc"], f["cnonce"], f["qop"], h("REGISTER:" + f["uri"])]))
    return f["response"] == want and f["nonce"] == "n0n,ce"


def reply(msg, status, extra=""):
    copy = "".join("%s: %s\r\n" % (n, hdr(msg, n)) for n in ("Via", "From", "To", "Call-ID", "CSeq"))
    return ("SIP/2.0 %s\r\n%s%sContent-Length: 0\r\n\r\n" % (status, copy, extra)).encode()


def serve(s):
    buf, probed, user = b"", False, "?"
    try:
        while True:
            d = s.recv(4096)
            if not d:
                log("CLOSED", user); return
            buf += d
            while buf.startswith(b"\r\n"):
                buf = buf[2:]; log("KEEPALIVE", user)
            while b"\r\n\r\n" in buf:
                head, buf = buf.split(b"\r\n\r\n", 1)
                msg = head.decode() + "\r\n"
                if msg.startswith("SIP/2.0"):
                    log("ANSWER", user, msg.split("\r\n")[0], hdr(msg, "CSeq")); continue
                user = re.search(r"<sip:(.*?)@", hdr(msg, "From")).group(1)
                n = conns.setdefault(id(s), len([1 for u in conns.values() if u]) + 1)
                first = first_conn.setdefault(user, id(s)) == id(s)
                auth, exp = hdr(msg, "Authorization"), int(hdr(msg, "Expires"))
                log("REGISTER", user, "auth" if auth else "-", "expires", exp)
                if user == "silent" and first:
                    continue
                if user == "minexp" and 0 < exp < 900:
                    s.sendall(reply(msg, "423 Interval Too Brief", "Min-Expires: 900\r\n")); continue
                sha = user == "sha"
                if not auth or not check(auth, sha):
                    s.sendall(reply(msg, "100 Trying"))
                    s.sendall(reply(msg, "401 Unauthorized", 'WWW-Authenticate: Digest realm="sip, test", nonce="n0n,ce",\r\n  qop="auth-int,auth", algorithm=%s\r\n' % ("SHA-256" if sha else "MD5")))
                    continue
                c = hdr(msg, "Contact").split(";expires")[0]
                s.sendall(reply(msg, "200 OK", "m: <sip:other@1.2.3.4>;expires=3000, %s;expires=%d\r\n" % (c, 4 if exp else 0)))
                if not exp:
                    log("LOGOUT", user)
                if user == "drop" and first:
                    time.sleep(0.2); log("DROP", user); s.shutdown(socket.SHUT_RDWR); s.close(); return
                if user == "good" and not probed and exp:
                    probed = True
                    for meth in ("OPTIONS", "INVITE"):
                        m = ("\r\n\r\n%s sip:x@y SIP/2.0\r\nv: SIP/2.0/TLS a;branch=z9hG4bK1\r\nf: <sip:a@b>;tag=1\r\nt: <sip:x@y>\r\ni: abc\r\nCSeq: 7 %s\r\nl: 5\r\n\r\nh\r\n\r\n" % (meth, meth)).encode()
                        for i in range(0, len(m), 40):
                            s.sendall(m[i:i + 40]); time.sleep(0.005)
    except OSError as e:
        log("GONE", user, type(e).__name__)


first_conn = {}
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(sys.argv[2], sys.argv[3])
srv = socket.create_server(("127.0.0.1", int(sys.argv[1])))
log("READY")


def accept(c):
    try:
        serve(ctx.wrap_socket(c, server_side=True))
    except (ssl.SSLError, OSError) as e:
        log("TLS-REFUSED", type(e).__name__)


threading.Timer(60, lambda: __import__("os")._exit(0)).start()
while True:
    c, _ = srv.accept()
    threading.Thread(target=accept, args=(c,), daemon=True).start()
