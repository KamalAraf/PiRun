'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const test = require('node:test');
const { render, installTo, uninstallFrom, findPython } = require('../bin/cli.js');

const SKILL = path.join(__dirname, '..', 'skills', 'pi-run');
const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'pi-run-test-'));

test('render puts the exact script command in SKILL.md', () => {
  const md = fs.readFileSync(path.join(SKILL, 'SKILL.md'), 'utf8');
  const out = render(md, path.join('/home/me/.claude/skills', 'pi-run'), 'python3');
  assert.match(out, /python3 -I \/home\/me\/\.claude\/skills\/pi-run\/scripts\/pi\.py <command>/);
  assert.doesNotMatch(out, /<SKILL_DIR>/);
});

test('render quotes paths with spaces', () => {
  const out = render('python3 -I <SKILL_DIR>/scripts/pi.py <command>\n', path.join('/Users/My Name/.copilot/skills', 'pi-run'), 'python');
  assert.equal(out, 'python -I "/Users/My Name/.copilot/skills/pi-run/scripts/pi.py" <command>\n');
});

test('install copies and renders, reinstall replaces, uninstall removes', () => {
  const dir = tmp();
  const dest = installTo(dir, { python: 'python' });
  assert.ok(fs.existsSync(path.join(dest, 'scripts', 'pi.py')));
  assert.doesNotMatch(fs.readFileSync(path.join(dest, 'SKILL.md'), 'utf8'), /<SKILL_DIR>/);
  installTo(dir, { python: 'python' }); // idempotent
  assert.equal(uninstallFrom(dir), dest);
  assert.ok(!fs.existsSync(dest));
  assert.equal(uninstallFrom(dir), null);
});

test('install --link creates a link and uninstall removes only the link', () => {
  const dir = tmp();
  const dest = installTo(dir, { link: true });
  assert.ok(fs.lstatSync(dest).isSymbolicLink());
  uninstallFrom(dir);
  assert.ok(!fs.existsSync(dest));
  assert.ok(fs.existsSync(path.join(SKILL, 'SKILL.md')), 'source must survive');
});

test('install refuses to overwrite a folder that is not pi-run', () => {
  const dir = tmp();
  fs.mkdirSync(path.join(dir, 'pi-run'));
  fs.writeFileSync(path.join(dir, 'pi-run', 'notes.txt'), 'mine');
  assert.throws(() => installTo(dir), /not a pi-run skill/);
  assert.throws(() => uninstallFrom(dir), /not a pi-run skill/);
  assert.ok(fs.existsSync(path.join(dir, 'pi-run', 'notes.txt')));
});

test('pi.py selftest passes', () => {
  const python = findPython();
  assert.ok(python, 'Python 3 must be installed');
  const r = spawnSync(python, ['-I', path.join(SKILL, 'scripts', 'pi.py'), 'selftest'], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stdout + r.stderr);
});
