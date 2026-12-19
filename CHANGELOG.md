# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-19

### Added

- `pi-run` agent skill for Claude Code, GitHub Copilot and OpenCode: it checks whether the Raspberry Pi is reachable, asks where to run, deploys with Docker Compose and verifies the result, or falls back to running locally.
- `pi.py` helper with the commands `check`, `deploy`, `logs`, `stop`, `ps` and `selftest`, using the Python standard library only. It finds the Pi over mDNS when its IP changes and updates the SSH alias.
- `npx pi-run-skill install` / `uninstall` for every detected assistant, with a `--link` mode for development.
- A release zip of the skill folder, for installing without Node.js.
- `PI_RUN_HOST`, `PI_RUN_MDNS` and `PI_RUN_APPS` settings.
- `hello-web` example and first-boot templates for flashing a Pi.

[1.0.0]: https://github.com/KamalAraf/pi-run/releases/tag/v1.0.0
