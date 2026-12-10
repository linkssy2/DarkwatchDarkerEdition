"""Per-install online identity and transactional first-sign-in activation."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets

def pending_digest(runtime):
    path = checked(Path(runtime) / 'online/pending.json', root=runtime)
    return digest(load(path, root=runtime)) if path.exists() else None


def finish_session(runtime, exit_code, deadline_reached, pending_before, require_closed=None):
    # A timeout/crash cannot authorize applying a staged identity. Old requests
    # also remain untouched until setup explicitly stages a new request.
    current = pending_digest(runtime)
    if deadline_reached or exit_code != 0 or current is None or current == pending_before:
        return False
    if require_closed is not None:
        require_closed()
    activate(runtime)
    return True


def checked(path, *, root=None):
    path = Path(path).absolute()
    boundary = Path(root).absolute() if root is not None else None
    if boundary is not None and not path.is_relative_to(boundary):
        raise ValueError("Online path escapes its installation.")
    for p in (path, *path.parents):
        if p.is_symlink() or p.is_junction():
            raise ValueError('Online setup cannot use linked paths.')
        # Wine maps ancestors outside the installation as junctions.
        if p == boundary:
            break
    return path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def owns_disk(state, disk):
    if state['disk_sha256'] == digest(disk):
        return True
    # Retail writes console settings in sector 8 after setup. Account sectors
    # 9..12 and every other byte must still match the originally installed disk.
    return len(disk) == 6656 and state['disk_sha256'] == digest(
        disk[:8*512] + bytes(512) + disk[9*512:])


def valid_account_sectors(disk):
    if len(disk) != 6656:
        return False
    for sector in range(9, 13):
        block = disk[sector*512:(sector+1)*512]
        if block[:4] != bytes.fromhex('68251379') or block[-4:] != bytes.fromhex('000055aa'):
            return False
        total = sum(int.from_bytes(block[i:i+4], 'little') for i in range(0, 512, 4))
        while total >> 32: total = (total & 0xffffffff) + (total >> 32)
        if total != 0xffffffff: return False
    return True


def atomic(path, data, *, root=None):
    checked(path, root=root)
    temporary = path.with_name('.online-' + secrets.token_hex(12))
    try:
        with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def load(path, maximum=32768, *, root=None):
    checked(path, root=root)
    if not path.is_file() or path.stat().st_size > maximum:
        raise ValueError('Invalid online setup file.')
    return path.read_bytes()


def identity(path, *, root=None):
    raw = load(path, 1024, root=root)
    rows = [line.split('=', 1) for line in raw.decode('ascii').splitlines()]
    fields = dict(rows)
    if len(fields) != len(rows):
        raise ValueError('Duplicate online console identity field.')
    if set(fields) != {'serial', 'mac', 'hdd_key', 'online_key'}:
        raise ValueError('Invalid online console identity.')
    if not re.fullmatch(r'[0-9]{12}', fields['serial']) or not re.fullmatch(r'(?:[0-9a-f]{2}:){5}[0-9a-f]{2}', fields['mac']):
        raise ValueError('Invalid online console identity.')
    for key in ('hdd_key', 'online_key'):
        if not re.fullmatch(r'[0-9a-f]{32}', fields[key]) or int(fields[key], 16) == 0:
            raise ValueError('Invalid online console key.')
    if int(fields['mac'][:2], 16) & 1 or int(fields['mac'].replace(':', ''), 16) == 0:
        raise ValueError('Invalid online console address.')
    return fields


def prepare(runtime, env, resume=False):
    for name in ('GUEST_IP', 'ACCOUNT_NAME', 'RESUME'):
        env.pop('DARKWATCH_XBL_' + name, None)
    runtime = checked(runtime, root=runtime)
    directory = checked(runtime / 'online', root=runtime)
    directory.mkdir(mode=0o700, exist_ok=True)
    recover(runtime)
    console = checked(directory / 'console.txt', root=runtime)
    if not console.exists():
        mac = bytearray(secrets.token_bytes(6)); mac[0] = (mac[0] | 2) & 254
        values = dict(serial=''.join(str(secrets.randbelow(10)) for _ in range(12)),
                      mac=':'.join(f'{v:02x}' for v in mac),
                      hdd_key=secrets.token_hex(16), online_key=secrets.token_hex(16))
        # Never adopt or overwrite another installation's console/account profile.
        with open(os.open(console, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
            f.write(''.join(k+'='+v+'\n' for k,v in values.items()).encode('ascii'))
    identity(console, root=runtime)
    env['DARKWATCH_XBL_CONSOLE_FILE'] = str(console)
    env['DARKWATCH_XBL_SETUP_DIR'] = str(directory)
    state_path = checked(directory / 'account.json', root=runtime)
    if state_path.exists():
        state = json.loads(load(state_path, root=runtime))
        disk = load(checked(runtime / 'hdd/Partition0.img', root=runtime), root=runtime)
        # Logon can refresh account records. Loading is read-only; the game
        # authenticates them. Keep the stricter ownership check for replacement.
        if not owns_disk(state, disk) and not (valid_account_sectors(disk) and
                disk[12*512+24:12*512+40].split(b'\0', 1)[0] == state['gamertag'].encode('ascii') and
                disk[9*512+24:9*512+40].split(b'\0', 1)[0] == ('SN.' + identity(console, root=runtime)['serial']).encode('ascii')):
            raise ValueError('Online account data changed; existing data was preserved.')
        guest_ip(state['guest_ip'])
        env['DARKWATCH_XBL_GUEST_IP'] = state['guest_ip']
        env['DARKWATCH_XBL_ACCOUNT_NAME'] = state['gamertag']
        if resume:
            env['DARKWATCH_XBL_RESUME'] = '1'
            env['DARKWATCH_SKIP_STARTUP'] = '1'


def guest_ip(value):
    ip = ipaddress.IPv4Address(value)
    if str(ip) != value or not ipaddress.IPv4Address('192.168.77.2') <= ip <= ipaddress.IPv4Address('192.168.77.254'):
        raise ValueError('Invalid assigned game address.')


def activate(runtime):
    runtime = checked(runtime, root=runtime); directory = checked(runtime / 'online', root=runtime)
    recover(runtime)
    request_path = checked(directory / 'pending.json', root=runtime)
    request = json.loads(load(request_path, root=runtime))
    console = identity(directory / 'console.txt', root=runtime)
    if set(request) != {'serial', 'gamertag', 'guest_ip', 'disk'} or request['serial'] != console['serial']:
        raise ValueError('Online setup does not match this installation.')
    if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9 ]{0,13}[A-Za-z0-9])?', request['gamertag']):
        raise ValueError('Invalid game account name.')
    guest_ip(request['guest_ip'])
    if not re.fullmatch(r'[0-9a-f]{13312}', request['disk']):
        raise ValueError('Invalid game account disk.')
    disk = bytes.fromhex(request['disk'])
    if not valid_account_sectors(disk):
        raise ValueError('Invalid game account sector or checksum.')
    hdd = checked(runtime / 'hdd', root=runtime); hdd.mkdir(exist_ok=True)
    target = checked(hdd / 'Partition0.img', root=runtime); state_path = checked(directory / 'account.json', root=runtime)
    previous = load(target, root=runtime) if target.exists() else None
    old_state = load(state_path, root=runtime) if state_path.exists() else None
    if previous is not None and (old_state is None or not owns_disk(json.loads(old_state), previous)):
        raise ValueError('Existing account disk is not managed by this launcher; it was preserved.')
    state = json.dumps(dict(gamertag=request['gamertag'], guest_ip=request['guest_ip'], disk_sha256=digest(disk))).encode()
    # A complete rollback copy survives interruption between the two replacements.
    backup = checked(directory / ('backup-' + secrets.token_hex(8)), root=runtime)
    backup.mkdir(mode=0o700)
    if previous is not None: atomic(backup / 'Partition0.img', previous, root=runtime)
    if old_state is not None: atomic(backup / 'account.json', old_state, root=runtime)
    journal = directory / 'transaction.json'
    atomic(journal, json.dumps(dict(backup=backup.name, disk=digest(disk), state=digest(state),
        previous=dict(disk=digest(previous) if previous is not None else None,
                      state=digest(old_state) if old_state is not None else None))).encode(), root=runtime)
    try:
        atomic(target, disk, root=runtime)
        atomic(state_path, state, root=runtime)
    except BaseException:
        if previous is None:
            if target.exists(): target.unlink()
        else: atomic(target, previous, root=runtime)
        if old_state is None:
            if state_path.exists(): state_path.unlink()
        else: atomic(state_path, old_state, root=runtime)
        journal.unlink()
        raise
    journal.unlink()
    request_path.unlink()


def recover(runtime):
    directory = checked(runtime / 'online', root=runtime); journal = checked(directory / 'transaction.json', root=runtime)
    if not journal.exists(): return
    record = json.loads(load(journal, root=runtime))
    if set(record) != {'backup', 'disk', 'state', 'previous'} or not re.fullmatch(r'backup-[0-9a-f]{16}', record['backup']):
        raise ValueError('Invalid online recovery record; account data was preserved.')
    previous = record['previous']
    if not isinstance(previous, dict) or set(previous) != {'disk', 'state'} or any(
            value is not None and (not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value))
            for value in previous.values()):
        raise ValueError('Invalid online recovery inventory; account data was preserved.')
    target = checked(runtime / 'hdd/Partition0.img', root=runtime); state = checked(directory / 'account.json', root=runtime)
    if target.exists() and state.exists() and digest(load(target, root=runtime)) == record['disk'] and digest(load(state, root=runtime)) == record['state']:
        journal.unlink(); return
    backup = checked(directory / record['backup'], root=runtime)
    if not backup.is_dir(): raise ValueError('Missing online recovery backup.')
    restored = []
    for dest, name, key in ((target, 'Partition0.img', 'disk'), (state, 'account.json', 'state')):
        original = checked(backup / name, root=runtime)
        data = load(original, root=runtime) if original.exists() else None
        if (digest(data) if data is not None else None) != previous[key]:
            raise ValueError('Incomplete online recovery backup; account data was preserved.')
        restored.append((dest, data))
    # Validate both rollback files before changing either member of the pair.
    for dest, data in restored:
        if data is not None: atomic(dest, data, root=runtime)
        elif dest.exists(): dest.unlink()
    journal.unlink()
