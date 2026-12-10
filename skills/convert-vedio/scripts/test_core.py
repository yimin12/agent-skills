"""Tests for the pure logic. Run:  python3 -m pytest ~/.claude/skills/convert-vedio/scripts -q"""

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import core  # noqa: E402

GOOD_NOTE = ("# 标题\n\n> 课程：x\n\n## 概览\n" + "概览内容。" * 30 +
             "\n\n## 核心理论\n\n### 主题\n**结论。** " + "解释内容。" * 30 +
             "\n\n![图](frames/f-0003.jpg)\n\n$$ a = b + c $$\n\n## 要点与行动\n- 记住它\n"
             "\n## 一句话总结\n一句话说清结论。\n")


def test_validate_note_requires_single_line_summary():
    assert "missing section ## 一句话总结" in core.validate_note(
        GOOD_NOTE.split("## 一句话总结")[0], {"f-0003.jpg"})
    two_lines = GOOD_NOTE + "第二行。\n"
    assert any("一句话总结" in p for p in core.validate_note(two_lines, {"f-0003.jpg"}))


# ---- collect_videos ---------------------------------------------------------
def test_collect_videos_recurses_in_natural_order_and_skips_junk(tmp_path):
    for rel in ("课/Chapter 2/10_b.mp4", "课/Chapter 2/9_a.mp4", "课/Chapter 1/1_x.mkv",
                "课/notes.txt", "课/.hidden.mp4", "课/Chapter 1/._1_x.mkv"):
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    names = [p.name for p in core.collect_videos(tmp_path)]
    assert names == ["1_x.mkv", "9_a.mp4", "10_b.mp4"]      # 9 before 10, junk skipped


def test_collect_videos_single_file_and_bad_paths(tmp_path):
    f = tmp_path / "a.mp4"; f.write_bytes(b"x")
    (tmp_path / "b.txt").write_text("x")
    assert core.collect_videos(f) == [f]
    assert core.collect_videos(tmp_path / "b.txt") == []
    assert core.collect_videos(tmp_path / "missing") == []


# ---- classify / next_action ---------------------------------------------------
RECS = [
    {"id": 1, "source": "/v/a.mp4", "status": "done", "has_note": True},
    {"id": 2, "source": "/v/b.mp4", "status": "done", "has_note": False},
    {"id": 3, "source": "/v/c.mp4", "status": "processing", "has_note": False},
    {"id": 4, "source": "/v/d.mp4", "status": "failed", "has_note": False},
    {"id": 5, "source": "/v/e.mp4", "status": "queued", "has_note": False},
    {"id": 6, "source": "/v/f.mp4", "status": "downloading", "has_note": False},
]


def test_classify_buckets_every_state():
    b = core.classify(["/v/a.mp4", "/v/b.mp4", "/v/c.mp4", "/v/d.mp4", "/v/e.mp4", "/v/f.mp4", "/v/new.mp4"], RECS)
    assert b == {"new": ["/v/new.mp4"], "running": [3, 5, 6], "failed": [4],
                 "needs_note": [2], "done": [1]}


@pytest.mark.parametrize("buckets,up,expected", [
    ({"new": [], "running": [], "failed": [], "needs_note": [], "done": [1]}, True, "done"),
    ({"new": ["x"], "running": [3], "failed": [], "needs_note": [2], "done": []}, True, "import"),
    ({"new": [], "running": [3], "failed": [4], "needs_note": [2], "done": []}, True, "retry_failed"),
    ({"new": [], "running": [3], "failed": [], "needs_note": [2], "done": []}, True, "write_notes"),
    ({"new": [], "running": [3], "failed": [], "needs_note": [], "done": []}, True, "wait"),
    ({"new": [], "running": [], "failed": [], "needs_note": [], "done": []}, False, "start_services"),
])
def test_next_action_priority(buckets, up, expected):
    assert core.next_action(buckets, up) == expected


def test_running_the_same_state_twice_gives_the_same_action():
    b = core.classify(["/v/a.mp4"], RECS)
    assert core.next_action(b) == core.next_action(core.classify(["/v/a.mp4"], RECS)) == "done"


# ---- validate_note --------------------------------------------------------------
def test_good_note_passes():
    assert core.validate_note(GOOD_NOTE, {"f-0003.jpg"}) == []


@pytest.mark.parametrize("mutate,expected", [
    (lambda m: m.replace("## 概览", "## 简介"), "missing section ## 概览"),
    (lambda m: m + "\n[00:12:30] 开场", "timestamps present"),
    (lambda m: m.replace("f-0003", "f-0999"), "unknown frames"),
    (lambda m: m.replace("$$ a = b + c $$", "$$ a = b + c"), "unbalanced $$"),
    (lambda m: m.replace("a = b + c", r"\text{约 40%}"), "unescaped %"),
    (lambda m: "短", "too short"),
])
def test_bad_notes_are_caught(mutate, expected):
    problems = core.validate_note(mutate(GOOD_NOTE), {"f-0003.jpg"})
    assert any(expected in p for p in problems), problems


def test_escaped_percent_is_fine():
    note = GOOD_NOTE.replace("a = b + c", r"\text{约 40\%}")
    assert core.validate_note(note, {"f-0003.jpg"}) == []


# ---- build_prompt ---------------------------------------------------------------
def test_prompt_names_every_input_and_the_output_file():
    rec = {"folder": "课/Ch1", "title": "01_第一讲", "duration_min": 7.5, "transcript": "/o/t.md",
           "sheets": ["/c/sheet-1.jpg", "/c/sheet-2.jpg"], "frames_dir": "/c/frames", "out_dir": "/o/dir"}
    p = core.build_prompt("/g/NOTE_GUIDE.md", rec)
    for needle in ("/g/NOTE_GUIDE.md", "/o/t.md", "/c/sheet-1.jpg", "/c/sheet-2.jpg",
                   "/c/frames", "/o/dir/note.md", "01_第一讲", "7.5"):
        assert needle in p


# ---- live check against the running app (skipped when it is not up) ---------------
def _api(path):
    try:
        return json.load(urllib.request.urlopen(f"http://localhost:8000/api{path}", timeout=3))
    except Exception:
        return None


@pytest.mark.skipif(_api("/health") is None, reason="vconvert API is not running")
def test_live_status_script_reports_a_consistent_state():
    script = Path(__file__).parent / "convert_vedio.py"
    inp = os.environ.get("CONVERT_VEDIO_TEST_INPUT", "/Volumes/External/input")
    if not Path(inp).exists():
        pytest.skip(f"{inp} not available")
    out = subprocess.run([sys.executable, str(script), "status", inp], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    s = json.loads(out.stdout)
    assert s["total"] == sum(s["counts"].values())
    assert s["next_action"] in {"import", "retry_failed", "write_notes", "wait", "done"}
    assert s["next_action"] == core.next_action({k: [0] * n for k, n in s["counts"].items()})


# ---- the skill package itself --------------------------------------------------------
SKILL_DIR = Path(__file__).resolve().parent.parent


def test_skill_md_frontmatter_and_size():
    text = (SKILL_DIR / "SKILL.md").read_text()
    head = text.split("---")[1]
    fields = dict(line.split(":", 1) for line in head.strip().splitlines())
    assert fields["name"].strip() == "convert-vedio" == SKILL_DIR.name
    desc = fields["description"].strip()
    assert len(desc) <= 1024 and "Use when" in desc
    assert "argument-hint" in fields
    assert "$ARGUMENTS" in text                       # the path argument is actually used
    assert len(text.splitlines()) <= 100              # skill-writing checklist


def test_every_file_linked_from_skill_md_exists():
    text = (SKILL_DIR / "SKILL.md").read_text()
    import re
    for target in re.findall(r"\]\(([A-Za-z_]+\.md)\)", text):
        assert (SKILL_DIR / target).exists(), target


def test_shell_script_has_valid_syntax():
    r = subprocess.run(["bash", "-n", str(Path(__file__).parent / "ensure_services.sh")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_cli_without_arguments_prints_usage_and_fails():
    r = subprocess.run([sys.executable, str(Path(__file__).parent / "convert_vedio.py")], capture_output=True, text=True)
    assert r.returncode == 2 and "status" in r.stdout


def test_status_on_empty_folder_is_an_error_not_a_crash(tmp_path):
    r = subprocess.run([sys.executable, str(Path(__file__).parent / "convert_vedio.py"), "status", str(tmp_path)],
                       capture_output=True, text=True)
    assert r.returncode == 2 and "no video files" in r.stdout
