#!/usr/bin/env python3
"""Small telephone exchange for tests: TLS registrar, calls with SDES-SRTP. The SRTP code is
independent of tsbSip (python-cryptography). usage: mock_pbx.py PORT CERT KEY
Numbers: 10000 password, early ringing, answers, echoes the sound (with loss, swapped, forged and
repeated packets), 486 busy, 555 rings for ever, 666 answers without encryption,
777 answers; after BYE the exchange calls back with a 440 Hz tone, puts on hold, hangs up;
778 calls back and gives up (CANCEL)."""
import base64, hashlib, hmac, math, os, re, socket, ssl, struct, sys, threading, time
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

NL = "\r\n"
log = lambda *a: print(*a, flush=True)


def hdrs(m, n):
    return re.findall(r"^%s:\s*(.*?)\r?$" % n, m.split("\r\n\r\n")[0], re.M | re.I)


def hdr(m, n):
    h = hdrs(m, n)
    return h[0] if h else ""


class Srtp:
    def __init__(self, ks):
        k, s = ks[:16], ks[16:]
        def d(label, n):
            x = bytearray(s); x[7] ^= label
            return self.ctr(k, bytes(x) + b"\0\0", b"\0" * n)
        self.k, self.a, self.s = d(0, 16), d(1, 20), d(2, 14)

    @staticmethod
    def ctr(k, iv, data):
        return Cipher(algorithms.AES(k), modes.CTR(iv)).encryptor().update(data)

    def crypt(self, p):  # roll-over counter stays 0 in these short calls
        seq = struct.unpack(">H", p[2:4])[0]
        x = (int.from_bytes(self.s + b"\0\0", "big") ^ (int.from_bytes(p[8:12], "big") << 64) ^ (seq << 16))
        return p[:12] + self.ctr(self.k, x.to_bytes(16, "big"), p[12:])

    def tag(self, p):
        return hmac.new(self.a, p + b"\0\0\0\0", hashlib.sha1).digest()[:10]

    def protect(self, p):
        c = self.crypt(p)
        return c + self.tag(c)

    def unprotect(self, p):
        return self.crypt(p[:-10]) if self.tag(p[:-10]) == p[-10:] else None


class Media:
    """One RTP leg. echo: sends back what comes; otherwise sends a 440 Hz tone (A-law)."""
    def __init__(self, echo):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.key = os.urandom(30); self.tx = Srtp(self.key); self.echo, self.run = echo, True
        self.seq, self.ts, self.count, self.bad, self.held, self.tones = 100, 0, 0, 0, None, []

    def sdp(self, enc=True, direction="sendrecv"):
        l = ["v=0", "o=x 1 1 IN IP4 127.0.0.1", "s=x", "c=IN IP4 127.0.0.1", "t=0 0",
             "m=audio %d %s 8 96" % (self.port, "RTP/SAVP" if enc else "RTP/AVP"), "a=rtpmap:8 PCMA/8000",
             "a=rtpmap:96 telephone-event/8000", "a=" + direction]
        if enc:
            l.append("a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:" + base64.b64encode(self.key).decode())
        return NL.join(l) + NL

    def start(self, sdp):
        m = re.search(r"m=audio (\d+) RTP/SAVP", sdp); k = re.search(r"a=crypto:\d+ AES_CM_128_HMAC_SHA1_80 inline:(\S+)", sdp)
        if not m or not k:
            log("BAD-SDP"); return
        self.peer = ("127.0.0.1", int(m.group(1))); self.rx = Srtp(base64.b64decode(k.group(1)))
        threading.Thread(target=self.loop, daemon=True).start()
        if not self.echo:
            threading.Thread(target=self.tone, daemon=True).start()

    def packet(self, payload, pt=8):
        p = struct.pack(">BBHII", 0x80, pt, self.seq, self.ts, 0xCAFE) + payload
        self.seq += 1; self.ts += 160
        return self.tx.protect(p)

    def tone(self):
        tab = [alaw(int(12000 * math.sin(2 * math.pi * 440 * i / 8000))) for i in range(800)]
        n, t0 = 0, time.time()
        while self.run:
            self.sock.sendto(self.packet(bytes(tab[(n * 160 + i) % 800] for i in range(160))), self.peer)
            n += 1; time.sleep(max(0, t0 + n * 0.02 - time.time()))

    def loop(self):
        last = None
        self.sock.settimeout(0.3)
        while self.run:
            try:
                d, a = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                return
            p = self.rx.unprotect(d)
            if p is None:
                self.bad += 1; continue
            if p[1] & 127 == 96:
                ev = (p[12], p[4:8])
                if p[13] & 128 and ev != last:
                    last = ev; self.tones.append("0123456789*#ABCD"[p[12]])
                continue
            self.count += 1
            if not self.echo:
                continue
            out = self.packet(p[12:])
            if self.count == 20:
                continue                                           # lost
            if self.count == 10:
                self.held = out; continue                          # swapped with the next one
            self.sock.sendto(out, self.peer)
            if self.held:
                self.sock.sendto(self.held, self.peer); self.held = None
            if self.count == 30:
                self.sock.sendto(out, self.peer)                   # repeated
                self.sock.sendto(out[:20] + b"x" + out[21:], self.peer)  # forged

    def stop(self):
        self.run = False
        log("MEDIA packets", self.count, "bad", self.bad, "tones", "".join(self.tones))


def alaw(v):
    s = 0x80
    if v < 0:
        s, v = 0, -v - 1
    v >>= 4
    if v < 32:
        c = v
    else:
        e = 1
        while v > 31:
            v >>= 1; e += 1
        c = e * 16 + v % 16
    return (c | s) ^ 0x55


def digest_ok(m, name):
    a = hdr(m, name)
    if not a:
        return False
    f = dict((k, x or y) for k, x, y in re.findall(r'(\w+)=(?:"([^"]*)"|([^,\s]+))', a))
    h = lambda s: hashlib.md5(s.encode()).hexdigest()
    method, uri = m.split(" ")[:2]
    return f["uri"] == uri and f["response"] == h(":".join([h(f["username"] + ":pbx:geheim"), f["nonce"], f["nc"], f["cnonce"], "auth", h(method + ":" + uri)]))


class Client:
    def __init__(self, s):
        self.s, self.calls, self.n = s, {}, 0

    def send(self, t):
        self.s.sendall(t.encode())

    def reply(self, m, status, extra="", body="", tag="srv"):
        to = hdr(m, "To")
        if "tag=" not in to and not status.startswith("100"):
            to += ";tag=" + tag
        vias = "".join("Via: %s\r\n" % v for v in hdrs(m, "Via"))
        if body:
            extra += "Content-Type: application/sdp\r\n"
        self.send("SIP/2.0 %s\r\n%sFrom: %s\r\nTo: %s\r\nCall-ID: %s\r\nCSeq: %s\r\n%sContent-Length: %d\r\n\r\n%s" % (
            status, vias, hdr(m, "From"), to, hdr(m, "Call-ID"), hdr(m, "CSeq"), extra, len(body), body))

    def request(self, method, c, body="", seq=None, branch=None):
        if seq is None:
            c["seq"] += 1; seq = c["seq"]
        self.send("%s %s SIP/2.0\r\nVia: SIP/2.0/TLS pbx;branch=%s\r\nMax-Forwards: 70\r\nFrom: \"Anna B.\" <sip:%s@sipgate.de>;tag=pbx\r\nTo: %s\r\nCall-ID: %s\r\nCSeq: %d %s\r\nContact: <sip:pbx@127.0.0.1>\r\n%sContent-Length: %d\r\n\r\n%s" % (
            method, c["target"], branch or "z9hG4bK%d" % time.time_ns(), c["from"], c["to"], c["id"], seq, method,
            "Content-Type: application/sdp\r\n" if body else "", len(body), body))

    def call_back(self, cancel):
        self.n += 1
        c = {"id": "back%d" % self.n, "seq": 1, "target": self.contact, "to": "<sip:line@sipgate.de>", "from": "491701234567", "media": Media(False), "cancel": cancel}
        self.calls[c["id"]] = c
        self.request("INVITE", c, c["media"].sdp(), 1, "z9hG4bKinv")

    def handle(self, m):
        line = m.split(NL)[0]; cid = hdr(m, "Call-ID"); c = self.calls.get(cid)
        if line.startswith("SIP/2.0"):
            st = line.split(" ")[1]; log("GOT", st, hdr(m, "CSeq"))
            if not c or "INVITE" not in hdr(m, "CSeq"):
                return
            if st == "180" and c["cancel"]:
                self.request("CANCEL", c, "", 1, "z9hG4bKinv")
            elif st == "200":
                c["to"] = hdr(m, "To")
                self.request("ACK", c, "", c["seq"])
                if c["seq"] == 1:
                    c["media"].start(m.split("\r\n\r\n", 1)[1])
                    threading.Timer(0.6, lambda: self.request("INVITE", c, c["media"].sdp(direction="sendonly"))).start()
                    def end():
                        c["media"].stop(); self.request("BYE", c)
                    threading.Timer(1.0, end).start()
                else:
                    log("HOLD-ANSWER", re.search(r"a=(sendrecv|recvonly|sendonly|inactive)", m).group(1))
            elif int(st) >= 300:
                self.request("ACK", c, "", 1, "z9hG4bKinv")
            return
        method = line.split(" ")[0]
        if method == "REGISTER":
            if not digest_ok(m, "Authorization"):
                return self.reply(m, "401 Unauthorized", 'WWW-Authenticate: Digest realm="pbx", nonce="a1", qop="auth"\r\n')
            self.contact = re.search(r"<(.*?)>", hdr(m, "Contact")).group(1)
            return self.reply(m, "200 OK", "Contact: %s\r\n" % hdr(m, "Contact"))
        num = re.search(r"sip:([^@>]*)", line).group(1); log(method, num)
        rr = "Record-Route: <sip:p1;lr>\r\nRecord-Route: <sip:p2;lr>\r\n"
        if method == "INVITE":
            if not digest_ok(m, "Proxy-Authorization"):
                return self.reply(m, "407 Proxy Authentication Required", 'Proxy-Authenticate: Digest realm="pbx", nonce="b2", qop="auth"\r\n')
            self.reply(m, "100 Trying")
            body = m.split("\r\n\r\n", 1)[1]
            if num == "486":
                return self.reply(m, "486 Busy Here")
            c = self.calls[cid] = {"id": cid, "inv": m, "num": num, "media": Media(num == "10000")}
            self.reply(m, "180 Ringing")
            if num != "555":
                time.sleep(0.1)
                if num != "666":
                    c["media"].start(body)
                self.reply(m, "200 OK", rr + "Contact: <sip:gw@127.0.0.1>\r\n", c["media"].sdp(num != "666"))
        elif method == "ACK" and c:
            log("ACK-ROUTE", ",".join(hdrs(m, "Route")))
        elif method == "CANCEL":
            self.reply(m, "200 OK")
            if c:
                self.reply(c["inv"], "487 Request Terminated")
        elif method == "BYE":
            self.reply(m, "200 OK")
            if c:
                c["media"].stop()
                if c["num"] in ("777", "778"):
                    threading.Timer(0.2, self.call_back, (c["num"] == "778",)).start()

    def serve(self):
        buf = b""
        while True:
            d = self.s.recv(8192)
            if not d:
                return
            buf += d
            while True:
                buf = buf.lstrip(b"\r\n")
                if b"\r\n\r\n" not in buf:
                    break
                h, rest = buf.split(b"\r\n\r\n", 1)
                n = int(hdr(h.decode() + NL, "Content-Length") or 0)
                if len(rest) < n:
                    break
                buf = rest[n:]
                self.handle((h + b"\r\n\r\n" + rest[:n]).decode())


ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(sys.argv[2], sys.argv[3])
srv = socket.create_server(("127.0.0.1", int(sys.argv[1])))
threading.Timer(60, lambda: os._exit(0)).start()
log("READY")
while True:
    c, _ = srv.accept()
    threading.Thread(target=lambda: Client(ctx.wrap_socket(c, server_side=True)).serve(), daemon=True).start()
