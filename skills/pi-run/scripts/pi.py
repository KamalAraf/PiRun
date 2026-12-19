"""Raspberry Pi helper for the pi-run skill (Python stdlib only).

  pi.py check            ONLINE <ip> | OFFLINE <reason>; finds the Pi via mDNS and fixes ~/.ssh/config if its IP changed
  pi.py deploy <dir>     copy <dir> (or ~/pi-apps/<dir>) to ~/apps/<name> on the Pi, then docker compose up -d --build
  pi.py logs <name> [n]  last n log lines (default 50)
  pi.py stop <name>      docker compose down
  pi.py ps               running containers and their ports
  pi.py selftest

Settings (environment variables):
  PI_RUN_HOST       ssh alias of the Pi in ~/.ssh/config     (default: pi)
  PI_RUN_MDNS       mDNS name the Pi announces               (default: raspberrypi.local)
  PI_RUN_APPS       local folder that holds your projects    (default: ~/pi-apps)
  PI_RUN_NO_UPDATE  set to 1 to turn off the daily auto-update of npm installs
"""
import io, os, pathlib, re, shutil, socket, struct, subprocess, sys, tarfile, time

HOST = os.environ.get('PI_RUN_HOST', 'pi')
MDNS_NAME = os.environ.get('PI_RUN_MDNS', 'raspberrypi.local')  # some DNS filters hijack .local, so we ask mDNS directly
APPS = pathlib.Path(os.environ.get('PI_RUN_APPS', '~/pi-apps')).expanduser()
SSH_CONFIG = pathlib.Path.home() / '.ssh' / 'config'
SKIP = {'node_modules', '.venv', 'venv', '__pycache__', '.git'}  # host-built or useless on the ARM Pi
COMPOSE = ('compose.yaml', 'compose.yml', 'docker-compose.yml', 'docker-compose.yaml')
HOST_RE = re.compile(rf'(^Host {re.escape(HOST)}\s*$.*?^\s*HostName\s+)(\S+)', re.M | re.S)
SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
PACKAGE = 'pi-run-skill'
UPDATE_EVERY = 24 * 3600  # seconds between registry checks


def ssh(cmd, **kw):
    return subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', HOST, cmd], **kw)


def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


# ---- check -----------------------------------------------------------------

def pi_ok():
    try:
        r = ssh('docker info --format x >/dev/null && echo ok', capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0 and 'ok' in r.stdout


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
    """Once a day, update an npm install of the skill to the latest version on npm."""
    marker = SKILL_DIR / '.npm-install'  # written by `npx pi-run-skill install`; links and zip installs have none
    stamp = SKILL_DIR / '.last-update-check'
    if os.environ.get('PI_RUN_NO_UPDATE') or not marker.exists():
        return
    if stamp.exists() and time.time() - stamp.stat().st_mtime < UPDATE_EVERY:
        return
    stamp.touch()
    npm, npx = shutil.which('npm'), shutil.which('npx')
    if not (npm and npx):
        return
    try:
        latest = subprocess.run([npm, 'view', PACKAGE, 'version'], capture_output=True, text=True, timeout=15).stdout.strip()
        current = marker.read_text().strip()
        if not newer(latest, current):
            return
        ok = subprocess.run([npx, '-y', f'{PACKAGE}@{latest}', 'update'], capture_output=True, text=True, timeout=180).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return  # offline or npm broken: try again tomorrow
    print(f'UPDATED pi-run {current} -> {latest}' if ok else f'UPDATE AVAILABLE pi-run {latest}: run "npx {PACKAGE} update"')


def check():
    maybe_update()
    text = SSH_CONFIG.read_text() if SSH_CONFIG.exists() else ''
    m = HOST_RE.search(text)
    if not m:
        die(f'OFFLINE no "Host {HOST}" block with a HostName in {SSH_CONFIG}')
    old = m.group(2)
    if pi_ok():
        print('ONLINE', old)
        return
    ip = mdns_lookup()
    if not ip:
        print('OFFLINE no ssh and no mDNS reply for', MDNS_NAME)
        sys.exit(1)
    if ip != old:
        SSH_CONFIG.write_text(HOST_RE.sub(lambda m: m.group(1) + ip, text, count=1))
    if pi_ok():
        print('ONLINE', ip, '(ssh config updated)' if ip != old else '')
        return
    print('OFFLINE found', ip, 'via mDNS but ssh/docker failed')
    sys.exit(1)


# ---- deploy / manage -------------------------------------------------------

def app_name(name):
    if not re.fullmatch(r'[\w-]+', name):
        die(f'app name must be letters, digits, - or _ (got {name!r})')
    return name


def skip(ti):
    return None if SKIP & set(pathlib.PurePosixPath(ti.name).parts) else ti


def pack(src):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w') as t:
        t.add(src, arcname='.', filter=skip)
    return buf.getvalue()


def deploy(arg):
    src = pathlib.Path(arg)
    src = (src if src.is_dir() else APPS / arg).resolve()
    if not src.is_dir():
        die(f'{src} not found')
    if not any((src / f).exists() for f in COMPOSE):
        die(f'no compose.yaml in {src}')
    name = app_name(src.name)
    # shortcut: extracts over the old copy (keeps data files, but files deleted locally stay on the Pi); add rsync if that matters.
    remote = (f'set -e; mkdir -p ~/apps/{name}; tar -xf - -C ~/apps/{name}; cd ~/apps/{name}; '
              # --force-recreate: apps that mount their code (no image change) must restart to pick up edits
              'docker compose up -d --build --force-recreate --remove-orphans; docker compose ps')
    sys.exit(ssh(remote, input=pack(src)).returncode)


def selftest():
    # mDNS answer without a question section
    pkt = (struct.pack('>6H', 0, 0x8400, 0, 1, 0, 0) + b'\x01a\x05local\x00'
           + struct.pack('>HHIH', 1, 0x8001, 120, 4) + bytes([10, 0, 0, 7]))
    assert parse_a(pkt) == '10.0.0.7'
    # with a question section and a compressed answer name
    pkt = (struct.pack('>6H', 0, 0x8400, 1, 1, 0, 0) + b'\x01a\x05local\x00' + struct.pack('>HH', 1, 1)
           + b'\xc0\x0c' + struct.pack('>HHIH', 1, 1, 120, 4) + bytes([192, 168, 1, 5]))
    assert parse_a(pkt) == '192.168.1.5'
    # the ssh config rewrite touches only the pi block
    cfg = 'Host other\n  HostName 10.0.0.1\n\nHost pi\n  HostName 10.0.0.1\n  User pi\n'
    want = 'Host other\n  HostName 10.0.0.1\n\nHost pi\n  HostName 10.0.0.9\n  User pi\n'
    assert HOST_RE.sub(lambda m: m.group(1) + '10.0.0.9', cfg, count=1) == want
    # the tar filter drops excluded folders at any depth
    names = [n for n in ['.', './app.py', './node_modules/x', './web/.venv/y', './src/a.py'] if skip(tarfile.TarInfo(n))]
    assert names == ['.', './app.py', './src/a.py'], names
    assert app_name('demo-web') == 'demo-web'
    # version comparison for auto-update
    assert newer('1.10.0', '1.9.3') and newer('2.0.0', '1.99.99')
    assert not newer('1.0.0', '1.0.0') and not newer('1.0.0', '1.1.0')
    assert not newer('1.2.0-beta.1', '1.1.0') and not newer('', '1.0.0')
    print('selftest ok')


def main():
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ('', [])
    if cmd == 'check':
        check()
    elif cmd == 'deploy' and args:
        deploy(args[0])
    elif cmd == 'logs' and args:
        n = int(args[1]) if len(args) > 1 else 50
        sys.exit(ssh(f'cd ~/apps/{app_name(args[0])} && docker compose logs --tail {n}').returncode)
    elif cmd == 'stop' and args:
        sys.exit(ssh(f'cd ~/apps/{app_name(args[0])} && docker compose down').returncode)
    elif cmd == 'ps':
        sys.exit(ssh("docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'").returncode)
    elif cmd == 'selftest':
        selftest()
    else:
        die(__doc__)


main()
