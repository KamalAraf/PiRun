---
name: pi-run
description: Run and test the user's websites, web apps, APIs, bots, servers and demos on their Raspberry Pi (Docker, reached as `ssh pi`) instead of this computer, when the Pi is online. Use this whenever the user asks to try, test, run, launch, start, serve, host or "show me" something that runs as a process — a site, server, backend, API, bot (Discord/Telegram), scraper, scheduled job, database or demo — even if they don't mention the Pi. Checks whether the Pi is reachable, asks the user where to run it, deploys there with Docker Compose, or falls back to running locally. Not for unit tests, linting, one-shot scripts that just print a result, or a hot-reload dev server the user is iterating on (unless they ask for the Pi).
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

- `ONLINE <ip>`: reachable, Docker and Compose work. If the IP changed, the script has already fixed the SSH alias.
- `OFFLINE <reason>`: say in one line that the Pi isn't reachable, and why, then go to step 4. Don't troubleshoot unless asked.
- `UPDATED ...` or `UPDATE AVAILABLE ...`: mention it in one line, then carry on.

Don't ping or resolve `raspberrypi.local` yourself: the script asks mDNS directly.

## 2. Ask where to run

Ask once per project per conversation and reuse the answer; skip it if the user already said ("on the pi" / "locally"). Use your question/choice tool if you have one: the **Raspberry Pi** (best for servers and bots that should stay up) or **this computer** (best for hot reload, heavy builds, GPU, OS-specific software).

## 3. Run on the Pi

Projects live in `~/pi-apps/<name>/` (or `$PI_RUN_APPS`); a project anywhere else works too (pass its path). It needs a `compose.yaml`; write a minimal one if missing:

- **arm64** images only (official `python`, `node`, `nginx`, `postgres`, `redis`… are fine); prefer `-alpine`/`-slim`. `no matching manifest for linux/arm64` means the image has no ARM build: pick another.
- `restart: unless-stopped` for servers and bots; `restart: "no"` for one-shot jobs. A scheduled job is a loop with a sleep inside the container.
- Publish `"<port>:<port>"` and make the app listen on `0.0.0.0`. `pi.py ps` shows taken ports.
- Containers reach each other by service name (`db:5432`), never `localhost`.
- Data that must survive goes in named volumes.
- Secrets go in `.env` (`env_file: .env`, listed in `.gitignore`). Ask the user for tokens; never invent them.
- Install dependencies inside the image (`RUN pip install -r requirements.txt`, `RUN npm ci`): `node_modules`, `.venv`, `.git`, build output and caches are not copied.

Then `pi.py deploy <name-or-path>` (`--name <app>` picks another app name). It sends only changed files; the first build can take minutes. Read its output:

- `URL http://<ip>:<port>`: the port answers from here. No need for a separate curl unless the content matters.
- `NO ANSWER on port ...`, an error, or a bot/job: read `pi.py logs <name>`, fix locally, deploy again.
- `SKIPPED <path> (changed on the Pi)`: the Pi's copy was kept (usually app data, which is right). If the user wants the local one, delete the file with `ssh pi rm ~/apps/<name>/<path>` and deploy again.

Finish with the link and say it works only on the same network. Later: `pi.py status <name>`, `logs <name> [n]`, `stop <name>`, `exec <name> <service> -- <cmd>`, `ps`. After a throwaway test, offer `pi.py rm <name>` (`--volumes` also deletes its named volumes). `--host <alias>` targets another Pi.

## 4. Run locally

Run it the normal way on this computer, long-running servers in a background terminal. Verify with curl, give the `http://localhost:<port>` link and say how to stop it.
