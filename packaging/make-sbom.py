#!/usr/bin/env python3
"""Builds the release SBOM of tsbPhone as CycloneDX 1.6 JSON (format accepted for the EU Cyber
Resilience Act, fields after BSI TR-03183-2).

Input: the SBOM the tsbNeoBasic compiler writes next to the program (CycloneDX 1.5, the linked
runtime and its Rust crates). Added here: serial number, timestamp, creator and supplier, the
application's version, licence and SHA-512, the three tsbNeoBasic source libraries of this
repository, SHA-512 of every crate (from the local cargo cache), crate authors and
repository, and the system libraries and services the program loads or calls at run time.

Usage: make-sbom.py <compiler.cdx.json> <executable> <version> <output.cdx.json>
"""
import datetime, glob, hashlib, json, os, re, subprocess, sys, tarfile, uuid

src, exe, version, out = sys.argv[1:5]
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
base = json.load(open(src))
REPO = "https://github.com/thorstenstueker/tsbAndroidPhone"
ME = {"name": "thorstenstueker", "url": [REPO.rsplit("/", 1)[0]]}

def sha512_file(p):
    h = hashlib.sha512()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

def sha512_tree(d):
    # deterministic: relative path, NUL, content, for every file sorted by path
    h = hashlib.sha512()
    for p in sorted(glob.glob(os.path.join(d, "**", "*"), recursive=True)):
        if os.path.isfile(p):
            h.update(os.path.relpath(p, d).encode() + b"\0")
            h.update(open(p, "rb").read())
    return h.hexdigest()

def crate_info(name, ver):
    hits = glob.glob(os.path.expanduser(f"~/.cargo/registry/cache/*/{name}-{ver}.crate"))
    if not hits:
        return None, None, None
    digest = sha512_file(hits[0])
    authors, repo = None, None
    try:
        with tarfile.open(hits[0]) as t:
            m = t.extractfile(f"{name}-{ver}/Cargo.toml").read().decode("utf-8", "replace")
        a = re.search(r'^authors\s*=\s*\[(.*?)\]', m, re.S | re.M)
        if a:
            authors = [x.strip().strip('"') for x in a.group(1).split('",') if x.strip()]
            authors = [x.strip('"') for x in authors]
        r = re.search(r'^repository\s*=\s*"([^"]+)"', m, re.M)
        if r:
            repo = r.group(1)
    except Exception:
        pass
    return digest, authors, repo

def rpm_version(pkg):
    try:
        return subprocess.run(["rpm", "-q", "--qf", "%{VERSION}", pkg], capture_output=True, text=True).stdout.strip() or None
    except FileNotFoundError:
        return None

app_ref = f"pkg:github/thorstenstueker/tsbAndroidPhone@{version}"
components, deps = [], []

# the tsbNeoBasic source libraries compiled into the program
own_refs = []
for lib, desc in [("tsbMultimedia", "audio output/input, devices, tones, WAV files, echo cancellation (libpulse)"),
                  ("tsbDBus", "D-Bus client and desktop notifications (libdbus-1)"),
                  ("tsbSip", "internet telephony: SIP over TLS, RTP/SRTP, G.711, own AES-128"),
                  ("tsbTelephony", "phone calls through PipeWire's org.pipewire.Telephony, BlueZ phones, call audio")]:
    ref = f"{app_ref}#lib/{lib}"
    own_refs.append(ref)
    components.append({
        "type": "library", "bom-ref": ref, "name": lib, "version": version,
        "description": desc + "; tsbNeoBasic source, compiled into the program",
        "supplier": ME, "authors": [{"name": "thorstenstueker"}],
        "licenses": [{"license": {"id": "MIT"}}],
        "hashes": [{"alg": "SHA-512", "content": sha512_tree(os.path.join(root, "lib", lib))}],
        "properties": [{"name": "tsbphone:hash-method", "value": "SHA-512 over (relative path, NUL, content) of every file in lib/" + lib + ", sorted by path"}],
        "externalReferences": [{"type": "vcs", "url": REPO}],
    })

# runtime and crates from the compiler's SBOM
runtime_ref = None
for c in base.get("components", []):
    c = dict(c)
    if c.get("bom-ref") == "tsbneobasic-runtime":
        runtime_ref = c["bom-ref"]
        c["supplier"] = ME
        c["authors"] = [{"name": "thorstenstueker"}]
        c.setdefault("licenses", [{"license": {"name": "tsbNeoBasic runtime licence (same author as tsbPhone)"}}])
        c["hashes"] = [{"alg": "SHA-512", "content": sha512_file(exe)}]
        c.setdefault("properties", []).append({"name": "tsbphone:hash-method",
            "value": "statically linked: the hash is that of the executable that contains it"})
    elif c.get("name", "").startswith("tsbnb_") or c.get("name") == "docx-rs":
        # parts of the tsbNeoBasic runtime (tsbnb_*) and a patched copy kept in its repository
        own = c["name"].startswith("tsbnb_")
        c["supplier"] = ME
        if own:
            c["authors"] = [{"name": "thorstenstueker"}]
            c.setdefault("licenses", [{"license": {"name": "tsbNeoBasic runtime licence (same author as tsbPhone)"}}])
        else:
            c["pedigree"] = {"ancestors": [{"type": "library", "name": "docx-rs", "version": c["version"],
                              "purl": c["purl"], "licenses": c.get("licenses", [])}],
                             "notes": "copy in the tsbNeoBasic repository (third_party/docx-rs) that uses zip 9 instead of zip 8 (advisories)"}
            c["purl"] = c["purl"] + "?repository_url=local"
        c["hashes"] = [{"alg": "SHA-512", "content": sha512_file(exe)}]
        c.setdefault("properties", []).append({"name": "tsbphone:hash-method",
            "value": "statically linked, not from crates.io: the hash is that of the executable that contains it"})
    elif c.get("purl", "").startswith("pkg:cargo/"):
        digest, authors, repo = crate_info(c["name"], c["version"])
        if digest:
            c["hashes"] = [{"alg": "SHA-512", "content": digest}] + c.get("hashes", [])
            c.setdefault("properties", []).append({"name": "tsbphone:hash-method", "value": "SHA-512 of the .crate archive from crates.io"})
        if authors:
            c["authors"] = [{"name": a} for a in authors]
        c["supplier"] = {"name": "crates.io", "url": ["https://crates.io"]}
        ext = [{"type": "distribution", "url": f"https://crates.io/crates/{c['name']}/{c['version']}"}]
        if repo:
            ext.append({"type": "vcs", "url": repo})
        c["externalReferences"] = ext
    components.append(c)
for d in base.get("dependencies", []):
    if d["ref"] != "program":
        deps.append(d)

# system libraries loaded with dlopen at run time, and services the program talks to
system = [
    ("glibc", "glibc", "libc6", "C library (libc, libm, libpthread, libdl)", "LGPL-2.1-or-later", None),
    ("gtk3", "gtk3", "libgtk-3-0t64", "GTK 3 user interface (libgtk-3, libgdk-3, glib, cairo)", "LGPL-2.1-or-later", None),
    ("libpulse", "pulseaudio-libs", "libpulse0", "PulseAudio client library, served by pipewire-pulse", "LGPL-2.1-or-later", None),
    ("libdbus-1", "dbus-libs", "libdbus-1-3", "D-Bus client library", "AFL-2.1 OR GPL-2.0-or-later", None),
    ("pipewire", "pipewire", "pipewire", "audio server with the telephony service org.pipewire.Telephony (Bluetooth HFP)", "MIT", ">= 1.4"),
    ("pipewire-pulse", "pipewire-pulseaudio", "pipewire-pulse", "PulseAudio protocol for PipeWire", "MIT", None),
    ("wireplumber", "wireplumber", "wireplumber", "PipeWire session manager", "MIT", None),
    ("bluez", "bluez", "bluez", "Bluetooth stack (org.bluez over D-Bus)", "GPL-2.0-or-later", None),
    ("obexd", "bluez-obexd", "bluez-obexd", "OBEX service org.bluez.obex: reads the phone's contacts (PBAP)", "GPL-2.0-or-later", None),
    ("libsecret", "libsecret", "libsecret-1-0", "password store of the desktop (Secret Service)", "LGPL-2.1-or-later", None),
    ("pactl", "pulseaudio-utils", "pulseaudio-utils", "pactl: device list and echo-cancel module", "LGPL-2.1-or-later", None),
]
sys_refs = []
for name, rpm, deb, desc, lic, constraint in system:
    ref = f"system:{name}"
    sys_refs.append(ref)
    v = rpm_version(rpm)
    comp = {"type": "library" if name.startswith(("lib", "glibc", "gtk")) else "application",
            "bom-ref": ref, "name": name, "description": desc + "; not shipped, provided by the operating system",
            "scope": "required", "licenses": [{"expression": lic}],
            "properties": [{"name": "tsbphone:provided-by", "value": "operating system package"},
                           {"name": "tsbphone:package:rpm", "value": rpm},
                           {"name": "tsbphone:package:deb", "value": deb}]}
    if v:
        comp["version"] = v
        comp["properties"].append({"name": "tsbphone:version-note", "value": "version on the build and test system (Fedora 44)"})
    if constraint:
        comp["properties"].append({"name": "tsbphone:version-constraint", "value": constraint})
    components.append(comp)

deps.insert(0, {"ref": app_ref, "dependsOn": own_refs + ([runtime_ref] if runtime_ref else []) + sys_refs})
for r in own_refs:
    deps.append({"ref": r, "dependsOn": []})
for r in sys_refs:
    deps.append({"ref": r, "dependsOn": []})

tools = [{"type": "application", "name": t.get("name"), "version": t.get("version")} for t in base.get("metadata", {}).get("tools", [])]
tools.append({"type": "application", "name": "make-sbom.py", "version": version,
              "externalReferences": [{"type": "vcs", "url": REPO}]})
bom = {
    "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
    "bomFormat": "CycloneDX", "specVersion": "1.6",
    "serialNumber": f"urn:uuid:{uuid.uuid4()}", "version": 1,
    "metadata": {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "lifecycles": [{"phase": "build"}],
        "tools": {"components": tools},
        "authors": [{"name": "thorstenstueker"}],
        "manufacturer": ME, "supplier": ME,
        "component": {
            "type": "application", "bom-ref": app_ref, "name": "tsbPhone", "version": version,
            "description": "Android phone calls on the Linux desktop (Bluetooth hands-free via PipeWire)",
            "supplier": ME, "authors": [{"name": "thorstenstueker"}], "purl": app_ref,
            "licenses": [{"license": {"id": "MIT"}}],
            "hashes": [{"alg": "SHA-512", "content": sha512_file(exe)}],
            "externalReferences": [{"type": "vcs", "url": REPO},
                                   {"type": "issue-tracker", "url": REPO + "/issues"}],
            "properties": [{"name": "tsbphone:target", "value": "linux-x86_64"},
                           {"name": "tsbphone:file", "value": "/usr/bin/tsbPhone"}],
        },
        "properties": [{"name": "tsbphone:sbom-type", "value": "build SBOM; crate list from the symbols of the linked program"}],
    },
    "components": components,
    "dependencies": deps,
}
json.dump(bom, open(out, "w"), indent=2, ensure_ascii=False)
print(f"{out}: {len(components)} components")
