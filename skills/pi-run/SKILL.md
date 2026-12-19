---
name: pi-run
description: Run and test the user's websites, web apps, APIs, bots, servers and demos on their Raspberry Pi (Docker, reached as `ssh pi`) instead of this computer, when the Pi is online. Use this whenever the user asks to try, test, run, launch, start, serve, host or "show me" something that runs as a process — a site, server, backend, API, bot (Discord/Telegram), scraper, scheduled job, database or demo — even if they don't mention the Pi. Checks whether the Pi is reachable, asks the user where to run it, deploys there with Docker Compose, or falls back to running locally. Not for unit tests, linting, or one-shot scripts that just print a result.
---

# Run on the Raspberry Pi (or locally)

The user has a Raspberry Pi (64-bit OS with Docker + Compose) on the same network as this computer. Things that *run* (servers, bots, demos) should run there when it's on, so this computer stays free, but ask first. A desktop or laptop is usually faster; the Pi is useful because it's always on, low-power and isolated, so don't promise speed.

Reply in the user's language, in plain words. Every command below uses one script in this skill's folder:

```
python3 -I <SKILL_DIR>/scripts/pi.py <command>
```

`<SKILL_DIR>` is the folder that contains this SKILL.md. Use `python` instead of `python3` if that's what exists (usual on Windows).

## 1. Check the Pi

`pi.py check`

- `ONLINE <ip>`: reachable and Docker works. If the IP changed, the script has already fixed the SSH alias.
- `OFFLINE ...`: say in one line that the Pi isn't reachable and go to step 4. Don't troubleshoot unless asked.
- `UPDATED pi-run <old> -> <new>` or `UPDATE AVAILABLE ...` (at most once a day): mention it to the user in one line, then carry on.

Don't ping or resolve `raspberrypi.local` yourself: some DNS setups hijack `.local` and pings often miss the Pi. The script asks mDNS directly.

## 2. Ask where to run

If the user hasn't already said ("on the pi" / "locally"), ask, with your question/choice tool if you have one: the **Raspberry Pi** (best for servers and bots that should stay up) or **this computer** (best for quick debugging with hot reload, heavy builds, GPU, OS-specific software).

## 3. Run on the Pi

Projects live in `~/pi-apps/<name>/` (or `$PI_RUN_APPS`); a project anywhere else works too (pass its path). It needs a `compose.yaml`; write a minimal one if missing:

- **arm64** images only (official `python`, `node`, `nginx`, `postgres`, `redis`… are fine); prefer `-alpine`/`-slim`, the Pi has a slow SD card.
- `restart: unless-stopped`, so it survives crashes and reboots.
- Publish `"<port>:<port>"` and make the app listen on `0.0.0.0`, not `127.0.0.1`. Check taken ports first with `pi.py ps`.
- Secrets go in a `.env` next to it (`env_file: .env`). Ask the user for tokens; never invent them.
- Install dependencies inside the image (`RUN pip install -r requirements.txt`, `RUN npm ci`): `node_modules`, `.venv`, `.git` are not copied.

Then `pi.py deploy <name-or-path>`. The first build can take minutes (image pull, deps). Verify for real, not just `Started`:

- Web/API: `curl -sS -m 10 http://<ip>:<port>/` (`curl.exe` in Windows PowerShell) and read the response.
- Bot/job: `pi.py logs <name>`: look for the ready line and no tracebacks.
- Broken: read the logs, fix locally, deploy again.

Finish with the link `http://<ip>:<port>` (or what the logs show) and remind the user that it works only on the same network, and that `pi.py logs <name>`, `pi.py stop <name>` and `pi.py ps` are there for later.

## 4. Run locally

Run it the normal way on this computer, long-running servers in a background terminal. Verify with curl the same way, give the `http://localhost:<port>` link and say how to stop it.
