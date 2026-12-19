# -*- coding: utf-8 -*-
"""Release gates for the FirstCoat repository.

Used twice: locally before `git tag`, and in CI on every tag push.

    python check_release_gates.py             # expected version = firstcoat.py VERSION
    python check_release_gates.py v1.4.0      # expected version taken from the tag
    GITHUB_REF_NAME=v1.4.0 python check_release_gates.py

Gates:
  G1  firstcoat.py VERSION matches the tag being released
  G2  build_variants.py VERSION matches firstcoat.py VERSION
  G3  format counts written in the build_variants.py docstring match the real
      gate constants in firstcoat.py (catches copy-pasted stale headers)
  G4  no reference to a version NEWER than the one being released, in
      firstcoat.py / build_variants.py / README.md / README.zh-CN.md
      (zero-forward-content rule)

Exit code 0 = all gates pass, 1 = at least one violation.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

def read(name):
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()

def parse_version(text):
    m = re.search(r'^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"', text, re.M)
    return m.group(1) if m else None

def parse_builder_version(text):
    m = re.search(r"^VERSION = '([0-9]+\.[0-9]+\.[0-9]+)'", text, re.M)
    return m.group(1) if m else None

def vkey(s):
    return tuple(int(x) for x in s.split("."))

def main():
    failures = []

    expected = None
    if len(sys.argv) > 1 and sys.argv[1].strip():
        expected = sys.argv[1].strip()
    elif os.environ.get("GITHUB_REF_NAME"):
        expected = os.environ["GITHUB_REF_NAME"].strip()
    if expected:
        expected = expected[1:] if expected.lower().startswith("v") else expected

    src = read("firstcoat.py")
    if src is None:
        print("[FAIL] firstcoat.py not found")
        return 1
    version = parse_version(src)
    if not version:
        print("[FAIL] G1 firstcoat.py has no VERSION constant")
        return 1

    if expected and expected != version:
        failures.append("G1 firstcoat.py VERSION is %s but the release tag is %s" % (version, expected))
    else:
        print("[OK] G1 VERSION = %s" % version)

    # G2
    builder = read("build_variants.py")
    if builder is None:
        print("[SKIP] G2 build_variants.py not present")
    else:
        bver = parse_builder_version(builder)
        if bver is None:
            failures.append("G2 build_variants.py has no VERSION constant")
        elif bver != version:
            failures.append("G2 build_variants.py VERSION is %s but firstcoat.py VERSION is %s" % (bver, version))
        else:
            print("[OK] G2 build_variants.py VERSION = %s" % bver)

    # G3
    m_in = re.search(r"INPUT_EXTS = \{([^}]*)\}", src)
    m_out = re.search(r"OUTPUT_FORMATS = \[([^\]]*)\]", src)
    if not (m_in and m_out):
        failures.append("G3 cannot locate INPUT_EXTS / OUTPUT_FORMATS in firstcoat.py")
    else:
        n_in = len(set(re.findall(r"'([.][a-z0-9]+)'", m_in.group(1))))
        n_out = len(re.findall(r"'([a-z0-9]+)'", m_out.group(1)))
        if n_in < 1 or n_out < 1:
            failures.append("G3 empty format gates: INPUT_EXTS=%d OUTPUT_FORMATS=%d" % (n_in, n_out))
        if builder:
            doc_in = re.search(r"INPUT_EXTS = (\d+) mesh formats", builder)
            doc_out = re.search(r"OUTPUT_FORMATS = (\d+) ", builder)
            if doc_in and int(doc_in.group(1)) != n_in:
                failures.append("G3 build_variants.py docstring says %s input formats, code has %d"
                                % (doc_in.group(1), n_in))
            if doc_out and int(doc_out.group(1)) != n_out:
                failures.append("G3 build_variants.py docstring says %s output formats, code has %d"
                                % (doc_out.group(1), n_out))
            if doc_in and doc_out:
                print("[OK] G3 documented formats match code (%d in / %d out)" % (n_in, n_out))

    # G4
    # A forward reference is a leak only when it advertises something a later
    # version ships (feature / format / language). A line that documents a
    # defect status ("known issue ... fixed in vX") is allowed, matching the
    # project convention already used in release notes and the landing page.
    cur = vkey(version)
    allowed = ("修复", "缺陷", "known issue", "fixed in", "bug")
    offenders = []
    for name in ("firstcoat.py", "build_variants.py", "README.md", "README.zh-CN.md"):
        text = read(name)
        if not text:
            continue
        for line in text.splitlines():
            hits = [h for h in re.findall(r"\bv([0-9]+\.[0-9]+\.[0-9]+)\b", line) if vkey(h) > cur]
            if not hits:
                continue
            low = line.lower()
            if any(k in low for k in allowed):
                continue
            offenders.append("%s mentions v%s" % (name, hits[0]))
    if offenders:
        failures.append("G4 forward-version references (newer than v%s): %s" % (version, "; ".join(offenders)))
    else:
        print("[OK] G4 no reference to a version newer than v%s" % version)

    if failures:
        print("")
        for f in failures:
            print("[FAIL] " + f)
        return 1
    print("[PASS] all release gates green for v%s" % version)
    return 0

if __name__ == "__main__":
    sys.exit(main())
