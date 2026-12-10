"""Pure logic for /convert-vedio: no vconvert imports, no network, easy to test."""

from __future__ import annotations

import re
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv",
              ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"}


def natural_key(text: str) -> list:
    """Sort key so lecture 2 comes before lecture 10."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def collect_videos(path: str | Path) -> list[Path]:
    """A video file, or every video under a folder at any depth (natural order)."""
    p = Path(path).expanduser()
    if p.is_file():
        return [p] if p.suffix.lower() in VIDEO_EXTS else []
    if not p.is_dir():
        return []
    found = [f for f in p.rglob("*")
             if f.is_file() and f.suffix.lower() in VIDEO_EXTS and not f.name.startswith(".")]
    return sorted(found, key=lambda f: natural_key(str(f)))


def classify(videos: list[str], records: list[dict]) -> dict:
    """Bucket each video by how far the pipeline got.

    records: rows from GET /api/videos (needs source, status, has_note, id).
    """
    by_source = {r["source"]: r for r in records}
    buckets = {"new": [], "running": [], "failed": [], "needs_note": [], "done": []}
    for v in videos:
        r = by_source.get(v)
        if r is None:
            buckets["new"].append(v)
        elif r["status"] in ("downloading", "queued", "processing"):
            buckets["running"].append(r["id"])
        elif r["status"] == "failed":
            buckets["failed"].append(r["id"])
        elif not r["has_note"]:
            buckets["needs_note"].append(r["id"])
        else:
            buckets["done"].append(r["id"])
    return buckets


def next_action(buckets: dict, services_up: bool = True) -> str:
    """One step per run so the skill is safe to repeat with /loop."""
    if not services_up:
        return "start_services"
    if buckets["new"]:
        return "import"
    if buckets["failed"]:
        return "retry_failed"
    if buckets["needs_note"]:
        return "write_notes"
    if buckets["running"]:
        return "wait"
    return "done"


def validate_note(md: str, frames_available: set[str]) -> list[str]:
    """Problems that would make a note render badly or break the rules; [] = fine."""
    problems = []
    for heading in ("## 概览", "## 核心理论", "## 要点与行动", "## 一句话总结"):
        if heading not in md:
            problems.append(f"missing section {heading}")
    tail = md.split("## 一句话总结", 1)[1] if "## 一句话总结" in md else ""
    summary_lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]
    if summary_lines and (len(summary_lines) != 1
                          or len(re.findall(r"[一-鿿]", summary_lines[0])) > 70):
        problems.append("一句话总结 must be a single line of at most 60 Chinese characters")
    if not md.lstrip().startswith("# "):
        problems.append("missing # title")
    if len(md) < 400:
        problems.append(f"too short ({len(md)} chars)")
    if re.search(r"\[\d\d:\d\d(:\d\d)?\]", md):
        problems.append("timestamps present")
    refs = set(re.findall(r"frames/(f-\d{4}\.jpg)", md))
    unknown = sorted(refs - frames_available)
    if unknown:
        problems.append(f"unknown frames {unknown}")
    if md.count("$$") % 2:
        problems.append("unbalanced $$")
    for block in re.findall(r"\$\$(.+?)\$\$", md, re.S):
        if re.search(r"(?<!\\)%", block):
            problems.append("unescaped % inside a formula (TeX comment)")
            break
    return problems


def build_prompt(guide: str, rec: dict) -> str:
    """The instruction handed to one note-writing subagent."""
    sheets = "\n".join(f"   - {s}" for s in rec["sheets"])
    return (
        f"为一个课程视频写学习笔记。先读写作规范：{guide}\n\n"
        f"视频：{rec['folder']} / {rec['title']}（{rec['duration_min']} 分钟）\n"
        f"1. 用 Read 读逐字稿：{rec['transcript']}\n"
        f"2. 用 Read 看截图拼图（每格左上角黄字是帧文件名和出现时间）：\n{sheets}\n"
        f"   挑出含公式、图表、表格的帧。要抄公式的帧，先用 Read 打开原图 "
        f"{rec['frames_dir']}/f-NNNN.jpg 看清楚再写 LaTeX。\n"
        f"3. 按规范把笔记写到 {rec['out_dir']}/note.md（用 Write 覆盖）。\n"
        f"截图只能引用 {rec['frames_dir']} 里真实存在的文件名，格式 ![说明](frames/f-NNNN.jpg)。\n"
        f"完成后只回复一行：用了几张截图、几个公式、有无不确定之处。"
    )
