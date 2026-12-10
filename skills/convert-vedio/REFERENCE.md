# convert-vedio reference

## Subcommands (all print JSON)

- `status <path>` → `{input, total, services_up, counts{new,running,failed,needs_note,done}, next_action, new[≤5], failed[ids], needs_note[ids]}`.
  Priority of `next_action`: start_services > import > retry_failed > write_notes > wait > done.
  Exit 2 if the path has no videos.
- `services` → starts missing postgres(5433) / redis(6380) / api(8000) / 4 workers / web(8080). Safe to repeat.
- `prepare <path> [--limit N]` → builds numbered contact sheets of candidate frames under the video's cache dir and
  one prompt per video in `<project>/.local/prompts/<id>.md`; manifest in `<project>/.local/manifest.json`.
- `load <id>…` → validates `<output>/<course>/<chapter>/<video>/note.md` and stores it; copies the screenshots it
  references to `…/frames/`. Exit 1 if any note is rejected.

## What `validate_note` rejects

Missing `## 概览` / `## 核心理论` / `## 要点与行动`, no `# ` title, under 400 chars, timestamps like `[00:12:30]`,
screenshots that do not exist, unbalanced `$$`, and a bare `%` inside a formula (TeX comment — write `\%`).

## Troubleshooting

- `services_up: false` → run `services`. If postgres fails, check `<project>/.local/logs/postgres.log`.
- Videos stuck in `running` for long: workers may have died; `services` restarts them, then `retry_failed`/re-import.
- `status` finds no videos on a mounted drive: macOS may block the terminal from Network Volumes / Removable Volumes
  (System Settings → Privacy & Security → Files and Folders).
- Output location comes from `VC_OUTPUT_DIR` / `VC_INPUT_DIR` in `<project>/.local/env.sh`.
