#!/usr/bin/env python3
"""CLI behind /convert-vedio.  Every subcommand prints JSON and is safe to re-run.

  status  <path>            where each video under <path> is in the pipeline + next_action
  prepare <path> [--limit]  contact sheets + one prompt file per video that needs a note
  load    <id> [<id> ...]   validate each written note.md, copy its screenshots, store it
  services                  start whatever of postgres / redis / api / workers / web is down
  youtube <url>             queue a YouTube video/playlist; prints the input folder to use with `status`

`status` needs only the system python; `prepare` and `load` use the project's venv
(they import vconvert), so run them with <project>/.venv/bin/python.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import core  # noqa: E402

HOME = Path(os.environ.get("VCONVERT_HOME", "/Users/user/project/vedio-converter"))
API = os.environ.get("VCONVERT_API", "http://localhost:8000/api")
GUIDE = Path(__file__).resolve().parent.parent / "NOTE_GUIDE.md"


def api(path: str):
    try:
        with urllib.request.urlopen(f"{API}{path}", timeout=5) as r:
            return json.load(r)
    except Exception:
        return None


def load_env() -> None:
    """Read `export K=V` lines from <project>/.local/env.sh into os.environ."""
    env = HOME / ".local" / "env.sh"
    for line in env.read_text().splitlines():
        m = re.match(r"export (\w+)=(.*)", line.strip())
        if m:
            os.environ.setdefault(m.group(1), m.group(2).strip().strip('"'))


# --------------------------------------------------------------------------- status
def cmd_status(path: str) -> int:
    videos = [str(p) for p in core.collect_videos(path)]
    records = api("/videos")
    if not videos:
        # a YouTube import whose files have not landed yet: report it as running
        prefix = str(Path(path).expanduser().resolve()) + "/"
        pending = [r["id"] for r in (records or [])
                   if r["source"].startswith(prefix) and r["status"] in ("downloading", "queued", "processing")]
        if pending:
            print(json.dumps({"input": path, "total": len(pending), "services_up": True,
                              "counts": {"new": 0, "running": len(pending), "failed": 0, "needs_note": 0, "done": 0},
                              "next_action": "wait", "new": [], "failed": [], "needs_note": []}, ensure_ascii=False))
            return 0
        print(json.dumps({"error": f"no video files under {path}"}, ensure_ascii=False))
        return 2
    up = records is not None
    buckets = core.classify(videos, records or [])
    print(json.dumps({
        "input": path, "total": len(videos), "services_up": up,
        "counts": {k: len(v) for k, v in buckets.items()},
        "next_action": core.next_action(buckets, up),
        "new": buckets["new"][:5], "failed": buckets["failed"],
        "needs_note": buckets["needs_note"],
    }, ensure_ascii=False))
    return 0


# --------------------------------------------------------------------------- prepare
def make_sheets(cache_dir: Path, frames: list[dict]) -> list[str]:
    """Numbered contact sheets (12 frames each) so a reader can pick formula/chart frames."""
    from PIL import Image, ImageDraw, ImageFont

    sheets_dir = cache_dir / "sheets"
    sheets_dir.mkdir(exist_ok=True)
    if not list(sheets_dir.glob("sheet-*.jpg")):
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 26)
        per, cols, w = 12, 3, 420
        h = int(w * 9 / 16)
        for si in range(0, len(frames), per):
            batch = frames[si:si + per]
            rows = (len(batch) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * w, rows * (h + 34)), "black")
            d = ImageDraw.Draw(sheet)
            for i, f in enumerate(batch):
                im = Image.open(cache_dir / "frames" / f["file"]).convert("RGB").resize((w, h))
                x, y = (i % cols) * w, (i // cols) * (h + 34)
                sheet.paste(im, (x, y + 34))
                t = int(f["time"])
                d.text((x + 8, y + 4), f"{f['file']}  @{t // 60:02d}:{t % 60:02d}", fill="yellow", font=font)
            sheet.save(sheets_dir / f"sheet-{si // per + 1}.jpg", quality=80)
    return sorted(str(p.resolve()) for p in sheets_dir.glob("sheet-*.jpg"))


def manifest_path() -> Path:
    return HOME / ".local" / "manifest.json"


def read_manifest() -> dict:
    p = manifest_path()
    return {x["id"]: x for x in json.loads(p.read_text())} if p.exists() else {}


def cmd_prepare(path: str, limit: int) -> int:
    load_env()
    sys.path.insert(0, str(HOME / "src"))
    os.chdir(os.environ["VC_DATA_DIR"])
    from vconvert.cache import Cache
    from vconvert.server.tasks import OUTPUT_ROOT, output_dir

    videos = {str(p) for p in core.collect_videos(path)}
    records = [r for r in (api("/videos") or [])
               if r["source"] in videos and r["status"] == "done" and not r["has_note"]]
    records = sorted(records, key=lambda r: core.natural_key(f"{r['folder']}/{r['title']}"))[:limit]

    manifest = read_manifest()
    (HOME / ".local" / "prompts").mkdir(parents=True, exist_ok=True)
    out = []
    for r in records:
        cache = Cache(r["source"])
        frames = json.loads((cache.dir / "frames" / "index.json").read_text())
        od = OUTPUT_ROOT / output_dir(r["folder"], r["title"])
        entry = {"id": r["id"], "folder": r["folder"], "title": r["title"],
                 "duration_min": round(r["duration_seconds"] / 60, 1),
                 "transcript": str(od / "transcript.md"), "out_dir": str(od),
                 "frames_dir": str((cache.dir / "frames").resolve()), "n_frames": len(frames),
                 "sheets": make_sheets(cache.dir, frames)}
        manifest[r["id"]] = entry
        prompt = HOME / ".local" / "prompts" / f"{r['id']}.md"
        prompt.write_text(core.build_prompt(str(GUIDE), entry))
        out.append({"id": r["id"], "title": r["title"], "prompt": str(prompt)})
    manifest_path().write_text(json.dumps(list(manifest.values()), ensure_ascii=False, indent=1))
    print(json.dumps({"prepared": out}, ensure_ascii=False))
    return 0


# --------------------------------------------------------------------------- load
def cmd_load(ids: list[int]) -> int:
    load_env()
    sys.path.insert(0, str(HOME / "src"))
    from vconvert.server.db import Video, session

    manifest = read_manifest()
    results, failed = [], False
    for vid in ids:
        m = manifest.get(vid)
        note = Path(m["out_dir"]) / "note.md" if m else None
        if not m or not note.exists():
            results.append({"id": vid, "ok": False, "problems": ["no prepared entry or note.md missing"]})
            failed = True
            continue
        md = note.read_text()
        available = {f.name for f in Path(m["frames_dir"]).glob("f-*.jpg")}
        problems = core.validate_note(md, available)
        if problems:
            results.append({"id": vid, "ok": False, "problems": problems})
            failed = True
            continue
        (Path(m["out_dir"]) / "frames").mkdir(exist_ok=True)
        for name in set(re.findall(r"frames/(f-\d{4}\.jpg)", md)):
            shutil.copy2(Path(m["frames_dir"]) / name, Path(m["out_dir"]) / "frames" / name)
        with session() as s:
            s.get(Video, vid).note_md = md
            s.commit()
        results.append({"id": vid, "ok": True, "chars": len(md)})
    print(json.dumps({"results": results}, ensure_ascii=False))
    return 1 if failed else 0


def cmd_youtube(url: str) -> int:
    """Queue a YouTube video/playlist through the API; print the input folder to use next."""
    import urllib.error

    body = json.dumps({"url": url}).encode()
    req = urllib.request.Request(f"{API}/youtube", data=body, headers={"Content-Type": "application/json"})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=180))
    except urllib.error.HTTPError as e:
        print(json.dumps({"error": e.read().decode()[:500]}, ensure_ascii=False))
        return 1
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": f"API not reachable: {e}"}, ensure_ascii=False))
        return 1
    print(json.dumps(r, ensure_ascii=False))
    return 0


def cmd_services() -> int:
    r = subprocess.run(["bash", str(Path(__file__).parent / "ensure_services.sh")], capture_output=True, text=True)
    print(json.dumps({"ok": r.returncode == 0, "log": r.stdout.strip().splitlines()[-8:]}, ensure_ascii=False))
    return r.returncode


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in {"status", "prepare", "load", "services", "youtube"}:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "status" and len(argv) == 3:
        return cmd_status(argv[2])
    if cmd == "prepare" and len(argv) >= 3:
        limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 8
        return cmd_prepare(argv[2], limit)
    if cmd == "load" and len(argv) >= 3:
        return cmd_load([int(a) for a in argv[2:]])
    if cmd == "youtube" and len(argv) == 3:
        return cmd_youtube(argv[2])
    if cmd == "services":
        return cmd_services()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
