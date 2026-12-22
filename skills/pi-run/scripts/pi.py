"""Raspberry Pi helper for the pi-run skill (Python stdlib only).

  pi.py check            ONLINE <ip> | OFFLINE <reason>; finds the Pi via mDNS and fixes ~/.ssh/config if its IP changed
  pi.py deploy <dir> [--name <name>]
                         sync <dir> (or ~/pi-apps/<dir>) to ~/apps/<name> on the Pi, then docker compose up -d --build;
                         <name> defaults to the folder name in lowercase
  pi.py status <name>    state, restarts and URLs of the app's containers
  pi.py logs <name> [n]  last n log lines (default 50)
  pi.py stop <name>      docker compose down
  pi.py rm <name> [--volumes]
                         docker compose down (and delete its volumes), then delete ~/apps/<name>
  pi.py exec <name> <service> -- <cmd...>
                         run a command in a running container
  pi.py ps               running PiRun apps and their ports
  pi.py selftest
  --host <alias>         any command: use this ssh alias instead of PI_RUN_HOST

Settings (environment variables):
  PI_RUN_HOST       ssh alias of the Pi in ~/.ssh/config     (default: pi)
  PI_RUN_MDNS       mDNS name the Pi announces               (default: raspberrypi.local)
  PI_RUN_APPS       local folder that holds your projects    (default: ~/pi-apps)
  PI_RUN_NO_UPDATE  set to 1 to turn off the daily auto-update of npm installs
"""
import base64, hashlib, io, json, os, pathlib, re, shlex, shutil, socket, struct, subprocess, sys, tarfile, tempfile, threading, time, urllib.request

HOST = os.environ.get('PI_RUN_HOST', 'pi')
MDNS_NAME = os.environ.get('PI_RUN_MDNS', 'raspberrypi.local')  # some DNS filters hijack .local, so we ask mDNS directly
APPS = pathlib.Path(os.environ.get('PI_RUN_APPS', '~/pi-apps')).expanduser()
SSH_CONFIG = pathlib.Path.home() / '.ssh' / 'config'
SKIP = {'node_modules', '.venv', 'venv', '__pycache__', '.git', 'target', '.next', '.nuxt', '.cache', '.pytest_cache',
        '.mypy_cache', '.ruff_cache', '.tox', '.gradle', '.idea', '.DS_Store'}  # host-built, caches or useless on the Pi
COMPOSE = ('compose.yaml', 'compose.yml', 'docker-compose.yml', 'docker-compose.yaml')
SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = 'pi-run-skill'
UPDATE_EVERY = 24 * 3600  # seconds between registry checks


def ssh_argv(cmd):
    # PI_RUN_SSH replaces "ssh <host>" for tests only, e.g. PI_RUN_SSH="wsl -e bash -c" runs the Pi side in WSL
    pre = os.environ.get('PI_RUN_SSH')
    return (shlex.split(pre) if pre else ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', HOST]) + [cmd]


def ssh(cmd, **kw):
    return subprocess.run(ssh_argv(cmd), **kw)


def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


# ---- check -----------------------------------------------------------------

PROBE = ('docker info --format x >/dev/null || exit 1; docker compose version >/dev/null 2>&1 || '
         '{ echo "Docker Compose v2 is missing on the Pi (docker compose version failed): '
         'install docker-compose-plugin" >&2; exit 1; }')


def probe():
    """'' if ssh, Docker and Compose v2 work on the Pi, else why not (last line of the error)."""
    try:
        r = ssh(PROBE, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return 'ssh timed out'
    return '' if r.returncode == 0 else (r.stderr.strip().splitlines() or [f'ssh exit code {r.returncode}'])[-1]


def address():
    """The address ssh uses for HOST now: its resolved `hostname` (follows Include, Match, defaults)."""
    try:
        out = subprocess.run(['ssh', '-G', HOST], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return HOST
    m = re.search(r'^hostname (\S+)', out, re.M)
    return m.group(1) if m else HOST


def host_re(host):
    """The HostName of `Host <host>` in an ssh config, without crossing into the next Host/Match block (group 2)."""
    return re.compile(
        rf'(^[ \t]*Host(?:[ \t]*=[ \t]*|[ \t]+)(?:\S+[ \t]+)*{re.escape(host)}(?:[ \t]+\S+)*[ \t]*\n'  # Host line naming it
        r'(?:(?![ \t]*(?:Host|Match)\b).*\n)*?'  # other lines of the same block
        r'[ \t]*HostName(?:[ \t]*=[ \t]*|[ \t]+))(\S+)', re.M | re.I)


def skip_name(buf, i):
    while buf[i]:
        if buf[i] & 0xC0 == 0xC0:
            return i + 2  # a compression pointer ends the name
        i += buf[i] + 1
    return i + 1


def parse_a(buf):
    """First A record in a DNS/mDNS response, or None."""
    qd, an, ns, ar = struct.unpack('>4H', buf[4:12])
    i = 12
    for _ in range(qd):
        i = skip_name(buf, i) + 4
    for _ in range(an + ns + ar):
        i = skip_name(buf, i)
        typ, _, _, ln = struct.unpack('>HHIH', buf[i:i + 10])
        i += 10
        if typ == 1 and ln == 4:
            return socket.inet_ntoa(buf[i:i + 4])
        i += ln
    return None


def mdns_lookup():
    q = (struct.pack('>6H', 0, 0, 1, 0, 0, 0)
         + b''.join(bytes([len(p)]) + p.encode() for p in MDNS_NAME.split('.')) + b'\0'
         + struct.pack('>HH', 1, 0x8001))  # type A, class IN with unicast-response bit
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(('8.8.8.8', 80))  # sends nothing; just selects the LAN interface
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(probe.getsockname()[0]))
        s.settimeout(3)
        s.sendto(q, ('224.0.0.251', 5353))
        while True:
            ip = parse_a(s.recvfrom(2048)[0])
            if ip:
                return ip
    except (OSError, struct.error, IndexError):  # socket.timeout and "no network" are OSErrors
        return None


def newer(latest, current):
    """True if version string `latest` is a higher x.y.z than `current` (pre-releases never count)."""
    parse = lambda v: tuple(map(int, v.split('.'))) if re.fullmatch(r'\d+\.\d+\.\d+', v) else None
    a, b = parse(latest), parse(current)
    return bool(a and b and a > b)


def maybe_update():
    """Once a day, update an npm install of the skill to the latest version on npm, in about 20 s at most."""
    marker = SKILL_DIR / '.npm-install'  # written by `npx pi-run-skill install`; links and zip installs have none
    stamp = SKILL_DIR / '.last-update-check'
    if os.environ.get('PI_RUN_NO_UPDATE') or not marker.exists():
        return
    if stamp.exists() and time.time() - stamp.stat().st_mtime < UPDATE_EVERY:
        return
    stamp.touch()
    npx = shutil.which('npx')
    if not npx:
        return
    deadline = time.time() + 20
    try:
        with urllib.request.urlopen(f'https://registry.npmjs.org/{PACKAGE}/latest', timeout=5) as r:
            latest = json.load(r)['version']
    except (OSError, ValueError, KeyError):
        return  # offline: try again tomorrow
    current = marker.read_text().strip()
    if not newer(latest, current):
        return
    try:  # no pipes: on Windows, waiting for a killed npx's pipes would hang on its node child
        ok = subprocess.run([npx, '-y', f'{PACKAGE}@{latest}', 'update'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=max(1, deadline - time.time())).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    try:
        stamp.touch()  # the update replaces the skill folder, stamp included
    except OSError:
        pass
    print(f'UPDATED pi-run {current} -> {latest}' if ok else f'UPDATE AVAILABLE pi-run {latest}: run "npx {PACKAGE} update"')


def check():
    """Print ONLINE <address> or OFFLINE <reason>; True if online."""
    why, old = probe(), address()
    if not why:
        print('ONLINE', old)
        return True
    ip = mdns_lookup()
    if not ip:
        print(f'OFFLINE {why} (and no mDNS reply for {MDNS_NAME})')
        return False
    if ip == old:
        print(f'OFFLINE {why} (mDNS finds the Pi at the same address)')
        return False
    text = SSH_CONFIG.read_text() if SSH_CONFIG.exists() else ''
    text, found = host_re(HOST).subn(lambda m: m.group(1) + ip, text, count=1)
    if not found:
        print(f'OFFLINE {why} (mDNS finds the Pi at {ip}, but {SSH_CONFIG} has no "Host {HOST}" block with a HostName to fix)')
        return False
    SSH_CONFIG.write_text(text)
    why = probe()
    print(f'OFFLINE {why} (ssh config updated to the mDNS address {ip})' if why else f'ONLINE {ip} (ssh config updated)')
    return not why


# ---- deploy / manage -------------------------------------------------------

def app_name(name):
    """Folder and Compose project name: lowercase ASCII letters, digits, - and _."""
    slug = re.sub(r'[^a-z0-9_-]+', '-', name.lower()).strip('-_')
    if not slug:
        die(f'cannot make an app name from {name!r}: pass --name <name>')
    return slug


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def scan(src):
    """{posix path relative to src: sha256} of the files deploy sends."""
    files = {}
    for root, dirs, names in os.walk(src):  # shortcut: symlinked folders are not followed; follow them if a project needs it
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            full = os.path.join(root, n)
            if n not in SKIP and not n.startswith('.pi-run-') and os.path.isfile(full):
                rel = os.path.relpath(full, src).replace(os.sep, '/')
                files[rel] = sha256(full)
                if n.endswith('.sh') and b'\r\n' in pathlib.Path(full).read_bytes():
                    print(f'WARNING {rel} has Windows (CRLF) line endings: on the Pi it fails with "bad interpreter"; save it with LF')
    return files


def exec_mode(path, head):
    """Unix mode for a file sent from Windows, which has no exec bit: scripts get 0o755."""
    return 0o755 if path.endswith('.sh') or head == b'#!' else 0o644


def plan(local, manifest, remote):
    """Decide a sync from {path: sha256} maps: this computer, the last deploy, the Pi now.

    Returns (send, delete, skipped, new manifest). A file on the Pi is replaced or deleted
    only if it is still what the last deploy sent, so data the app wrote is never lost."""
    send, delete, skipped, new = [], [], [], {}
    for p, h in local.items():
        r = remote.get(p)
        if r != h and r is not None and r != manifest.get(p):
            skipped.append(p)  # changed on the Pi (or there before PiRun managed it)
            continue
        if r != h:
            send.append(p)
        new[p] = h
    for p, h in manifest.items():
        if p not in local and p in remote:
            (delete if remote[p] == h else skipped).append(p)
    return send, delete, skipped, new


# Runs on the Pi with its python3. `state` prints the source folder, the last manifest and the current hashes
# of the given paths; `sync` reads a tar (a .pi-run-plan JSON first, then files), deletes, writes, saves the manifest.
REMOTE = r'''
import hashlib, json, os, shutil, sys, tarfile
mode, app = sys.argv[2], os.path.expanduser('~/apps/' + sys.argv[3])
MANIFEST, SRC = os.path.join(app, '.pi-run-manifest'), os.path.join(app, '.pi-run-src')

def digest(p):
    h = hashlib.sha256()
    try:
        with open(os.path.join(app, p), 'rb') as f:
            for block in iter(lambda: f.read(1 << 20), b''):
                h.update(block)
    except OSError:  # missing, a folder or unreadable
        return None
    return h.hexdigest()

def safe(p):
    return p and not p.startswith('/') and '..' not in p.split('/')

old = {}
if os.path.exists(MANIFEST):
    with open(MANIFEST) as f:
        old = json.load(f)
if mode == 'state':
    hashes = {}
    for p in set(json.load(sys.stdin)) | set(old):
        h = digest(p)
        if h:
            hashes[p] = h
    src = None
    if os.path.exists(SRC):
        with open(SRC) as f:
            src = f.read()
    json.dump({'src': src, 'manifest': old, 'remote': hashes}, sys.stdout)
    sys.exit()

def failed(p, e):
    why = 'no permission: a container may have created that folder as root' if isinstance(e, PermissionError) else e
    print('SKIPPED %s (cannot write on the Pi: %s)' % (p, why))
    new.pop(p, None)
    if p in old:
        new[p] = old[p]

os.makedirs(app, exist_ok=True)
with tarfile.open(fileobj=sys.stdin.buffer, mode='r|') as t:
    for m in t:
        if m.name == '.pi-run-plan':  # always the first member
            plan = json.load(t.extractfile(m))
            new = plan['manifest']
            if not os.path.exists(SRC):
                with open(SRC, 'w') as f:
                    f.write(plan['src'])
            for p in plan['delete']:
                if not safe(p) or digest(p) != old.get(p):
                    continue  # changed since the plan was made: keep it
                try:
                    os.remove(os.path.join(app, p))
                except OSError as e:
                    failed(p, e)
                    continue
                d = os.path.dirname(p)
                while d:  # drop folders the delete left empty
                    try:
                        os.rmdir(os.path.join(app, d))
                    except OSError:
                        break
                    d = os.path.dirname(d)
        elif m.isfile() and safe(m.name):
            dest = os.path.join(app, m.name)
            tmp = dest + '.pi-run-tmp'
            try:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(tmp, 'wb') as f:
                    shutil.copyfileobj(t.extractfile(m), f)
                os.chmod(tmp, m.mode & 0o777)
                os.replace(tmp, dest)  # atomic, so a running app never reads half a file
            except OSError as e:
                if os.path.exists(tmp):
                    os.remove(tmp)
                failed(m.name, e)
with open(MANIFEST + '.pi-run-tmp', 'w') as f:
    json.dump(new, f)
os.replace(MANIFEST + '.pi-run-tmp', MANIFEST)
'''


def remote_py(mode, name):
    """Shell command that runs REMOTE on the Pi; base64 keeps it clear of shell quoting."""
    code = base64.b64encode(REMOTE.encode()).decode()
    return f"python3 -c 'import base64,sys; exec(base64.b64decode(sys.argv[1]))' {code} {mode} {name}"


def sync(src, name):
    """Send what changed in src to ~/apps/<name>; returns True if any file on the Pi changed."""
    local = scan(src)
    r = ssh(remote_py('state', name), input=json.dumps(list(local)), capture_output=True, text=True)
    if r.returncode:
        die(f'cannot read ~/apps/{name} on the Pi: {(r.stderr.strip().splitlines() or ["ssh failed"])[-1]}')
    state = json.loads(r.stdout)
    if state['src'] and os.path.normcase(state['src']) != os.path.normcase(str(src)):
        die(f'{name} belongs to {state["src"]}; pass --name')
    send, delete, skipped, new = plan(local, state['manifest'], state['remote'])
    for p in skipped:
        print(f'SKIPPED {p} (changed on the Pi)')
    print(f'SYNC {len(send)} to send, {len(delete)} to delete, {len(local) - len(send) - len(skipped)} unchanged', flush=True)
    if not send and not delete and new == state['manifest'] and state['src']:
        return False
    proc = subprocess.Popen(ssh_argv(remote_py('sync', name)), stdin=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=proc.stdin, mode='w|') as t:  # streamed: big files never sit in memory
            body = json.dumps({'manifest': new, 'delete': delete, 'src': str(src)}).encode()
            ti = tarfile.TarInfo('.pi-run-plan')
            ti.size = len(body)
            t.addfile(ti, io.BytesIO(body))
            for p in send:
                with open(src / p, 'rb') as f:
                    ti = tarfile.TarInfo(p)
                    st = os.fstat(f.fileno())
                    ti.size = st.st_size
                    ti.mode = exec_mode(p, f.read(2)) if os.name == 'nt' else st.st_mode & 0o777
                    f.seek(0)
                    t.addfile(ti, f)
        proc.stdin.close()
    except OSError:
        pass  # the Pi side stopped reading; its exit code below says why
    if proc.wait():
        die(f'sync to ~/apps/{name} failed')
    return True


def deploy(arg, name=None):
    src = pathlib.Path(arg)
    src = (src if src.is_dir() else APPS / arg).resolve()
    if not src.is_dir():
        die(f'{src} not found')
    if not any((src / f).exists() for f in COMPOSE):
        die(f'no compose.yaml in {src}')
    name = app_name(name or src.name)
    # Compose recreates a container when its config or image changes, but not when only a bind-mounted
    # file changed, so --force-recreate is added only when the sync changed files.
    recreate = ' --force-recreate' if sync(src, name) else ''
    rc = ssh(f'cd ~/apps/{name} && docker compose up -d --build{recreate} --remove-orphans && docker compose ps').returncode
    sys.exit(rc or (0 if wait_urls(name) else 1))


def containers(name):
    """`docker inspect` of the app's containers, running or not."""
    r = ssh(f'cd ~/apps/{name} && docker compose ps -aq | xargs -r docker inspect', capture_output=True, text=True)
    return json.loads(r.stdout or '[]') if r.returncode == 0 else []


def ports(cs):
    """Published TCP ports of inspected containers that the LAN can reach."""
    found = set()
    for c in cs:
        for key, binds in (c['NetworkSettings']['Ports'] or {}).items():
            if key.endswith('/tcp'):
                found |= {int(b['HostPort']) for b in binds or [] if b['HostIp'] not in ('127.0.0.1', '::1')}
    return sorted(found)


def answers(host, port):
    """True if an app serves host:port. Docker's proxy accepts even while the app is down, then hangs up at once."""
    try:
        s = socket.create_connection((host, port), timeout=2)
    except OSError:
        return False
    with s:
        s.settimeout(1)
        try:
            return s.recv(1) != b''  # a banner: something is there
        except socket.timeout:
            return True  # connected and waiting for a request: a server
        except OSError:
            return False


def status(name):
    cs = containers(name)
    if not cs:
        die(f'{name} has no containers on the Pi')
    for c in cs:
        service = c['Config']['Labels'].get('com.docker.compose.service', c['Name'].lstrip('/'))
        print(f"{service} {c['State']['Status']} restarts={c['RestartCount']}")
    host = address()
    for p in ports(cs):
        print(f'URL http://{host}:{p}')


def ps():
    """Containers of PiRun apps (projects in ~/apps), then the ports other containers hold."""
    fmt = ('{{.Label "com.docker.compose.project.working_dir"}}\t{{.Label "com.docker.compose.project"}}'
           '\t{{.Names}}\t{{.Status}}\t{{.Ports}}')
    r = ssh(f"echo $HOME; docker ps --format '{fmt}'", capture_output=True, text=True)
    if r.returncode:
        die(r.stderr.strip() or 'ssh failed')
    home, *lines = r.stdout.splitlines()
    print('APP\tCONTAINER\tSTATUS\tPORTS')
    other = set()
    for line in lines:
        workdir, app, rest = line.split('\t', 2)
        if workdir.startswith(home + '/apps/'):
            print(f'{app}\t{rest}')
        else:
            other |= set(re.findall(r':(\d+)->', rest))
    if other:
        print('ports used by other containers:', ', '.join(sorted(other, key=int)))


def wait_urls(name):
    """Wait up to 60 s for each published port to answer from this computer; print URL lines. False if one never did."""
    host, todo = address(), ports(containers(name))
    if not todo:
        print(f'NO PORTS published (fine for bots and jobs): check pi.py logs {name}')
    deadline = time.time() + 60
    while todo and time.time() < deadline:
        for p in [p for p in todo if answers(host, p)]:
            print(f'URL http://{host}:{p}', flush=True)
            todo.remove(p)
        if todo:
            time.sleep(2)
    for p in todo:
        print(f'NO ANSWER on port {p} after 60 s: check pi.py logs {name}')
    return not todo


def selftest():
    # mDNS answer without a question section
    pkt = (struct.pack('>6H', 0, 0x8400, 0, 1, 0, 0) + b'\x01a\x05local\x00'
           + struct.pack('>HHIH', 1, 0x8001, 120, 4) + bytes([10, 0, 0, 7]))
    assert parse_a(pkt) == '10.0.0.7'
    # with a question section and a compressed answer name
    pkt = (struct.pack('>6H', 0, 0x8400, 1, 1, 0, 0) + b'\x01a\x05local\x00' + struct.pack('>HH', 1, 1)
           + b'\xc0\x0c' + struct.pack('>HHIH', 1, 1, 120, 4) + bytes([192, 168, 1, 5]))
    assert parse_a(pkt) == '192.168.1.5'
    # the ssh config rewrite touches only the HostName of the pi block
    fix = lambda cfg: host_re('pi').sub(lambda m: m.group(1) + '10.0.0.9', cfg, count=1)
    cfg = 'Host other\n  HostName 10.0.0.1\n\nHost pi\n  HostName 10.0.0.1\n  User pi\n'
    assert fix(cfg) == cfg.replace('pi\n  HostName 10.0.0.1', 'pi\n  HostName 10.0.0.9')
    for cfg in ['host pi other\n    hostname=10.0.0.1\n', 'Host=pi\n\t# lan\n\tHostName  10.0.0.1', ' Host other pi\n HOSTNAME 10.0.0.1\n']:
        assert fix(cfg) == cfg.replace('10.0.0.1', '10.0.0.9'), cfg
    for cfg in ['Host pi\n User pi\n\nHost nas\n HostName 10.0.0.2\n', 'Host pi\n User u\nMatch host x\n HostName 10.0.0.2\n',
                'Host pie\n HostName 10.0.0.2\n', 'Host raspi\n HostName 10.0.0.2\n', 'Host pi\n HostKeyAlias 10.0.0.2\n']:
        assert fix(cfg) == cfg, cfg
    # scan skips excluded folders at any depth and excluded files
    with tempfile.TemporaryDirectory() as d:
        for p in ['app.py', 'node_modules/x', 'web/.venv/y', 'src/a.py', 'src/.DS_Store', 'target/b', '.pi-run-src']:
            os.makedirs(os.path.dirname(os.path.join(d, p)), exist_ok=True)
            pathlib.Path(d, p).write_text(p)
        assert sorted(scan(d)) == ['app.py', 'src/a.py'], scan(d)
        assert scan(d)['app.py'] == hashlib.sha256(b'app.py').hexdigest()
    c = {'NetworkSettings': {'Ports': {'80/tcp': [{'HostIp': '0.0.0.0', 'HostPort': '8080'}, {'HostIp': '::', 'HostPort': '8080'}],
                                       '53/udp': [{'HostIp': '0.0.0.0', 'HostPort': '53'}], '6379/tcp': None,
                                       '5432/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '5432'}]}}}
    assert ports([c, {'NetworkSettings': {'Ports': {}}}]) == [8080]
    with socket.socket() as srv:  # hanging up at once (docker-proxy, app down) is no answer; waiting for a request is
        srv.bind(('127.0.0.1', 0))
        srv.listen()
        hangup = threading.Thread(target=lambda: srv.accept()[0].close())
        hangup.start()
        assert not answers('127.0.0.1', srv.getsockname()[1])
        hangup.join()
        assert answers('127.0.0.1', srv.getsockname()[1])
    assert exec_mode('run.sh', b'ec') == exec_mode('bin/tool', b'#!') == 0o755 and exec_mode('app.py', b'im') == 0o644
    # sync decisions: L = local now, M = what the last deploy sent, R = on the Pi now
    local = {'same': 'A', 'edited': 'B2', 'new': 'C', 'data.db': 'D1', 'gone-on-pi': 'E', 'legacy': 'F2'}
    manifest = {'same': 'A', 'edited': 'B1', 'data.db': 'D1', 'gone-on-pi': 'E', 'deleted': 'G', 'deleted-but-used': 'H'}
    remote = {'same': 'A', 'edited': 'B1', 'data.db': 'D2', 'legacy': 'F1', 'deleted': 'G', 'deleted-but-used': 'H2'}
    send, delete, skipped, new = plan(local, manifest, remote)
    assert sorted(send) == ['edited', 'gone-on-pi', 'new'], send
    assert delete == ['deleted'], delete
    assert sorted(skipped) == ['data.db', 'deleted-but-used', 'legacy'], skipped
    assert new == {'same': 'A', 'edited': 'B2', 'new': 'C', 'gone-on-pi': 'E'}, new
    assert plan(local, new, dict(new, **{'data.db': 'D2', 'legacy': 'F1'}))[:2] == ([], [])  # redeploy sends nothing
    assert app_name('demo-web') == 'demo-web' and app_name('My Site (v2)') == 'my-site-v2'
    assert app_name('_Café__Bot.') == 'caf-__bot' and app_name('../x') == 'x'
    args = ['a', '--name', 'n', 'b']
    assert option(args, '--name') == 'n' and args == ['a', 'b'] and option(args, '--name') is None
    # version comparison for auto-update
    assert newer('1.10.0', '1.9.3') and newer('2.0.0', '1.99.99')
    assert not newer('1.0.0', '1.0.0') and not newer('1.0.0', '1.1.0')
    assert not newer('1.2.0-beta.1', '1.1.0') and not newer('', '1.0.0')
    print('selftest ok')


def option(args, flag):
    """Remove `flag value` from args and return value (None if flag is absent)."""
    if flag not in args:
        return None
    i = args.index(flag)
    if i + 1 == len(args):
        die(f'{flag} needs a value')
    value = args[i + 1]
    del args[i:i + 2]
    return value


def main():
    global HOST
    args, rest = sys.argv[1:], []
    if '--' in args:  # exec's command is never scanned for options
        args, rest = args[:args.index('--')], args[args.index('--') + 1:]
    HOST = option(args, '--host') or HOST
    name = option(args, '--name')
    cmd, args = (args[0], args[1:]) if args else ('', [])
    if cmd == 'check':
        online = check()
        sys.stdout.flush()  # the result first: the update must never hold it back
        maybe_update()
        sys.exit(0 if online else 1)
    elif cmd == 'deploy' and args:
        deploy(args[0], name)
    elif cmd == 'logs' and args:
        n = int(args[1]) if len(args) > 1 else 50
        sys.exit(ssh(f'cd ~/apps/{app_name(args[0])} && docker compose logs --tail {n}').returncode)
    elif cmd == 'stop' and args:
        sys.exit(ssh(f'cd ~/apps/{app_name(args[0])} && docker compose down').returncode)
    elif cmd == 'status' and args:
        status(app_name(args[0]))
    elif cmd == 'rm' and args:
        n, volumes = app_name(args[0]), ' --volumes' if '--volumes' in args else ''
        sys.exit(ssh(f'[ -d ~/apps/{n} ] || {{ echo "no app {n} on the Pi" >&2; exit 1; }}; cd ~/apps/{n}; '
                     f'docker compose down --remove-orphans{volumes}; cd .. && rm -rf {n} || '
                     f'{{ echo "files a container created as root are left: sudo rm -rf ~/apps/{n}" >&2; exit 1; }}').returncode)
    elif cmd == 'exec' and len(args) == 2 and rest:
        sys.exit(ssh(f'cd ~/apps/{app_name(args[0])} && docker compose exec -T {shlex.quote(args[1])} {shlex.join(rest)}').returncode)
    elif cmd == 'ps':
        ps()
    elif cmd == 'selftest':
        selftest()
    else:
        die(__doc__)


main()
