"""Recover older RecompLauncher HDD backups under the managed setup lock."""
from pathlib import Path
import stat
import sys
import tempfile


def _directory(path):
    info = path.lstat()
    if not (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        if stat.S_ISDIR(info.st_mode):
            return True
        if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            return False
    raise ValueError('Restored saves must not contain links or special files.')


def _preserve(hdd, entry):
    # Never adopt a restored console account, or replace an existing profile.
    folder = Path(tempfile.mkdtemp(prefix='preserved-restore-', dir=hdd))
    entry.rename(folder / entry.name)
    print(f'Kept private or conflicting restored files outside cloud saves in {folder}', file=sys.stderr)


def _merge(source, destination, depth=0):
    # Xbox paths are case insensitive. Merge drive, UDATA/TDATA and title
    # directories only. Never combine two copies of the same save container.
    existing = {p.name.casefold(): p for p in destination.iterdir()}
    for entry in list(source.iterdir()):
        key = entry.name.casefold()
        other = existing.get(key)
        if other is None:
            target = destination / entry.name
            entry.rename(target)
            existing[key] = target
        elif (depth == 1 or (depth == 0 and key in ('udata', 'tdata'))) and (
                _directory(entry) and _directory(other)):
            _merge(entry, other, depth + 1)
            if not any(entry.iterdir()):
                entry.rmdir()


def recover(hdd):
    # Slots are matched by index. Restoring an old hdd slot into hdd/E
    # puts game files under E/E and a possible account image beside them.
    slot = hdd / 'E'
    try:
        if not _directory(hdd) or not _directory(slot):
            raise ValueError('Expected an ordinary Xbox save directory.')
    except FileNotFoundError:
        return
    nested = []
    drive = slot
    while True:
        child = None
        for entry in list(drive.iterdir()):
            if entry.name.casefold() == 'partition0.img':
                _directory(entry)
                _preserve(hdd, entry)
            elif entry.name == 'E' and _directory(entry):
                child = entry
        if child is None:
            break
        nested.append(child)
        drive = child
    for previous in reversed(nested):
        # Validate before moving a restored subtree, including nested links.
        pending = [previous]
        while pending:
            for entry in pending.pop().iterdir():
                if _directory(entry):
                    pending.append(entry)
        _merge(previous, slot)
        if any(previous.iterdir()):
            _preserve(hdd, previous)
        else:
            previous.rmdir()
