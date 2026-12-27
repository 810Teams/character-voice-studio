"""Build an offline launcher and developer ZIP from reviewed, portable files only."""
from pathlib import Path
import argparse
import hashlib
import html
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/'App/.cache/installer'
DIST = ROOT/'dist'
NAME = 'character-voice-studio'
PYTHON = ('python-3.12.13-20260602.tar.zst',
    'https://github.com/astral-sh/python-build-standalone/releases/download/20260602/'
    'cpython-3.12.13%2B20260602-x86_64-pc-windows-msvc-pgo-full.tar.zst',
    '08415afccf363e8e1bb648dc09b104edeed007e83ec2088fbf265520aaf59f19')
NSIS = ('nsis-3.13.zip', 'https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip',
        'ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8')
WEBVIEW = ('MicrosoftEdgeWebview2Setup.exe', 'https://go.microsoft.com/fwlink/p/?LinkId=2124703', None)
BINARY = ['Voice Studio.exe'] + ['App/tools/desktop/' + name for name in (
    'Microsoft.Web.WebView2.Core.dll', 'Microsoft.Web.WebView2.WinForms.dll', 'WebView2Loader.dll',
    'VoiceStudio.exe', 'LICENSE.txt', 'NOTICE.txt')]


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def sha(path):
    with path.open('rb') as data:
        return hashlib.file_digest(data, 'sha256').hexdigest()


def asset(spec, offline):
    name, url, checksum = spec
    path = CACHE/name
    require(path.resolve() == path, 'A build input is a link.')
    if not path.is_file() or (checksum and sha(path) != checksum):
        require(not offline, 'Missing or mismatched build input ' + name)
        print('Getting', name, flush=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'VoiceStudio/1'}), timeout=90) as r:
            data = r.read()
        if spec == NSIS and data[:2] != b'PK':
            page = html.unescape(data.decode('utf8', 'replace'))
            location = re.search(r'url=(https://downloads\.sourceforge\.net/project/nsis/[^"<>]+)"', page, re.I)
            if location:
                with urllib.request.urlopen(location[1], timeout=90) as r:
                    data = r.read()
        if checksum:
            require(hashlib.sha256(data).hexdigest() == checksum, 'Checksum failed for ' + name)
        path.write_bytes(data)
    if spec == WEBVIEW:
        # Microsoft changes the Evergreen bootstrapper. Validate both its chain and publisher.
        script = ("$sig=Get-AuthenticodeSignature -LiteralPath $env:STUDIO_WEBVIEW; "
                  "if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch "
                  "'^CN=Microsoft Corporation, O=Microsoft Corporation,') {exit 1}")
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                       check=True, env=dict(os.environ, STUDIO_WEBVIEW=str(path)))
    return path


# Raw WebView2 captures of a fictional library. A private screenshot must never
# replace an approved one during a normal release build.
PUBLIC_IMAGES = {
    'docs/screenshots/exports.png': '398dcb9f8155fbdf727d836bb97dc51acef1a4ce1824ce152dae98751623ae34',
    'docs/screenshots/readings.png': 'db02c115af9067311a1f2a100b57ab4d695e8e4d3cb88e00cbb94e6e3c1c1d39',
    'docs/screenshots/record.png': '04b2635f975c395af18807ec9ac83ce1022fe14b0dfb64fa4ac8a81e6182f106',
    'docs/screenshots/samples.png': 'cf9f9f00f59286cbe58426236473d8959a27d4b6e7560a66917c2b2a2384a5cb',
}
ROOT_FILES = {'.gitignore', 'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md',
              'Build.ps1', 'Build-Installer.ps1', 'New voice line.cmd', 'Setup.ps1'}
DATA_FILES = {'App/requirements.lock', 'App/requirements-qa.lock',
              'App/tools/runtime.lock.json', 'App/tools/models.lock.json'}
SOURCE_DIRS = {'docs': {'.md'}, 'installer': {'.py', '.nsi'}, 'App/tools': {'.py', '.pyw'},
               'App/tools/desktop': {'.cs'}, 'App/tools/ui': {'.css', '.html', '.js'}}


def sources():
    files = {}
    rules = [line for line in (ROOT/'.gitignore').read_text('utf8').splitlines()
             if line and not line.startswith('#')]
    require(rules and rules[0] == '*', 'Keep the recursive default exclusion in .gitignore.')
    for line in rules:
        if not line.startswith('!'):
            continue
        require(line.startswith('!/') and not re.search(r'[?*\[\]]', line),
                'Only exact, root-relative exceptions are allowed in .gitignore.')
        if line.endswith('/'):
            continue
        name = line[2:]
        rel = Path(name)
        require(not rel.drive and not rel.root and rel.as_posix() == name
                and '..' not in rel.parts and not re.search(r'[\\:*?"<>|\[\]]', name)
                and not any(p.endswith((' ', '.')) for p in rel.parts),
                'Use a literal relative source path in .gitignore.')
        allowed = name in ROOT_FILES or name in DATA_FILES or name in PUBLIC_IMAGES
        require(allowed or rel.suffix in SOURCE_DIRS.get(rel.parent.as_posix(), set()),
                'Unexpected source file ' + name)
        path = ROOT/rel
        require(path.resolve() == path and path.is_file() and path.stat().st_nlink == 1
                and path.stat().st_size < 2**20, 'Unsafe or missing source ' + name)
        data = path.read_bytes()
        if name in PUBLIC_IMAGES:
            require(hashlib.sha256(data).hexdigest() == PUBLIC_IMAGES[name],
                    'Review this screenshot for private information before updating its hash: ' + name)
        else:
            require(b'\x00' not in data, 'Expected a text file: ' + name)
            data.decode('utf-8-sig')
        require(name not in files, 'Duplicate source file ' + name)
        files[name] = data
    required = ROOT_FILES | DATA_FILES | set(PUBLIC_IMAGES) | {
        'installer/setup.nsi', 'installer/build.py', 'App/tools/desktop/Version.cs'}
    require(required <= files.keys() and len({x.casefold() for x in files}) == len(files),
            'Inspect the source list in .gitignore.')
    for parent in {p for name in files for p in Path(name).parents if p != Path('.')}:
        ignore = ROOT/parent/'.gitignore'
        require(not ignore.exists() and not ignore.is_symlink(), 'Check nested ignore rules in ' + str(parent))
    return dict(sorted(files.items()))


def copy(src, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)


def private_python(archive, work, stage):
    # Windows bsdtar with Zstandard support, or another compatible tar.exe first on PATH.
    subprocess.run(['tar.exe', '-xf', str(archive), '-C', str(work), 'python/install', 'python/licenses'], check=True)
    home = work/'python/install'
    target = stage/'App/Python'
    shutil.copytree(work/'python/licenses', target/'licenses')
    copy(home/'LICENSE.txt', target/'LICENSE.txt')
    for folder in ('DLLs', 'Lib'):
        for path in (home/folder).rglob('*'):
            rel = path.relative_to(home)
            if (not path.is_file() or path.suffix.lower() in ('.pdb', '.pyc', '.lib', '.exe')
                    or set(rel.parts) & {'site-packages', '__pycache__', 'test', 'tests', 'ensurepip',
                                        'venv', 'idlelib', 'turtledemo', 'tkinter'}
                    or path.name.startswith(('_test', '_ctypes_test', '_tkinter', 'tk86t', 'tcl86t'))):
                continue
            copy(path, target/rel)
    # Use the x64 Visual C++ prerequisite checked by setup.
    require(not any(target.rglob('vcruntime*.dll')), 'Unexpected MSVC runtime in Python libraries.')
    for venv, packages in [('.venv', 'speech'), ('.qa', 'review')]:
        scripts = stage/venv/'Scripts'
        for name in ('python.exe', 'pythonw.exe', 'python3.dll', 'python312.dll'):
            copy(home/name, scripts/name)
        (scripts/'python312._pth').write_text(
            '.\n../../App/Python/DLLs\n../../App/Python/Lib\n../../App/tools\n../../App/Engine/'
            + packages + '\nimport site\n', encoding='ascii')
        subprocess.run([str(scripts/'python.exe'), '-s', '-B', '-X', 'utf8', '-c',
                        'import ctypes, ssl, sqlite3, resource_setup, sys; assert sys.flags.isolated'], check=True)
    (target/'installed.flag').write_text(NAME + '\n', encoding='ascii')


def removal(stage, output):
    # Generate exact, non-recursive uninstall rules. Never enumerate the user's install tree.
    items = sorted(stage.rglob('*'), key=lambda p: len(p.parts), reverse=True)
    lines = []
    for path in items:
        rel = str(path.relative_to(stage))
        require('$' not in rel and '"' not in rel, 'Unexpected installer path')
        lines.append(('RMDir' if path.is_dir() else 'Delete') + ' "$INSTDIR\\' + rel + '"')
    output.write_text('\n'.join(lines) + '\n', encoding='utf-8-sig')


def build(work, version, offline):
    programs = sources()
    require(f'const string Number = "{version}";'.encode('ascii') in programs['App/tools/desktop/Version.cs'],
            'The package version must match App/tools/desktop/Version.cs.')
    stage = work/'payload'
    archive = work/(NAME + '-' + version + '-source.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in programs.items():
            # Package the same verified bytes in both artifacts, without local file timestamps.
            info = zipfile.ZipInfo(NAME + '/' + name)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compresslevel=9)
            if ((name.startswith(('App/', 'docs/')) and not name.endswith('.cs'))
                    or name in ('README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md')):
                dest = stage/name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
    for name in BINARY:
        require((ROOT/name).resolve() == ROOT/name, 'A binary is a link.')
        copy(ROOT/name, stage/name)
    private_python(asset(PYTHON, offline), work, stage)
    webview = asset(WEBVIEW, offline)
    with zipfile.ZipFile(asset(NSIS, offline)) as z:
        z.extractall(work)
    nsis = work/'nsis-3.13'
    copy(nsis/'COPYING', stage/'App/Python/licenses/NSIS.txt')
    removal(stage, work/'remove.nsh')
    installer = work/(NAME + '-' + version + '-windows-x64-setup.exe')
    defines = dict(VERSION=version, PAYLOAD=stage, REMOVE=work/'remove.nsh',
                   SETUP=installer, WEBVIEW=webview, ICONFILE=ROOT/'App/tools/desktop/Studio.ico')
    subprocess.run([str(nsis/'makensis.exe'), '/V2', '/WX',
                    *[f'/D{k}={v}' for k, v in defines.items()], str(ROOT/'installer/setup.nsi')], check=True)
    sums = []
    for file in (archive, installer):
        file.replace(DIST/file.name)
        print(file.name, (DIST/file.name).stat().st_size, 'bytes')
        sums.append(sha(DIST/file.name) + '  ' + file.name)
    (DIST/'SHA256SUMS.txt').write_text('\n'.join(sums) + '\n', encoding='ascii')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--version')
    parser.add_argument('--check-sources', action='store_true', help='List and check sources without building')
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    if args.check_sources:
        checked = sources()
        print(*checked, sep='\n')
        print('Checked', len(checked), 'files including', len(PUBLIC_IMAGES), 'approved screenshots.')
        raise SystemExit(0)
    require(re.fullmatch(r'[0-9]{1,4}(?:\.[0-9]{1,4}){3}', args.version or ''), 'Expected a four-part version')
    require(CACHE.resolve() == CACHE and DIST.resolve() == DIST, 'Use local, ordinary build folders.')
    CACHE.mkdir(parents=True, exist_ok=True)
    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as temp:
        build(Path(temp), args.version, args.offline)
