# agent-skills

A collection of original agent workflows and a manifest-driven installer that deploys them to Claude Code, Codex, and Gemini from one checkout.

![Installer flow from author-owned skill folders and third-party pins through verification and archiving to three agent clients](docs/images/installation.svg)

## What it does

- Links local skill folders into detected agent clients and applies per-skill target rules from the manifest.
- Resolves optional third-party skills at pinned commits, verifies their directory tree hashes, and caches verified copies outside the checkout. The repository ships the pins.
- Archives disabled skills and conflicting entries under dated directories, and links manifest-listed helper scripts.
- Offers a status view and a periodic pull mode for keeping separate checkouts aligned.

## Architecture

```mermaid
flowchart LR
    Local["Original skills and helpers"] --> Install["install.py"]
    Manifest["skills.json"] --> Install
    Install -->|"Fetch pinned commit and verify tree"| Cache["Third-party cache"]
    Cache -->|"Verified folder"| Install
    Install -->|"Symlink per target"| Clients["Claude Code / Codex / Gemini"]
    Install -->|"Symlink listed helpers"| Bin["User bin directory"]
    Install -->|"Move disabled or conflicting entries"| Archive["Dated archive"]
```

[install.py](install.py) discovers first-party skills by looking for `SKILL.md` under [skills/](skills/). [skills.json](skills.json) supplies client discovery paths (`targets`), client-specific rules (`only`), third-party pins (`vendor`), disabled names (`off`), and helper scripts (`bin`).

### Included workflows

| Workflow | What it produces |
| --- | --- |
| [Paper intake](skills/paper-intake/SKILL.md) | Linked paper notes, PDFs, and catalog entries in an Obsidian workspace |
| [Video to notes](skills/convert-vedio/SKILL.md) and [course cheatsheets](skills/course-cheatsheet/SKILL.md) | Structured study notes and compact practice references |
| [Goal handoff](skills/goal-handoff/SKILL.md) and [work delta](skills/work-delta/SKILL.md) | Explicit dispatch scope and a summary of changes since the last checkpoint |
| [Candidate verification](skills/verify-candidate/SKILL.md) | Acceptance evidence for a specified commit or artifact |

## Engineering highlights

- **Pin the source and verify the installed files.** Each third-party entry records a repository, subdirectory, commit, and expected Git tree hash. The installer checks cached trees and validates fresh downloads before linking them. If verification fails, the existing client entry stays in place. [Installer](install.py) · [Manifest](skills.json)
- **Preserve user files when reconciling links.** Conflicts and disabled entries move to a dated archive with collision-safe suffixes. Correct links are reused and unrelated unmanaged entries are left alone. [Installer](install.py)
- **Keep scheduled updates predictable.** A file lock serializes installation runs for the same user. `--pull` uses a fast-forward merge and skips the update when an ordinary checkout has tracked edits. [Installer](install.py)

## Tech stack

Python 3.9+ standard library, Git, and filesystem symlinks on macOS and Linux. The optional timer uses launchd on macOS or a systemd user unit on Linux.

## Getting started

From the checkout, inspect the detected clients and current skill entries.

```bash
python3 install.py --status
```

To install, set up the clients you want to target and run `python3 install.py`. It uses each client's user configuration directory to decide whether to link skills. On a fresh machine the bundled manifest's third-party pins require network access to fetch their archives. For a first-party-only install, set `vendor` to an empty object in your local copy of [skills.json](skills.json).

Use `python3 install.py --pull` to fetch from `origin`, fast-forward from the configured upstream, and reconcile links. `python3 install.py --timer` installs the periodic pull job on a host with the corresponding service manager.

## Tests

A source scan with `rg -c '^def test_' skills/convert-vedio/scripts/test_core.py` found **16 test functions** in the video workflow, including parameterized functions and a live-service check. To run the suite with pytest installed:

```bash
python3 -m pytest -q skills/convert-vedio/scripts/test_core.py
```

A separate offline installer check exercised three client targets, Codex-only filtering, archived entries, and vendor-cache reuse. A synthetic archive with a mismatched tree pin was rejected and the existing link stayed in place.

## Status and limitations

The installer targets macOS and Linux. Installed workflows have their own prerequisites. Orca fleet workflows need an Orca setup, video conversion needs a separate local application, and paper intake uses an Obsidian workspace and a deep-reading workflow. See the individual [skill definitions](skills/) for setup details.
