# pi-run

[![npm](https://img.shields.io/npm/v/pi-run-skill)](https://www.npmjs.com/package/pi-run-skill)
[![test](https://github.com/KamalAraf/pi-run/actions/workflows/test.yml/badge.svg)](https://github.com/KamalAraf/pi-run/actions/workflows/test.yml)
[![license](https://img.shields.io/badge/license-PolyForm%20Noncommercial-blue)](LICENSE)

An agent skill that runs the websites, APIs, bots and servers you build with an AI coding assistant on a **Raspberry Pi** on your network instead of on your computer.

You say "test this site" or "run the bot". The assistant checks whether the Pi is online and asks you where to run it. Then it deploys the project to the Pi with Docker Compose, checks that it actually works, and gives you the link. If the Pi is off, it runs the project locally.

Works with **Claude Code**, **GitHub Copilot** and **OpenCode**, on Windows, macOS and Linux. All three read the same [Agent Skills](https://github.com/agentskills/agentskills) `SKILL.md` format.

## Install

```sh
npx pi-run-skill install
```

This copies the skill into every assistant it finds:

| Assistant | Skill folder |
|---|---|
| Claude Code | `~/.claude/skills/pi-run` |
| GitHub Copilot | `~/.copilot/skills/pi-run` |
| OpenCode | `~/.config/opencode/skills/pi-run` |

If it finds none of them, it uses `~/.agents/skills/pi-run`. Pick assistants yourself with `--claude`, `--copilot` or `--opencode`. To remove the skill, run `npx pi-run-skill uninstall`. Run `install` again later to update.

**Requirements:** Node.js 18+ (only for the installer), Python 3.8+, and an OpenSSH client (built into Windows 10+, macOS and Linux).

## Set up the Raspberry Pi

The skill needs two things:

1. **A Pi with a 64-bit OS, Docker and Compose.** Raspberry Pi OS Lite (64-bit) on a Pi 4 or 5 is the reference setup:
   ```sh
   sudo apt-get install -y docker.io docker-compose && sudo usermod -aG docker $USER
   ```
2. **An SSH alias named `pi` that logs in with a key,** in `~/.ssh/config`:
   ```
   Host pi
     HostName 192.168.1.50
     User pi
     IdentityFile ~/.ssh/id_ed25519_rpi
     IdentitiesOnly yes
     StrictHostKeyChecking accept-new
   ```
   Check it with `ssh pi docker ps`. It must work without a password prompt.

**Flashing a new Pi:**

1. Write Raspberry Pi OS Lite (64-bit) to the card with Raspberry Pi Imager or any raw image writer.
2. On the card's `bootfs` partition, replace `user-data` and `network-config` with the templates in [`pi-setup/`](pi-setup/). Fill in your Wi-Fi details, SSH public key and password hash (`openssl passwd -6`).
3. Append `cfg80211.ieee80211_regdom=<COUNTRY>` to the single line in `cmdline.txt`, so Wi-Fi is not blocked.

On first boot the Pi joins your Wi-Fi with SSH turned on.

## How it works

```
skills/pi-run/
├── SKILL.md          what the assistant follows
└── scripts/pi.py     one helper script, Python stdlib only
```

1. **Check:** `pi.py check` runs `ssh pi` and confirms Docker is up. If that fails, it looks up `raspberrypi.local` over mDNS. It sends that query itself, because some networks and DNS filters hijack `.local`. If the Pi has a new IP, it rewrites the alias's `HostName` in `~/.ssh/config`.
2. **Ask:** Pi or local. Servers and bots that should stay up go to the Pi; quick debugging, heavy builds and OS-specific software stay on your computer.
3. **Deploy:** `pi.py deploy <dir>` streams the project over SSH to `~/apps/<name>` and runs `docker compose up -d --build --force-recreate`. It skips `node_modules`, `.venv`, `__pycache__` and `.git`, which are built for your computer or not needed.
4. **Verify:** the assistant curls the published port, or reads the logs for bots, before calling it done.

You can also use the script by hand (`python` instead of `python3` on Windows):

```sh
python3 -I ~/.claude/skills/pi-run/scripts/pi.py check             # ONLINE <ip> | OFFLINE <reason>
python3 -I ~/.claude/skills/pi-run/scripts/pi.py deploy hello-web  # a folder in ~/pi-apps, or any path
python3 -I ~/.claude/skills/pi-run/scripts/pi.py logs hello-web 100
python3 -I ~/.claude/skills/pi-run/scripts/pi.py stop hello-web
python3 -I ~/.claude/skills/pi-run/scripts/pi.py ps
```

Try it with the example in this repo: `pi.py deploy examples/hello-web`, then open `http://<pi-ip>:8080`.

## Configuration

Settings are optional environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `PI_RUN_HOST` | `pi` | SSH alias of the Pi in `~/.ssh/config` |
| `PI_RUN_MDNS` | `raspberrypi.local` | mDNS name the Pi announces (its hostname + `.local`) |
| `PI_RUN_APPS` | `~/pi-apps` | Folder where your projects live |

## Notes and limits

- Apps are reachable only from the same network, at `http://<pi-ip>:<port>`. The IP can change when your router gives the Pi a new address; `pi.py check` follows it.
- Deploy extracts over the previous copy. Data files the app writes in its folder survive, but files you delete locally stay on the Pi until you remove them.
- Use the Pi because it is always on, low-power and isolated, not for speed: a modern laptop is several times faster.

## Development

```sh
git clone https://github.com/KamalAraf/pi-run.git
cd pi-run
npm test                       # node:test checks + pi.py self-test
node bin/cli.js install --link # point your assistants at this checkout
```

## License

[PolyForm Noncommercial 1.0.0](LICENSE). You may use, change and share pi-run for any **noncommercial** purpose, as long as you keep the notice crediting the author:

> Required Notice: Copyright (c) 2026 KamalAraf (https://github.com/KamalAraf/pi-run)

For commercial use, contact the author.
