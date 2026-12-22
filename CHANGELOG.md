# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.2.0] - 2026-12-22

### Added

- `pi.py status <name>` (state, restarts and URLs), `pi.py rm <name> [--volumes]` (remove the app and its folder) and `pi.py exec <name> <service> -- <cmd...>`.
- `--host <alias>` on every command, to use another Pi than `PI_RUN_HOST`.
- `deploy --name <name>` picks the app name.
- After `up`, deploy waits up to 60 seconds for each published port to answer and prints `URL http://<ip>:<port>`, or names the port that never answered.
- The installer finds Python through the Windows `py -3` launcher too.

### Changed

- Deploy syncs instead of copying everything: it sends only new and changed files, deletes files that you deleted locally, and never replaces or deletes a file that changed on the Pi since the last deploy (`SKIPPED <path> (changed on the Pi)`). The first deploy after upgrading also skips files that already differ on the Pi.
- App names are the folder name in lowercase ASCII, and an app folder on the Pi belongs to the local folder that first deployed it.
- `--force-recreate` is used only when the deploy changed files, so an unchanged redeploy restarts nothing.
- `ps` lists only PiRun apps, plus the ports that other containers hold.
- `check` prints its result before the daily update, which now gives up after about 20 seconds with `UPDATE AVAILABLE`.
- `check` requires Docker Compose v2 and ends `OFFLINE` with the reason from ssh or Docker.
- Build output and caches (`target`, `.next`, `.nuxt`, `.cache`, `.pytest_cache`, `.gradle`, `.idea`…) are no longer sent.
- The npm installer moved from `bin/` to `installer/`, because the Claude plugin directory refuses plugins with a `bin/` folder. `npx pi-run-skill` works as before.
- The skill tells the assistant more Compose rules (one-shot jobs, service names, volumes, `.env`) and when not to use the Pi.

### Fixed

- A deploy replaced data written on the Pi (a database, uploads) with the local copy, and files deleted locally stayed on the Pi.
- A folder that a container created as root made the deploy fail.
- Scripts deployed from Windows lost their exec bit; a `*.sh` with CRLF line endings now gets a warning.
- `check` could rewrite the `HostName` of another host in `~/.ssh/config`, and missed `Host` blocks written as `host pi other`, `Host=pi` or `HostName=x`.
- `npx pi-run-skill install --link` from npx linked to npm's cache folder; it now asks for a clone.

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

[1.2.0]: https://github.com/KamalAraf/PiRun/releases/tag/v1.2.0
[1.1.2]: https://github.com/KamalAraf/PiRun/releases/tag/v1.1.2
[1.1.1]: https://github.com/KamalAraf/PiRun/releases/tag/v1.1.1
[1.1.0]: https://github.com/KamalAraf/PiRun/releases/tag/v1.1.0
[1.0.0]: https://github.com/KamalAraf/PiRun/releases/tag/v1.0.0
