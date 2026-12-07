#!/usr/bin/env python3
"""UP17 (docs/program-spec.md 42.8): the TUF project's conformance suite against the program's own TUF client.
The suite is tuf-conformance v2.5.0 (commit 1bc18916, MIT), downloaded with the founder's yes into its own folder and
Python environment under downloads (never committed): downloads\\tuf-conformance-v2.5.0\\src and ...\\env. Its expiry
tests call "faketime"; here that is our faketime.exe (tools\\engine\\out), which passes the time to tufclient.exe.
The expected failures are tufclient.xfails beside this file (each named with its reason), copied where the suite
looks for them (<entrypoint>.xfails).
  python tools\\engine\\test\\conformance.py [extra pytest arguments]"""
import os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(REPO, "tools", "engine", "out")
SUITE = os.path.join(REPO, "downloads", "tuf-conformance-v2.5.0")
CLIENT = os.path.join(OUT, "tufclient.exe")

if not os.path.isdir(os.path.join(SUITE, "src", "tuf_conformance")):
    print("the suite is not here (downloads\\tuf-conformance-v2.5.0): UP17 not run"); sys.exit(2)
shutil.copyfile(os.path.join(HERE, "tufclient.xfails"), CLIENT + ".xfails")
env = dict(os.environ); env["PATH"] = OUT + os.pathsep + env.get("PATH", "")
r = subprocess.run([os.path.join(SUITE, "env", "Scripts", "python.exe"), "-m", "pytest", "tuf_conformance", "--entrypoint", CLIENT,
                    "-q", "-p", "no:cacheprovider"] + sys.argv[1:], cwd=os.path.join(SUITE, "src"), env=env, capture_output=True, text=True)
tail = [ln for ln in r.stdout.splitlines() if ln.strip()][-1] if r.stdout.strip() else "(no output)"
for ln in r.stdout.splitlines():
    if ln.startswith(("FAILED", "XPASS", "ERROR")):
        print(ln)
print("UP17 %s: the TUF conformance suite v2.5.0: %s" % ("PASS" if r.returncode == 0 else "FAIL", tail))
print("== %d of 1 pass" % (1 if r.returncode == 0 else 0) + ("" if r.returncode == 0 else "; failed: UP17"))
sys.exit(0 if r.returncode == 0 else 1)
