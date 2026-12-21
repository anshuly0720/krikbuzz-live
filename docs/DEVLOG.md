# Dev log

## Day 0 — Mon 21 Dec: skeleton with the production shape

| File | Why it exists |
|---|---|
| `.gitattributes` | Forces LF line endings in git, so files work inside Linux containers even though we develop on Windows. |
| `.gitignore` | Keeps secrets (`.env`), dependencies and build output out of git. |
| `.env.example` | Every setting the app needs, with safe placeholders. Copied to `.env`, which is never committed. |
| `README.md` | Overview, how to run it, test logins and feature status (filled in as we go). |
| `ARCHITECTURE.md` | System design: diagram, data model, trade-offs (grows each day). |
| `docs/DEVLOG.md` | This file: what was built each day and why. |
| `docs/WALKTHROUGH.md` | Prepared answers to the three walkthrough questions. |
| `scripts/.gitkeep`, `loadtest/results/.gitkeep` | Keep the empty folders in git until real files arrive. |