#!/usr/bin/env node
// pi-run-skill: installs the pi-run agent skill into Claude Code, GitHub Copilot and OpenCode.
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const SRC = path.join(__dirname, '..', 'skills', 'pi-run');
const { version: VERSION } = require('../package.json');
// Written into npm copies only: pi.py reads it to auto-update (links and zip installs have none, so they never auto-update).
const MARKER = '.npm-install';
const HOME = os.homedir();
const AGENTS = {
  claude: { label: 'Claude Code', home: path.join(HOME, '.claude') },
  copilot: { label: 'GitHub Copilot', home: path.join(HOME, '.copilot') },
  opencode: { label: 'OpenCode', home: path.join(HOME, '.config', 'opencode') },
};
// Shared personal skills folder that Copilot and OpenCode also read; used when no agent is detected.
const FALLBACK = path.join(HOME, '.agents', 'skills');

const HELP = `pi-run-skill: run and test your apps on a Raspberry Pi from your AI coding assistant

Usage:
  npx pi-run-skill install [--claude] [--copilot] [--opencode] [--link]
  npx pi-run-skill update
  npx pi-run-skill uninstall

install    copies the skill into every detected assistant (or only the ones you name)
--link     link to this package's folder instead of copying (for developing the skill)
update     replaces existing copies with this version (the skill also does this daily by itself)
uninstall  removes the skill from every assistant

Docs: https://github.com/KamalAraf/PiRun`;

/** A Python 3 command that works here as [program, ...args], e.g. ["python3"] or ["py", "-3"] (Windows launcher). */
function findPython() {
  for (const cmd of [['python3'], ['python'], ['py', '-3']]) {
    const r = spawnSync(cmd[0], [...cmd.slice(1), '--version'], { encoding: 'utf8' });
    if (r.status === 0 && /Python 3/.test(r.stdout + r.stderr)) return cmd;
  }
  return null;
}

/** SKILL.md with the generic script command replaced by the exact one for this machine. */
function render(skillMd, skillDir, python) {
  let script = path.join(skillDir, 'scripts', 'pi.py').split(path.sep).join('/');
  if (/\s/.test(script)) script = `"${script}"`;
  return skillMd
    .replace('python3 -I <SKILL_DIR>/scripts/pi.py', `${python.join(' ')} -I ${script}`)
    .replace(/^`<SKILL_DIR>` is the folder.*\n\n?/m, '');
}

/** True if dir holds a pi-run skill (ours to replace or remove). */
function isOurs(dir) {
  try {
    return /^name: pi-run\s*$/m.test(fs.readFileSync(path.join(dir, 'SKILL.md'), 'utf8'));
  } catch {
    return false;
  }
}

/** Removes an existing pi-run link or copy at dest; refuses to touch anything else. */
function clear(dest) {
  let st;
  try {
    st = fs.lstatSync(dest);
  } catch {
    return; // nothing there
  }
  if (st.isSymbolicLink()) fs.unlinkSync(dest); // also junctions on Windows
  else if (isOurs(dest)) fs.rmSync(dest, { recursive: true, force: true });
  else throw new Error(`${dest} exists and is not a pi-run skill: move it away first`);
}

function installTo(skillsDir, { link = false, python = ['python3'] } = {}) {
  const dest = path.join(skillsDir, 'pi-run');
  fs.mkdirSync(skillsDir, { recursive: true });
  clear(dest);
  if (link) {
    fs.symlinkSync(SRC, dest, 'junction'); // 'junction' needs no admin on Windows; ignored elsewhere
  } else {
    fs.cpSync(SRC, dest, { recursive: true, filter: (p) => path.basename(p) !== '__pycache__' });
    const md = path.join(dest, 'SKILL.md');
    fs.writeFileSync(md, render(fs.readFileSync(md, 'utf8'), dest, python));
    fs.writeFileSync(path.join(dest, MARKER), `${VERSION}\n`);
  }
  return dest;
}

/** Skill folders that hold an npm copy of pi-run (not links): the ones `update` refreshes. */
function npmCopies() {
  return [...Object.values(AGENTS).map((a) => path.join(a.home, 'skills')), FALLBACK].filter((dir) => {
    const dest = path.join(dir, 'pi-run');
    return !isLink(dest) && fs.existsSync(path.join(dest, MARKER)) && isOurs(dest);
  });
}

function uninstallFrom(skillsDir) {
  const dest = path.join(skillsDir, 'pi-run');
  if (!fs.existsSync(dest) && !isLink(dest)) return null;
  clear(dest);
  return dest;
}

function isLink(p) {
  try {
    return fs.lstatSync(p).isSymbolicLink();
  } catch {
    return false;
  }
}

function main(argv) {
  const [cmd, ...flags] = argv;
  const unknown = flags.filter((f) => !['--claude', '--copilot', '--opencode', '--link'].includes(f));
  if (!['install', 'update', 'uninstall'].includes(cmd) || unknown.length) {
    console.log(HELP);
    return cmd === undefined || cmd === 'help' || cmd === '--help' ? 0 : 1;
  }

  if (cmd === 'uninstall') {
    const dirs = [...Object.values(AGENTS).map((a) => path.join(a.home, 'skills')), FALLBACK];
    const removed = dirs.map(uninstallFrom).filter(Boolean);
    removed.forEach((d) => console.log(`removed ${d}`));
    if (!removed.length) console.log('pi-run is not installed');
    return 0;
  }

  const link = flags.includes('--link');
  if (link && __dirname.split(path.sep).includes('_npx')) {
    console.error('--link needs a clone of the repository: npx runs from a cache folder that npm deletes');
    return 1;
  }
  const python = findPython();
  if (!python) {
    console.error('Python 3 is required (python3, python or py -3 on PATH): https://www.python.org/downloads/');
    return 1;
  }
  let targets;
  if (cmd === 'update') {
    targets = npmCopies().map((dir) => [`updated to ${VERSION}`, dir]);
    if (!targets.length) {
      console.log('No npm install of pi-run found: run "npx pi-run-skill install" first');
      return 1;
    }
  } else {
    const named = Object.keys(AGENTS).filter((k) => flags.includes(`--${k}`));
    const chosen = named.length ? named : Object.keys(AGENTS).filter((k) => fs.existsSync(AGENTS[k].home));
    targets = chosen.length
      ? chosen.map((k) => [AGENTS[k].label, path.join(AGENTS[k].home, 'skills')])
      : [['~/.agents (no assistant detected)', FALLBACK]];
  }

  for (const [label, dir] of targets) console.log(`${label}: ${installTo(dir, { link, python })}`);

  const test = spawnSync(python[0], [...python.slice(1), '-I', path.join(SRC, 'scripts', 'pi.py'), 'selftest'], { encoding: 'utf8' });
  if (test.status !== 0) {
    console.error(`pi.py selftest failed:\n${test.stdout}${test.stderr}`);
    return 1;
  }
  if (cmd === 'install') {
    console.log(`\nDone. Next: make sure "ssh pi" logs into your Raspberry Pi with a key (see the README),
then ask your assistant to "test this site" or "run the bot".`);
  }
  return 0;
}

try {
  process.exitCode = main(process.argv.slice(2));
} catch (e) {
  console.error(e.message);
  process.exitCode = 1;
}
