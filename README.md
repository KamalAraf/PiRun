# PiRun

[![npm](https://img.shields.io/npm/v/pi-run-skill)](https://www.npmjs.com/package/pi-run-skill?activeTab=readme)
[![release](https://img.shields.io/github/v/release/KamalAraf/PiRun)](https://github.com/KamalAraf/PiRun/releases/latest)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**Run what your AI coding assistant builds on a Raspberry Pi, not on your computer.**

![You ask the assistant to test the site; it checks the Pi, asks where to run, deploys with Docker Compose and checks that the page answers](https://raw.githubusercontent.com/KamalAraf/PiRun/main/docs/pirun-demo.gif)

PiRun is an agent skill (`pi-run`) for **Claude Code**, **GitHub Copilot** and **OpenCode**. When you ask your assistant to test a site, run a bot or start a server, it:

1. checks whether your Raspberry Pi is online,
2. asks whether to run there or on this computer,
3. deploys the project to the Pi with Docker Compose,
4. checks that it actually works, then gives you the link.

If the Pi is off, it runs the project locally as usual. It works on Windows, macOS and Linux. The commands and outputs in the demo are a real deploy of [`examples/hello-web`](examples/hello-web) to a Pi 4.

## Install

Pick one of these ways.

**In Claude Code, as a plugin:** run this in Claude Code (2.1.275 or later):

```
/plugin install pi-run --marketplace KamalAraf/PiRun
```

On older versions, run `/plugin marketplace add KamalAraf/PiRun` first, then `/plugin install pi-run@pirun`.

**With npm**, for Claude Code, GitHub Copilot and OpenCode at once:

```sh
npx pi-run-skill install
```

The installer copies the skill into every assistant it finds on your computer. Pick assistants yourself with `--claude`, `--copilot` or `--opencode`. To remove the skill, run `npx pi-run-skill uninstall`.

Don't install both the Claude Code plugin and the npm copy for Claude Code: you would get the skill twice. With the plugin, use `npx pi-run-skill install --copilot --opencode` for the other assistants.

**Updates are automatic.** Once a day, when the skill checks the Pi, it asks npm for a newer version and installs it, and your assistant tells you. To update right away, run `npx pi-run-skill update`. To turn automatic updates off, set `PI_RUN_NO_UPDATE=1`.

| Assistant | Skill folder |
|---|---|
| Claude Code | `~/.claude/skills/pi-run` |
| GitHub Copilot | `~/.copilot/skills/pi-run` |
| OpenCode | `~/.config/opencode/skills/pi-run` |
| none detected | `~/.agents/skills/pi-run` |

**From a release, without Node.js:** download `pi-run-skill-<version>.zip` from the [latest release](https://github.com/KamalAraf/PiRun/releases/latest) and unzip it into one of the folders above. You get a `pi-run` folder that contains `SKILL.md`. A zip install does not update itself; download a new zip to update.

**From source:**

```sh
git clone https://github.com/KamalAraf/PiRun.git
node PiRun/installer/cli.js install --link   # links instead of copying: edits to the clone apply right away
```

A linked install never auto-updates: you update it with `git pull`.

**Requirements:** Python 3.8+ and an OpenSSH client, which is built into Windows 10+, macOS and Linux. Node.js 18+ is needed only for the npm installer.

## Set up the Raspberry Pi

The skill needs two things.

**1. A Pi with a 64-bit OS, Docker and Docker Compose.** The reference setup is a Pi 4 or 5 with Raspberry Pi OS Lite (64-bit):

```sh
sudo apt-get install -y docker.io docker-compose && sudo usermod -aG docker $USER
```

`docker compose version` must work (Compose v2). If it doesn't, install Docker from Docker's own repository instead: `curl -fsSL https://get.docker.com | sh`. The Pi also needs `python3`, which Raspberry Pi OS includes.

**2. An SSH alias named `pi` that logs in with a key.** Put it in `~/.ssh/config`:

```
Host pi
  HostName 192.168.1.50
  User pi
  IdentityFile ~/.ssh/id_ed25519_rpi
  IdentitiesOnly yes
  StrictHostKeyChecking accept-new
```

Check it with `ssh pi docker ps`. It must work without a password prompt.

### Flashing a new Pi

1. Write Raspberry Pi OS Lite (64-bit) to the microSD card with [Raspberry Pi Imager](https://www.raspberrypi.com/software/) or any raw image writer.
2. On the card's `bootfs` partition, replace `user-data` and `network-config` with the templates in [`pi-setup/`](pi-setup/). Fill in your Wi-Fi details, your SSH public key and a password hash from `openssl passwd -6`.
3. Append `cfg80211.ieee80211_regdom=<COUNTRY>` to the single line in `cmdline.txt`, so Wi-Fi is not blocked.

On first boot the Pi joins your Wi-Fi with SSH turned on.

## How it works

The skill is one instruction file and one helper script that uses only the Python standard library:

```
skills/pi-run/
├── SKILL.md         the steps the assistant follows
└── scripts/pi.py    check, deploy, status, logs, stop, rm, exec, ps
```

- **Finding the Pi.** `pi.py check` runs `ssh pi` and confirms that Docker and Docker Compose v2 work. If that fails, it looks up `raspberrypi.local` over mDNS. It sends that query itself, because some routers and DNS filters break `.local` names. If the Pi has a new IP, it rewrites the alias's `HostName` in `~/.ssh/config`, and touches no other host.
- **Deploying.** `pi.py deploy <dir>` syncs the project over SSH to `~/apps/<name>` on the Pi and runs `docker compose up -d --build`. The app name is the folder name in lowercase; `--name` picks another one. The Pi keeps a list of the files the last deploy sent, so a deploy sends only new and changed files and deletes only files it sent before that you deleted locally. A file that changed on the Pi since, such as a database the app writes, is never replaced or deleted: deploy prints `SKIPPED <path> (changed on the Pi)`. It skips `node_modules`, `.venv`, `.git`, build output (`target`, `.next`) and caches: they are built for your computer, not for the Pi's ARM processor, or not needed.
- **Verifying.** After `up`, deploy waits up to 60 seconds for each published port to answer and prints `URL http://<pi-ip>:<port>`. For bots and jobs the assistant reads the logs.

You can run the script yourself. Use `python` instead of `python3` on Windows.

```sh
python3 -I ~/.claude/skills/pi-run/scripts/pi.py check              # ONLINE <ip> | OFFLINE <reason>
python3 -I ~/.claude/skills/pi-run/scripts/pi.py deploy my-site     # a folder in ~/pi-apps, or any path
python3 -I ~/.claude/skills/pi-run/scripts/pi.py status my-site     # state, restarts, URLs
python3 -I ~/.claude/skills/pi-run/scripts/pi.py logs my-site 100
python3 -I ~/.claude/skills/pi-run/scripts/pi.py exec my-site web -- ls /app
python3 -I ~/.claude/skills/pi-run/scripts/pi.py stop my-site       # docker compose down
python3 -I ~/.claude/skills/pi-run/scripts/pi.py rm my-site          # also deletes ~/apps/my-site; --volumes drops its volumes
python3 -I ~/.claude/skills/pi-run/scripts/pi.py ps                 # PiRun apps and the ports in use
```

Add `--host <alias>` to any command to use another Pi than `PI_RUN_HOST`.

To try it right away, deploy [`examples/hello-web`](examples/hello-web) and open `http://<pi-ip>:8080`.

## Configuration

All settings are optional environment variables.

| Variable | Default | Meaning |
|---|---|---|
| `PI_RUN_HOST` | `pi` | SSH alias of the Pi in `~/.ssh/config` |
| `PI_RUN_MDNS` | `raspberrypi.local` | mDNS name of the Pi: its hostname followed by `.local` |
| `PI_RUN_APPS` | `~/pi-apps` | Folder that holds your projects |
| `PI_RUN_NO_UPDATE` | unset | Set to `1` to turn off the daily automatic update |

## Limits

- Deployed apps are reachable only from the same network, at `http://<pi-ip>:<port>`.
- An app folder on the Pi belongs to the local folder that first deployed it. Deploying the same name from another folder or computer is refused: pass `--name`, or remove the app with `pi.py rm`.
- If a container created a folder as root, deploy cannot write into it and says so; the rest of the deploy goes on.
- The Pi is slower than a modern computer. Its value is that it is always on, uses little power and keeps experiments away from your own machine.

## License

PiRun is released under the [MIT License](LICENSE). You can use, change and share it for any purpose, commercial included, as long as you keep the copyright notice that credits the author:

> Copyright (c) 2026 KamalAraf (https://github.com/KamalAraf/PiRun)
