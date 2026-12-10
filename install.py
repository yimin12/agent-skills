#!/usr/bin/env python3
"""Link this repo's skills and scripts into every agent on this machine (README.md).

  python3 install.py           link (after editing skills on this machine)
  python3 install.py --pull    fast-forward from origin, then link (what the timer runs)
  python3 install.py --timer   install the 15-minute --pull timer (systemd user unit / launchd)
  python3 install.py --status  list each agent's skill dir and who manages every entry

skills.json is the manifest. Own skills are the folders in skills/. Vendor skills are fetched from
GitHub at a pinned commit and must match their git tree hash. "off" names are archived wherever they
appear. Anything in the way of a managed name moves to ~/.agent-skills-archive/<date>/; nothing is
deleted. Names the manifest does not list (Orca's own skills, the Claude app's synced/) stay as they
are. Python 3.9+, stdlib only; macOS and Linux.
"""
import datetime as dt
import fcntl
import hashlib
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

REPO = os.path.dirname(os.path.realpath(__file__))
HOME = os.path.expanduser("~")
CACHE = os.path.join(HOME, ".cache", "agent-skills")
VENDOR = os.path.join(CACHE, "vendor")
ARCHIVE = os.path.join(HOME, ".agent-skills-archive", dt.date.today().isoformat())
BIN = os.path.join(HOME, ".local", "bin")
LABEL = "org.example.agent-skills"
QUIET = "--quiet" in sys.argv
errors = []


def say(msg, change=True):
    if change or not QUIET:
        print(msg, flush=True)


def fail(msg):
    errors.append(msg)
    print("ERROR " + msg, file=sys.stderr, flush=True)


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True)


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tree_hash(d):
    """Git tree id of folder d, as `git write-tree` would compute it (empty folders skipped)."""
    entries = []
    for name in os.listdir(d):
        p = os.path.join(d, name)
        if name == ".git":
            continue
        if os.path.islink(p):
            entries.append((name, "120000", blob(os.readlink(p).encode())))
        elif os.path.isdir(p):
            sub = tree_hash(p)
            if sub:
                entries.append((name + "/", "40000", sub))
        else:
            with open(p, "rb") as f:
                mode = "100755" if os.stat(p).st_mode & 0o100 else "100644"
                entries.append((name, mode, blob(f.read())))
    if not entries:
        return None
    entries.sort(key=lambda e: e[0].encode())
    body = b"".join(m.encode() + b" " + n.rstrip("/").encode() + b"\0" + bytes.fromhex(h)
                    for n, m, h in entries)
    return hashlib.sha1(b"tree %d\0" % len(body) + body).hexdigest()


def archive(path, label):
    dest = base = os.path.join(ARCHIVE, label, os.path.basename(path))
    n = 1
    while os.path.lexists(dest):
        n += 1
        dest = f"{base}.{n}"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.move(path, dest)
    say(f"archived {path} -> {dest}")


def vendor_dir(name, v):
    """The pinned copy of vendor skill name, fetched once and checked against its tree hash."""
    d = os.path.join(VENDOR, f"{name}@{v['tree'][:12]}")
    if os.path.isdir(d) and tree_hash(d) == v["tree"]:
        return d
    os.makedirs(VENDOR, exist_ok=True)
    url = f"https://codeload.github.com/{v['repo']}/tar.gz/{v['commit']}"
    with urllib.request.urlopen(url, timeout=60) as r:
        raw = r.read()
    prefix = v["path"].strip("/") + "/"
    tmp = tempfile.mkdtemp(dir=VENDOR, prefix=".tmp-")
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tf:
            for m in tf.getmembers():
                rel = m.name.split("/", 1)[1] if "/" in m.name else ""
                if not rel.startswith(prefix) or m.isdir():
                    continue
                sub = rel[len(prefix):]
                parts = sub.split("/")
                if not sub or sub.startswith("/") or ".." in parts or not m.isfile():
                    raise ValueError(f"unexpected entry {m.name}")
                dest = os.path.join(tmp, *parts)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "wb") as f:
                    f.write(tf.extractfile(m).read())
                os.chmod(dest, 0o755 if m.mode & 0o100 else 0o644)
        got = tree_hash(tmp)
        if got != v["tree"]:
            raise ValueError(f"tree {got} does not match the pinned {v['tree']}")
        if os.path.lexists(d):
            archive(d, "vendor-cache")
        os.rename(tmp, d)
        say(f"fetched {name} {v['repo']}@{v['commit'][:12]}")
    finally:
        if os.path.isdir(tmp):
            shutil.rmtree(tmp)
    return d


def ours(path):
    """A link this script made: it points into the repo or the vendor cache."""
    if not os.path.islink(path):
        return False
    t = os.path.realpath(path)
    return any(t == root or t.startswith(root + os.sep) for root in (REPO, os.path.realpath(VENDOR)))


def place(link, src, label):
    if os.path.islink(link) and os.readlink(link) == src:
        return
    if os.path.lexists(link):
        if ours(link):
            os.unlink(link)
        else:
            archive(link, label)
    os.symlink(src, link)
    say(f"linked {link} -> {src}")


def targets(cfg):
    """Skill dir of every agent installed here (its home folder exists)."""
    out = {}
    for agent, t in cfg["targets"].items():
        if os.path.isdir(os.path.expanduser(t["home"])):
            out[agent] = os.path.expanduser(t["dir"])
    return out


def wanted(cfg):
    """name -> (source folder, agents) for every skill this machine should have."""
    agents = list(cfg["targets"])
    want = {}
    for name in sorted(os.listdir(os.path.join(REPO, "skills"))):
        src = os.path.join(REPO, "skills", name)
        if os.path.isfile(os.path.join(src, "SKILL.md")):
            want[name] = (src, cfg["only"].get(name, agents))
    for name, v in cfg["vendor"].items():
        try:
            want[name] = (vendor_dir(name, v), cfg["only"].get(name, agents))
        except Exception as e:  # keep whatever is linked now; the next run retries
            fail(f"vendor {name}: {e}")
            want[name] = None
    return want


def link(cfg):
    want = wanted(cfg)
    for agent, d in targets(cfg).items():
        os.makedirs(d, exist_ok=True)
        for name in sorted(os.listdir(d)):
            p = os.path.join(d, name)
            if name in cfg["off"]:
                archive(p, agent)
            elif ours(p) and name not in want:
                os.unlink(p)
                say(f"unlinked {p} (no longer in the manifest)")
            elif ours(p) and want.get(name) and agent not in want[name][1]:
                os.unlink(p)
                say(f"unlinked {p} (not for {agent})")
        for name, w in want.items():
            if w and agent in w[1]:
                place(os.path.join(d, name), w[0], agent)
    os.makedirs(BIN, exist_ok=True)
    for name in cfg["bin"]:
        place(os.path.join(BIN, name), os.path.join(REPO, "bin", name), "bin")


def pull():
    if git("fetch", "--quiet", "origin").returncode:
        return fail("git fetch failed: " + git("fetch", "origin").stderr.strip()[:200])
    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        if git("config", "--get", "agent-skills.mirror").stdout.strip() != "true":
            return say("local edits present: pull skipped (push them from this machine instead)")
        os.makedirs(CACHE, exist_ok=True)
        patch = os.path.join(CACHE, f"local-edits-{dt.datetime.now():%Y%m%d-%H%M%S}.patch")
        with open(patch, "w") as f:
            f.write(git("diff").stdout)
        git("checkout", "--", ".")
        say(f"edits made on this mirror saved to {patch}, checkout reset to the repo")
    before = git("rev-parse", "HEAD").stdout.strip()
    r = git("merge", "--ff-only", "--quiet", "@{u}")
    if r.returncode:
        return fail("fast-forward failed: " + r.stderr.strip()[:200])
    after = git("rev-parse", "HEAD").stdout.strip()
    if after != before:
        say(f"pulled {before[:8]}..{after[:8]}")


def timer():
    py, script = sys.executable, os.path.join(REPO, "install.py")
    if sys.platform == "darwin":
        plist = os.path.join(HOME, "Library", "LaunchAgents", LABEL + ".plist")
        os.makedirs(os.path.dirname(plist), exist_ok=True)
        with open(plist, "wb") as f:
            plistlib.dump({"Label": LABEL, "ProgramArguments": [py, script, "--pull", "--quiet"],
                           "StartInterval": 900, "RunAtLoad": True,
                           "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
                           "StandardOutPath": os.path.join(HOME, "Library", "Logs", "agent-skills.log"),
                           "StandardErrorPath": os.path.join(HOME, "Library", "Logs", "agent-skills.log")}, f)
        domain = f"gui/{os.getuid()}"
        subprocess.run(["launchctl", "bootout", domain, plist], capture_output=True)
        r = subprocess.run(["launchctl", "bootstrap", domain, plist], capture_output=True, text=True)
        if r.returncode:
            domain = f"user/{os.getuid()}"
            r = subprocess.run(["launchctl", "bootstrap", domain, plist], capture_output=True, text=True)
        return fail("launchctl: " + r.stderr.strip()) if r.returncode else say(f"launchd {LABEL} loaded in {domain}")
    unit = os.path.join(HOME, ".config", "systemd", "user")
    os.makedirs(unit, exist_ok=True)
    with open(os.path.join(unit, "agent-skills.service"), "w") as f:
        f.write("[Unit]\nDescription=Pull agent skills and link them (agent-skills install.py)\n\n"
                f"[Service]\nType=oneshot\nExecStart={py} {script} --pull --quiet\n")
    with open(os.path.join(unit, "agent-skills.timer"), "w") as f:
        f.write("[Unit]\nDescription=Pull agent skills every 15 minutes\n\n"
                "[Timer]\nOnBootSec=2min\nOnUnitActiveSec=15min\nRandomizedDelaySec=1min\n\n"
                "[Install]\nWantedBy=timers.target\n")
    for cmd in (["daemon-reload"], ["enable", "--now", "agent-skills.timer"]):
        r = subprocess.run(["systemctl", "--user", *cmd], capture_output=True, text=True)
        if r.returncode:
            return fail("systemctl: " + r.stderr.strip())
    say("systemd user timer agent-skills.timer enabled")


def status(cfg):
    print(f"repo {REPO} @ {git('rev-parse', '--short', 'HEAD').stdout.strip()}")
    for agent, d in targets(cfg).items():
        print(f"{agent}: {d}")
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            p = os.path.join(d, name)
            kind = ("off" if name in cfg["off"] else "vendor" if name in cfg["vendor"] and ours(p)
                    else "own" if ours(p) else "unmanaged")
            print(f"  {name:32} {kind}")


def main():
    with open(os.path.join(REPO, "skills.json")) as f:
        cfg = json.load(f)
    if "--status" in sys.argv:
        return status(cfg)
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(CACHE, "lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if "--timer" in sys.argv:
            timer()
        else:
            if "--pull" in sys.argv:
                pull()
            link(cfg)
    say("done" + (f" with {len(errors)} error(s)" if errors else ""), change=bool(errors))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
