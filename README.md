# pi-run

An agent skill that runs the websites, APIs, bots and servers you build with an AI coding assistant on a **Raspberry Pi** on your network instead of on your PC.

You say "test this site" or "run the bot". The assistant checks whether the Pi is online and asks you where to run it. Then it deploys the project to the Pi with Docker Compose, checks that it actually works, and gives you the link. If the Pi is off, it runs the project locally.

Works with **Claude Code**, **GitHub Copilot** and **OpenCode**. All three read the same [Agent Skills](https://github.com/agentskills/agentskills) `SKILL.md` format.

```
skills/pi-run/
├── SKILL.md          instructions the assistant follows
└── scripts/pi.py     one helper script, Python stdlib only
examples/hello-web/   minimal app to copy as a starting point
pi-setup/             first-boot config templates for flashing the Pi
install.ps1           links the skill into all three assistants
```

## How it works

1. **Check:** `pi.py check` connects with `ssh pi` and confirms Docker is up. If that fails, it looks up `raspberrypi.local` over mDNS. It sends that query itself, because some networks and DNS filters hijack `.local`. If the Pi has a new IP, it rewrites the `HostName` of the `pi` block in `~/.ssh/config`.
2. **Ask:** Pi or local. Servers and bots that should stay up go to the Pi; quick debugging, heavy builds and Windows-only software stay on the PC.
3. **Deploy:** `pi.py deploy <dir>` streams the project over SSH to `~/apps/<name>` and runs `docker compose up -d --build --force-recreate`. It skips `node_modules`, `.venv`, `__pycache__` and `.git`, which are built for the host machine or not needed.
4. **Verify:** `curl` the published port, or read `pi.py logs <name>` for bots, before calling it done.

## Requirements

**PC:** Windows with OpenSSH (built in), Python 3.8+ and PowerShell.

**Raspberry Pi:** 64-bit OS with Docker and the Compose plugin. A Pi 4 or 5 with Raspberry Pi OS Lite 64-bit is the reference setup.

**SSH:** an alias named `pi` in `~/.ssh/config` that logs in with a key:

```
Host pi
  HostName 192.168.1.50
  User pi
  IdentityFile ~/.ssh/id_ed25519_rpi
  IdentitiesOnly yes
  StrictHostKeyChecking accept-new
```

## Install

```powershell
git clone https://github.com/KamalAraf/pi-run.git $HOME\pi-run
& $HOME\pi-run\install.ps1
```

`install.ps1` creates directory junctions (no admin rights needed) from each assistant's personal skills folder to `skills/pi-run`, so there is only one copy to edit:

| Assistant | Skills folder |
|---|---|
| Claude Code | `~/.claude/skills/pi-run` |
| GitHub Copilot | `~/.copilot/skills/pi-run` |
| OpenCode | `~/.config/opencode/skills/pi-run` |

`SKILL.md` calls the script by its absolute path (`C:/Users/kamal/pi-run/...`). If you clone the repo somewhere else, update that path.

## Using the script by hand

```
python -I skills/pi-run/scripts/pi.py check            # ONLINE <ip> | OFFLINE <reason>
python -I skills/pi-run/scripts/pi.py deploy hello-web  # a folder in ~/pi-apps, or any path
python -I skills/pi-run/scripts/pi.py logs hello-web 100
python -I skills/pi-run/scripts/pi.py stop hello-web
python -I skills/pi-run/scripts/pi.py ps
python -I skills/pi-run/scripts/pi.py selftest
```

Try the example:

```powershell
python -I skills/pi-run/scripts/pi.py deploy examples/hello-web
# then open http://<pi-ip>:8080
```

## Setting up a new Pi

1. Flash **Raspberry Pi OS Lite (64-bit)** to the microSD card, with Raspberry Pi Imager or any raw image writer.
2. On the card's `bootfs` partition, replace `user-data` and `network-config` with the files in [`pi-setup/`](pi-setup/). Fill in your Wi-Fi details, SSH public key and password hash (`openssl passwd -6`).
3. Append `cfg80211.ieee80211_regdom=<COUNTRY>` to the single line in `cmdline.txt`, so Wi-Fi is not blocked.
4. Boot the Pi, find it with `pi.py check` (or your router), then install Docker:
   ```
   ssh pi "sudo apt-get install -y docker.io docker-compose && sudo usermod -aG docker pi"
   ```

## Notes and limits

- Deployed apps are reachable only from the same network, at `http://<pi-ip>:<port>`. The IP can change when the network's DHCP gives the Pi a new address; `pi.py check` follows it.
- Deploy extracts over the previous copy. Data files the app writes in its folder survive, but files you delete locally stay on the Pi until you remove them.
- The Pi is slower than a modern PC. Use it because it is always on, low-power and isolated, not for speed.
