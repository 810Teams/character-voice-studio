"""Private, portable engine for the Windows installer. Source checkouts keep their uv environments."""
import ctypes
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import urllib.parse
import zipfile

from downloads import File, TransferError, local, write_atomic
from fetch_models import encoded, read_json

LOCK = Path(__file__).with_name('runtime.lock.json')
AUDIO = (
    File('SoX', 'https://downloads.sourceforge.net/project/sox/sox/14.4.2/sox-14.4.2-win32.zip',
         2651143, '8072cc147cf1a3b3713b8b97d6844bb9389e211ab9e1101e432193fad6ae6662', 'engine'),
    File('FFmpeg', 'https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip',
         119467219, 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd', 'engine'),
)
CORE = ('bin/ffmpeg.exe', 'bin/sox.exe', 'bin/libsox-3.dll', 'speech/qwen_tts/__init__.py',
        'speech/torch/__init__.py', 'speech/torch/lib/torch_cpu.dll', 'speech/torchaudio/__init__.py',
        'speech/numpy/__init__.py', 'speech/soundfile.py', 'speech/transformers/__init__.py',
        'review/faster_whisper/__init__.py', 'review/ctranslate2/__init__.py', 'review/numpy/__init__.py')


def packaged(app):
    return (app / 'Python/installed.flag').is_file()


def engine_id():
    files = json.loads(LOCK.read_text('utf8'))
    info = [files, [a.sha for a in AUDIO], 1]
    return hashlib.sha256(encoded(info)).hexdigest()


def installed(app, cached=None):
    if not packaged(app):
        return 'source'
    folder = local(app, '.cache/engines/' + cached if cached else 'Engine')
    record = read_json(local(folder, 'installed.json'))
    if not isinstance(record, dict) or record.get('version') != engine_id():
        return None
    engine = record.get('engine')
    sizes = record.get('files')
    if engine not in ('cpu', 'cu128') or (cached and engine != cached) or not isinstance(sizes, dict):
        return None
    if not set(CORE).issubset(sizes):
        return None
    try:
        for name, size in sizes.items():
            if local(folder, name).stat().st_size != size:
                return None
    except (OSError, TypeError):
        return None
    return engine


def gpu_suggestion():
    """Isolate driver probing. Installation never changes drivers or the user's GPU settings."""
    if os.environ.get('CUDA_VISIBLE_DEVICES') in ('', '-1'):
        return False
    try:
        result = subprocess.run([sys.executable, '-B', '-s', str(Path(__file__).resolve()), '--probe'],
                                creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True, timeout=5)
        return result.returncode == 0 and result.stdout.strip() == b'yes'
    except (OSError, subprocess.SubprocessError):
        return False


def _probe():
    driver = ctypes.WinDLL('nvcuda.dll', winmode=0x0800)
    ref, number = ctypes.byref, ctypes.c_int
    version, count = number(), number()
    if (driver.cuInit(0) or driver.cuDriverGetVersion(ref(version)) or version.value < 12000
            or driver.cuDeviceGetCount(ref(count))):
        return False
    for idx in range(count.value):
        card, major = number(), number()
        if not (driver.cuDeviceGet(ref(card), idx) or driver.cuDeviceGetAttribute(ref(major), 75, card)):
            if major.value >= 7:
                return True
    return False


def packages(engine):
    if engine not in ('cpu', 'cu128'):
        raise TransferError('Choose CPU or NVIDIA for the local engine.')
    for item in json.loads(LOCK.read_text('utf8')):
        if item.get('engine', engine) != engine:
            continue
        name = item['file']
        if 'engine' in item:
            base = f'https://download.pytorch.org/whl/{engine}/'
        else:
            base = 'https://files.pythonhosted.org/packages/' + item['url'] + '/'
        address = base + urllib.parse.quote(name)
        yield File(name, address, item['bytes'], item['sha256'], 'engine'), item['targets']
    for asset in AUDIO:
        yield asset, ['bin']


def unpack_file(folder, name, src, control):
    # The only input archives are hash-pinned. Still reject absolute, parent, device and stream paths.
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or '\\' in name or ':' in name
            or any(p in ('', '..') or p[-1] in '. ' or PureWindowsPath(p).is_reserved() for p in path.parts)):
        raise TransferError('An engine archive has an invalid file name.')
    dest = folder.joinpath(*path.parts)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as out:
        while block := src.read(512 * 1024):
            control.check()
            out.write(block)


def unpack(asset, archive, folder, control):
    if asset.name == 'sox-1.5.0.tar.gz':
        # The pinned wrapper is pure Python. Do not run downloaded build scripts.
        with tarfile.open(archive, 'r:gz') as tar:
            for entry in tar:
                name = entry.name.removeprefix('sox-1.5.0/')
                if name in ('PKG-INFO', 'LICENSE'):
                    name = 'sox-1.5.0.dist-info/' + ('METADATA' if name == 'PKG-INFO' else name)
                elif not re.fullmatch(r'sox/[\w]+\.py', name):
                    continue
                if not entry.isfile():
                    raise TransferError('An unexpected file appeared in the audio package.')
                with tar.extractfile(entry) as src:
                    unpack_file(folder, name, src, control)
        return
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            control.check()
            name = entry.filename
            if asset.name == 'SoX':
                if not re.fullmatch(r'sox-14\.4\.2/(?:sox\.exe|[\w.-]+\.dll|LICENSE\.GPL\.txt)', name):
                    continue
                name = name.split('/')[1]
            elif asset.name == 'FFmpeg':
                name = {'ffmpeg-9.1-essentials_build/bin/ffmpeg.exe': 'ffmpeg.exe',
                        'ffmpeg-9.1-essentials_build/LICENSE': 'FFmpeg-LICENSE.txt'}.get(name)
                if not name:
                    continue
            elif asset.name.endswith('.whl'):
                # These locked wheels need only library code, native libraries, data and metadata.
                # Do not generate or expose command-line entry points.
                if name.split('/')[0].endswith('.data'):
                    _, scheme, name = name.split('/', 2)
                    if scheme not in ('purelib', 'platlib'):
                        continue
            else:
                raise TransferError('Unexpected engine package.')
            with z.open(entry) as src:
                unpack_file(folder, name, src, control)


def activate(app, stage):
    """Swap only after the replacement is complete. Keep the last working edition for a local switch back."""
    target = local(app, 'Engine')
    previous = None
    if target.exists():
        current = installed(app)
        if current in ('cpu', 'cu128'):
            previous = local(app, '.cache/engines/' + current)
        if previous is None or previous.exists():
            previous = local(app, '.cache/replaced/engine-' + secrets.token_hex(8))
        previous.parent.mkdir(parents=True, exist_ok=True)
        target.rename(previous)
    try:
        stage.rename(target)
    except OSError:
        if previous is not None:
            previous.rename(target)
        raise


def install(app, engine, control, update, get):
    if not packaged(app):
        raise TransferError('This source checkout manages its own environments.')
    if engine not in ('cpu', 'cu128'):
        raise TransferError('Choose a supported speech engine.')
    if installed(app, cached=engine):
        control.check()
        activate(app, local(app, '.cache/engines/' + engine))
        return
    files = list(packages(engine))
    for asset, _ in files:
        get(asset)
    stage = local(app, '.cache/engine-' + secrets.token_hex(8))
    stage.mkdir(parents=True)
    try:
        for i, (asset, folders) in enumerate(files):
            update('install', asset, i)
            for folder in folders:
                unpack(asset, asset.part(app), stage / folder, control)
        core = list(CORE)
        if engine == 'cu128':
            core.append('speech/torch/lib/torch_cuda.dll')
        for group in ('speech', 'review'):
            core.extend(p.relative_to(stage).as_posix() for p in (stage/group).glob('*.dist-info/METADATA'))
        sizes = {name: (stage/name).stat().st_size for name in core}
        write_atomic(stage/'installed.json', encoded(dict(version=engine_id(), engine=engine, files=sizes)))
        control.check()
        activate(app, stage)
    finally:
        # Only the random staging folder created by this invocation is disposable.
        if stage.is_dir() and stage.resolve() == stage and stage.parent == app/'.cache':
            shutil.rmtree(stage, ignore_errors=True)
    for asset, _ in files:
        asset.part(app).unlink(missing_ok=True)


if __name__ == '__main__' and sys.argv[1:] == ['--probe']:
    try:
        if _probe():
            print('yes')
    except (AttributeError, OSError):
        pass
