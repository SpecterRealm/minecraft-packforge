# AGENTS.md

Pack Forge is a local web GUI and a NeoForge mod for building Minecraft
modpacks. [README.md](README.md) says what each page does and where each module
lives. Words the code and docs use are in [GLOSSARY.md](GLOSSARY.md).

## Commands

```sh
make lint-setup      # once per clone: run the lint gate before every push
make check           # lint gate and every tests/ folder, the same as CI
make serve           # http://localhost:7420
```

`make workshop` starts the game, which opens a window and takes the mouse. Ask
before running it. The mod's tests run without one:
`cd mod && ./gradlew runGameTestServer`.

## Rules

- This repository is public: no names, email addresses, private data or
  CurseForge API data.
- Work starts from a Pack Forge ticket (`PF-…`) on a branch and reaches `main`
  by a pull request.
- Python is stdlib only and the web page has no build step. CI installs nothing,
  so a test that needs another tool (`node`, a cp-verdant checkout) skips
  without it.
- `scripts/lint.sh` is the lint gate (`make lint`, the pre-push hooks, CI). Fix
  a failure; do not go around the hook.
- Pack data lives in the pack's own repository, and everything Pack Forge writes
  goes in `workspace/<pack>/`. Only an export the user confirms writes into a
  pack repository.
- Write every shell dollar sign in `.woodpecker/` as two; see
  [docs/ci.md](docs/ci.md).

## Where to read next

- Pages and screens: [docs/design/ui-standard.md](docs/design/ui-standard.md)
  and [brand/BRAND-NOTE.md](brand/BRAND-NOTE.md).
- The game mod and headless runs: [docs/jei-dump.md](docs/jei-dump.md),
  [docs/headless.md](docs/headless.md).
- Captures: [docs/capture.md](docs/capture.md),
  [docs/snapshot-diff.md](docs/snapshot-diff.md).
- CI and releases: [docs/ci.md](docs/ci.md).
