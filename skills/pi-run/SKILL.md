---
name: pi-run
description: Run and test the user's websites, web apps, APIs, bots, servers and demos on their Raspberry Pi 4 (Docker, reached as `ssh pi`) instead of this PC, when the Pi is online. Use this whenever the user asks to try, test, run, launch, start, serve, host or "fammi vedere" something that runs as a process — a site, server, backend, API, bot (Discord/Telegram), scraper, scheduled job, database or demo — even if they don't mention the Pi. Checks whether the Pi is reachable, asks the user where to run it, deploys there with Docker Compose, or falls back to running locally. Not for unit tests, linting, or one-shot scripts that just print a result.
---

# Run on the Raspberry Pi (or locally)

The user's Raspberry Pi 4 (8 GB, Raspberry Pi OS Lite 64-bit, Docker + Compose) sits on the same Wi-Fi as this Windows PC. Things that *run* (servers, bots, demos) should run there when it's on, so the PC stays free, but ask first. The PC is faster; the Pi is useful because it's always on and isolated, so don't promise speed.

Reply in the user's language, in plain words. Every command below uses one script:

```
python -I C:/Users/kamal/pi-run/skills/pi-run/scripts/pi.py <command>
```

## 1. Check the Pi

`pi.py check`

- `ONLINE <ip>`: reachable and Docker works. If the IP changed, the script has already fixed the `pi` SSH alias.
- `OFFLINE ...`: say in one line that the Pi isn't reachable and go to step 4. Don't troubleshoot unless asked.

Don't use ping or `raspberrypi.local` yourself: the local DNS hijacks `.local` and pings miss the Pi.

## 2. Ask where to run

If the user hasn't already said ("on the pi" / "locally"), ask, with your question/choice tool if you have one: the **Raspberry** (best for servers and bots that should stay up) or **this PC** (best for quick debugging with hot reload, heavy builds, GPU, Windows-only software).

## 3. Run on the Pi

Projects live in `C:\Users\kamal\pi-apps\<name>\`; a project elsewhere works too (pass its path). It needs a `compose.yaml`; write a minimal one if missing:

- **arm64** images only (official `python`, `node`, `nginx`, `postgres`, `redis`… are fine); prefer `-alpine`/`-slim`, the Pi has a slow SD card.
- `restart: unless-stopped`, so it survives crashes and reboots.
- Publish `"<port>:<port>"` and make the app listen on `0.0.0.0`, not `127.0.0.1`. Check taken ports first with `pi.py ps`.
- Secrets go in a `.env` next to it (`env_file: .env`). Ask the user for tokens; never invent them.
- Install dependencies inside the image (`RUN pip install -r requirements.txt`, `RUN npm ci`): `node_modules`, `.venv`, `.git` are not copied.

Then `pi.py deploy <name-or-path>`. The first build can take minutes (image pull, deps). Verify for real, not just `Started`:

- Web/API: `curl.exe -sS -m 10 http://<ip>:<port>/` and read the response.
- Bot/job: `pi.py logs <name>`: look for the ready line and no tracebacks.
- Broken: read the logs, fix locally, deploy again.

Finish with the link `http://<ip>:<port>` (or what the logs show) and remind the user that it works only on the same Wi-Fi, and that `pi.py logs <name>`, `pi.py stop <name>` and `pi.py ps` are there for later.

## 4. Run locally

Run it the normal way on this PC, long-running servers in a background terminal. Verify with `curl.exe` the same way, give the `http://localhost:<port>` link and say how to stop it.
