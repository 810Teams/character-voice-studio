"""Exercise first run entirely offline. All files and in-memory responses are disposable."""
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import engine_setup
from downloads import Control, File, TransferError, exclusive
from fetch_models import APP, Models
from resource_setup import Setup, window

PAYLOAD = bytes(range(256)) * 8192
SHA = hashlib.sha256(PAYLOAD).hexdigest()
PIN = dict(repo='Tests/Qwen-VoiceDesign', revision='offline', files={
    'model.safetensors': dict(bytes=len(PAYLOAD), sha256=SHA)})
SAMPLE = File('Test asset', 'https://example.invalid/test', len(PAYLOAD), SHA, 'qwen')


class Stream(io.BytesIO):
    def __init__(self, offset=0, data=PAYLOAD, delay=0):
        super().__init__(data[offset:])
        self.delay = delay
        self.status = 206 if offset else 200
        self.headers = {'Content-Length': str(len(data) - offset),
                        'Content-Range': f'bytes {offset}-{len(data)-1}/{len(data)}'}

    def read1(self, size):
        if self.delay:
            time.sleep(self.delay)
        return super().read1(min(size, 32768))


class Server:
    def __init__(self, delay=0):
        self.calls = []
        self.delay = delay

    def __call__(self, url, offset):
        if 'Tests/' not in url:
            raise AssertionError('Unexpected request')
        self.calls.append(offset)
        return Stream(offset, delay=self.delay)


def blocked(*args):
    raise AssertionError('No network call is allowed here.')


def wait(s, predicate, limit=10):
    until = time.monotonic() + limit
    while time.monotonic() < until:
        state = s.command('status')
        if predicate(state):
            return state
        time.sleep(.005)
    raise TimeoutError(s.state)


def settled(s, phase):
    state = wait(s, lambda r: r['phase'] == phase and not s.working())
    return state


def stub_engine(folder, name):
    sizes = {}
    for path in engine_setup.CORE:
        target = folder/path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(name.encode())
        sizes[path] = len(name)
    (folder/'installed.json').write_text(json.dumps(dict(version=engine_setup.engine_id(), engine=name, files=sizes)))


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = Path(self.temp.name).resolve()
        self.server = Server()
        self.path = self.app/'models/Qwen-VoiceDesign/model.safetensors'

    def new(self, pins=None):
        s = Setup(self.app, pins or [PIN], self.server)
        self.addCleanup(s.close)
        s.command('check')
        wait(s, lambda state: not s.working())
        return s

    def test_consent_and_verified_offline_restart(self):
        first = self.new()
        self.assertEqual(first.state['phase'], 'idle')
        self.assertFalse(first.is_ready())
        self.assertFalse(first.progress.exists())
        self.assertEqual(self.server.calls, [])
        first.command('start')
        settled(first, 'done')
        self.assertEqual(self.path.read_bytes(), PAYLOAD)
        self.assertTrue(first.is_ready())
        self.assertEqual(self.new().state['phase'], 'ready')
        self.assertEqual(self.server.calls, [0])

    def test_pause_restart_and_resume_from_exact_offset(self):
        self.server.delay = .01
        s = self.new()
        s.command('start')
        wait(s, lambda r: r['done'] > 0)
        s.command('pause')
        settled(s, 'paused')
        offset = SAMPLE.saved(self.app)
        self.assertTrue(0 < offset < len(PAYLOAD))
        self.assertFalse(self.path.exists())
        s.close()
        again = self.new()
        self.assertEqual(again.state['phase'], 'paused')
        self.assertEqual(again.state['done'], offset)
        self.assertEqual(self.server.calls, [0])
        again.command('start')
        settled(again, 'done')
        self.assertEqual(self.server.calls, [0, offset])
        self.assertFalse(SAMPLE.part(self.app).exists())

    def test_close_cancel_and_user_files(self):
        self.server.delay = .006
        work = self.app/'Works/recording.wav'
        work.parent.mkdir()
        work.write_bytes(b'untouched')
        s = self.new()
        s.command('start')
        wait(s, lambda r: r['done'] > 0)
        s.close()
        self.assertTrue(SAMPLE.saved(self.app))
        s = self.new()
        s.command('cancel')
        settled(s, 'cancelled')
        self.assertFalse(SAMPLE.part(self.app).exists())
        self.assertFalse(s.progress.exists())
        s.command('start')
        wait(s, lambda r: r['done'] > 0)
        s.command('cancel')
        settled(s, 'cancelled')
        self.assertFalse(SAMPLE.part(self.app).exists())
        self.assertEqual(work.read_bytes(), b'untouched')

    def test_corruption_and_offline_metadata_repair(self):
        s = self.new()
        s.command('start')
        settled(s, 'done')
        marker = self.path.parent.with_suffix('.revision.json')
        marker.unlink()
        s = self.new()
        self.assertFalse(s.is_ready())
        self.assertEqual(s.state['remaining'], 0)
        s.command('start')
        settled(s, 'done')
        self.assertEqual(self.server.calls, [0])
        wrong = b'X' * len(PAYLOAD)
        self.path.write_bytes(wrong)
        s = self.new()
        self.assertEqual(s.state['phase'], 'idle')
        self.assertEqual(self.path.read_bytes(), wrong)
        s.command('start')
        settled(s, 'done')
        self.assertEqual(self.server.calls, [0, 0])
        self.assertEqual(self.path.read_bytes(), PAYLOAD)
        self.assertEqual(next((self.app/'.cache/replaced').glob('*/*')).read_bytes(), wrong)

    def test_duplicated_files_need_only_one_transfer(self):
        twin = dict(PIN, repo='Tests/Qwen-Base')
        s = self.new([PIN, twin])
        self.assertEqual(s.state['total'], len(PAYLOAD))
        s.command('start')
        settled(s, 'done')
        self.assertEqual(self.server.calls, [0])
        self.assertTrue(Models(self.app, [PIN, twin]).ready())

    def test_host_ignores_range_and_bad_cache(self):
        temp = SAMPLE.part(self.app)
        temp.parent.mkdir(parents=True)
        temp.write_bytes(b'wrong')
        path = SAMPLE.obtain(self.app, Control(), lambda *_: None, lambda *_: Stream())
        self.assertEqual(path.read_bytes(), PAYLOAD)
        path.unlink()
        with self.assertRaises(TransferError):
            SAMPLE.obtain(self.app, Control(), lambda *_: None, lambda *_: Stream(data=PAYLOAD[::-1]))
        self.assertFalse(path.exists())

    def test_incorrect_range_falls_back_without_appending(self):
        part = SAMPLE.part(self.app)
        part.parent.mkdir(parents=True)
        part.write_bytes(PAYLOAD[:730])
        attempts = []
        def remote(url, offset):
            attempts.append(offset)
            stream = Stream(offset)
            if offset:
                stream.headers['Content-Range'] = 'bytes 0-10/11'
            return stream
        result = SAMPLE.obtain(self.app, Control(), lambda *_: None, remote)
        self.assertEqual(attempts, [730, 0])
        self.assertEqual(result.read_bytes(), PAYLOAD)

    def test_short_response_automatically_recovers(self):
        offsets = []
        def cut(url, offset):
            offsets.append(offset)
            data = Stream(offset)
            if not offset:
                data.truncate(123456)
            return data
        result = SAMPLE.obtain(self.app, Control(), lambda *_: None, cut)
        self.assertEqual(offsets, [0, 123456])
        self.assertEqual(result.read_bytes(), PAYLOAD)

    def test_cancel_during_local_copy(self):
        original = self.new()
        original.command('start')
        settled(original, 'done')
        extra = dict(PIN, repo='Tests/Qwen-Base')
        available = self.new([PIN, extra])
        self.assertEqual(available.state['remaining'], 0)
        original_update = available.update
        def pause_copy(action, file, size):
            original_update(action, file, size)
            if action == 'copy':
                available.command('pause')
        available.update = pause_copy
        available.command('start')
        settled(available, 'paused')
        available.command('cancel')
        settled(available, 'cancelled')
        self.assertFalse(SAMPLE.part(self.app).exists())
        self.assertTrue(self.path.is_file())
        self.assertEqual(self.server.calls, [0])

    def test_failed_transfer_retries_only_after_user_action(self):
        s = self.new()
        def broken(*args):
            raise TransferError('Try again later.')
        s.opener = broken
        s.command('start')
        settled(s, 'error')
        self.assertFalse(self.path.exists())
        s.opener = self.server
        s.command('start')
        settled(s, 'done')
        self.assertTrue(s.is_ready())

    def test_insufficient_space(self):
        s = self.new()
        with patch('resource_setup.shutil.disk_usage') as disk:
            disk.return_value.free = 0
            s.command('start')
            settled(s, 'error')
        self.assertFalse(self.server.calls)
        s.command('start')
        settled(s, 'done')

    def test_cpu_and_nvidia_choice(self):
        (self.app/'Python').mkdir()
        (self.app/'Python/installed.flag').touch()
        with patch('engine_setup.gpu_suggestion', return_value=False):
            s = self.new()
        self.assertEqual(s.engine, 'cpu')
        size = s.state['total']
        self.assertGreater(s.command('choose', 'cu128')['total'], size)
        self.assertEqual(s.command('choose', 'cpu')['total'], size)
        self.assertFalse(self.server.calls)

    def test_verify_before_repair_with_matching_size_and_time(self):
        s = self.new()
        s.command('start')
        settled(s, 'done')
        before = self.path.stat()
        self.path.write_bytes(PAYLOAD[::-1])
        os.utime(self.path, ns=(before.st_atime_ns, before.st_mtime_ns))
        manager = Setup(self.app, [PIN], self.server, manage=True)
        self.addCleanup(manager.close)
        manager.scan()
        self.assertEqual(manager.state['phase'], 'managed')
        manager.command('verify')
        settled(manager, 'idle')
        self.assertEqual(self.server.calls, [0])
        self.assertFalse(manager.is_ready())
        manager.command('start')
        settled(manager, 'done')
        self.assertEqual(self.path.read_bytes(), PAYLOAD)

    def test_engine_change_and_offline_switch_back(self):
        (self.app/'Python').mkdir()
        (self.app/'Python/installed.flag').touch()
        stub_engine(self.app/'Engine', 'cpu')
        s = Setup(self.app, [], blocked, manage=True)
        self.addCleanup(s.close)
        s.scan()
        self.assertEqual(s.state['phase'], 'managed')
        self.assertGreater(s.command('choose', 'cu128')['remaining'], 0)
        self.assertEqual(s.command('choose', 'cpu')['phase'], 'managed')
        stub_engine(self.app/'.cache/engines/cu128', 'cu128')
        for target in ('cu128', 'cpu'):
            s = Setup(self.app, [], blocked, manage=True)
            self.addCleanup(s.close)
            s.scan()
            self.assertEqual(s.command('choose', target)['remaining'], 0)
            s.command('start')
            settled(s, 'done')
            self.assertEqual(engine_setup.installed(self.app), target)

    def test_lock_and_pins(self):
        with exclusive(self.app):
            with self.assertRaises(TransferError):
                with exclusive(self.app):
                    self.fail('Concurrent downloader')
        for variant in ('cpu', 'cu128'):
            packages = list(engine_setup.packages(variant))
            for name, pinfile in [('speech', 'requirements.lock'), ('review', 'requirements-qa.lock')]:
                expected = (APP/pinfile).read_text().replace('+cu128', '+' + variant).splitlines()
                actual = [p.name.removesuffix('.tar.gz').split('-') for p, groups in packages if name in groups]
                self.assertCountEqual([n.lower().replace('_', '-') + '==' + v for n, v, *_ in actual], expected)
            for asset, _ in packages:
                self.assertTrue(asset.url.startswith('https://'))
                self.assertGreater(asset.size, 0)
                asset.part(self.app)


def check_window():
    shots = APP/'logs/previews'
    shots.mkdir(parents=True, exist_ok=True)
    directory = tempfile.TemporaryDirectory(dir=APP/'logs')
    try:
        root = Path(directory.name).resolve()
        installed = root/'fresh'
        (installed/'Python').mkdir(parents=True)
        (installed/'Python/installed.flag').touch()
        blank = Setup(installed, opener=blocked)
        window(blank, root/'desktop-a', shots)
        assert not blank.progress.exists()
        app = root/'resume'
        app.mkdir()
        server = Server(.05)
        setup = Setup(app, [PIN], server)
        window(setup, root/'desktop-b', shots)
        assert setup.is_ready() and len(server.calls) >= 3 and server.calls[-1] > 0
        (app/'Python').mkdir()
        (app/'Python/installed.flag').touch()
        stub_engine(app/'Engine', 'cpu')
        manager = Setup(app, [PIN], blocked, manage=True)
        window(manager, root/'desktop-c', shots)
        assert manager.state.get('verified')
    finally:
        # WebView2 may briefly retain its profile after the host window closes.
        for attempt in range(16):
            try:
                directory.cleanup()
                break
            except PermissionError:
                if attempt == 15:
                    raise
                time.sleep(.25)


if __name__ == '__main__':
    unittest.main()
