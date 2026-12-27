"""Pinned model inventory and the developer CLI. The desktop uses the same verified downloads."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import secrets
import sys
import urllib.parse

from downloads import Control, File, TransferError, digest, exclusive, local, write_atomic

APP = Path(__file__).resolve().parents[1]
PINS = json.loads(Path(__file__).with_name('models.lock.json').read_text(encoding='utf8'))
REVISIONS = {entry['repo']: entry['revision'] for entry in PINS}


def encoded(data):
    return (json.dumps(data, indent=2) + '\n').encode('utf8')


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (FileNotFoundError, UnicodeError, ValueError):
        return None


@dataclass(frozen=True)
class ModelFile:
    path: Path
    file: File


def details(app, entry):
    repo, rev = entry['repo'], entry['revision']
    folder = repo.split('/')[-1]
    group = 'whisper' if 'whisper' in repo else 'qwen'
    items = []
    manifest = dict(repo=repo, revision=rev, files={})
    for name, spec in entry['files'].items():
        url = f'https://huggingface.co/{repo}/resolve/{rev}/{urllib.parse.quote(name)}?download=true'
        asset = File(folder + ' / ' + name, url, spec['bytes'], spec['sha256'], group)
        items.append(ModelFile(local(app, 'models/' + folder + '/' + name), asset))
        manifest['files'][name] = spec.get('blob', spec['sha256'])
    marker = local(app, 'models/' + folder + '.revision.json')
    return items, marker, manifest


class Models:
    """A fast offline stat check on subsequent starts. Re-hash changed files before using them."""

    def __init__(self, app, pins=PINS, force=False):
        self.app = app
        self.cache = local(app, '.cache/verified-models.json')
        cache = read_json(self.cache)
        self.verified = cache if isinstance(cache, dict) else {}
        self.sets = [details(app, entry) for entry in pins]
        self.items = [item for items, _, _ in self.sets for item in items]
        self.sources = {}
        self.pending = []
        self.unknown = []
        self.markers = []
        for items, marker, manifest in self.sets:
            if read_json(marker) != manifest:
                self.markers.append((marker, manifest))
            for item in items:
                stamp = self.stamp(item)
                if stamp is None:
                    self.pending.append(item)
                elif not force and self.verified.get(self.key(item)) == stamp:
                    self.sources[item.file.sha] = item.path
                else:
                    self.unknown.append(item)

    def key(self, item):
        return item.path.relative_to(self.app).as_posix()

    def stamp(self, item):
        try:
            stat = item.path.stat()
        except FileNotFoundError:
            return None
        if stat.st_size != item.file.size or not item.path.is_file():
            return None
        return [item.file.sha, stat.st_size, stat.st_mtime_ns, stat.st_ino]

    def ready(self):
        return not (self.pending or self.markers or self.unknown)

    def verify(self, control, update):
        for item in list(self.unknown):
            control.check()
            update('check', item.file, 0)
            before = self.stamp(item)
            if before and digest(item.path, control) == item.file.sha and self.stamp(item) == before:
                self.verified[self.key(item)] = before
                self.sources[item.file.sha] = item.path
            else:
                self.verified.pop(self.key(item), None)
                self.pending.append(item)
            self.unknown.remove(item)
            write_atomic(self.cache, encoded(self.verified))

    def downloads(self):
        seen = set(self.sources)
        for item in self.pending:
            if item.file.sha not in seen:
                seen.add(item.file.sha)
                yield item.file

    def preserve(self, path):
        if not path.exists():
            return
        if not path.is_file():
            raise TransferError('A folder is blocking a model file. Check App\\models and retry.')
        backup = local(self.app, '.cache/replaced/' + secrets.token_hex(8)) / path.name
        backup.parent.mkdir(parents=True)
        path.rename(backup)

    def install(self, control, update, get):
        if self.unknown:
            raise RuntimeError('Check the local model inventory first.')
        for item in list(self.pending):
            control.check()
            asset = item.file
            target = local(self.app, self.key(item))
            target.parent.mkdir(parents=True, exist_ok=True)
            source = self.sources.get(asset.sha)
            if source:
                # A shared tokenizer needs one transfer. Use independent local copies.
                update('copy', asset, 0)
                temp = asset.part(self.app)
                temp.parent.mkdir(parents=True, exist_ok=True)
                sha = hashlib.sha256()
                with source.open('rb') as src, temp.open('wb') as out:
                    while chunk := src.read(1024 * 1024):
                        control.check()
                        sha.update(chunk)
                        out.write(chunk)
                if sha.hexdigest() != asset.sha:
                    temp.unlink()
                    raise TransferError('A local model changed during setup. Retry to check the files again.')
            else:
                temp = get(asset)
            control.check()
            self.preserve(target)
            temp.replace(target)
            self.verified[self.key(item)] = self.stamp(item)
            write_atomic(self.cache, encoded(self.verified))
            self.sources[asset.sha] = target
            self.pending.remove(item)
        for marker, manifest in self.markers:
            control.check()
            self.preserve(marker)
            write_atomic(marker, encoded(manifest))
        self.markers.clear()


def cli(args):
    if args == ['--status']:
        models = Models(APP)
        models.verify(Control(), lambda *_: None)
        return 0 if models.ready() else 2
    if not args or (args != ['--all'] and not set(args).issubset(REVISIONS)):
        print('Use --status for an offline check, --all to download, or specify pinned repository names.')
        return 1
    pins = [p for p in PINS if args == ['--all'] or p['repo'] in args]
    control = Control()
    def update(phase, file, done):
        if phase != 'download':
            print(phase, file.name, done, flush=True)
    with exclusive(APP):
        models = Models(APP, pins)
        models.verify(control, update)
        models.install(control, update, lambda f: f.obtain(APP, control, update))
    print('The requested models are ready.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(cli(sys.argv[1:]))
    except (TransferError, OSError) as exc:
        sys.exit(str(exc))
