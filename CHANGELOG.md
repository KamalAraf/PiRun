# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.1.2] - 2026-12-20

### Added

- PiRun is a Claude Code plugin: `/plugin install pi-run --marketplace KamalAraf/PiRun`. The repository is its own plugin marketplace.
- A demo of a real deploy at the top of the README.

### Changed

- PiRun is now under the MIT License, instead of PolyForm Noncommercial: any use is allowed, commercial included, as long as the copyright notice stays.

## [1.1.1] - 2026-12-19

### Changed

- The project is now called PiRun and lives at <https://github.com/KamalAraf/PiRun>. The old links redirect there. The skill is still `pi-run` and the npm package is still `pi-run-skill`, so installs and automatic updates keep working.

## [1.1.0] - 2026-12-19

### Added

- Automatic updates: once a day, `pi.py check` installs a newer version from npm and prints `UPDATED`, so the assistant can tell the user. Set `PI_RUN_NO_UPDATE=1` to turn it off.
- `npx pi-run-skill update`: refreshes existing npm installs without adding the skill to other assistants. Links (`--link`) and zip installs are left alone.

## [1.0.0] - 2026-12-19

### Added

- `pi-run` agent skill for Claude Code, GitHub Copilot and OpenCode: it checks whether the Raspberry Pi is reachable, asks where to run, deploys with Docker Compose and verifies the result, or falls back to running locally.
- `pi.py` helper with the commands `check`, `deploy`, `logs`, `stop`, `ps` and `selftest`, using the Python standard library only. It finds the Pi over mDNS when its IP changes and updates the SSH alias.
- `npx pi-run-skill install` / `uninstall` for every detected assistant, with a `--link` mode for development.
- A release zip of the skill folder, for installing without Node.js.
- `PI_RUN_HOST`, `PI_RUN_MDNS` and `PI_RUN_APPS` settings.
- `hello-web` example and first-boot templates for flashing a Pi.

[1.1.2]: https://github.com/KamalAraf/PiRun/releases/tag/v1.1.2
[1.1.1]: https://github.com/KamalAraf/PiRun/releases/tag/v1.1.1
[1.1.0]: https://github.com/KamalAraf/PiRun/releases/tag/v1.1.0
[1.0.0]: https://github.com/KamalAraf/PiRun/releases/tag/v1.0.0
