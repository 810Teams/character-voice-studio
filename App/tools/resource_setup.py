"""First launch and targeted repairs. Keep this startup path independent of the speech packages."""
import json
from pathlib import Path
import shutil
import subprocess
import threading
import time
import traceback

import engine_setup
from downloads import Control, Interrupted, TransferError, exclusive, local, request, write_atomic
from fetch_models import APP, PINS, Models, encoded, read_json


class Setup:
    def __init__(self, app=APP, pins=PINS, opener=request, manage=False):
        self.app = app
        self.pins = pins
        self.manage = manage
        self.current = None
        self.opener = opener
        self.state = dict(phase='checking', action='check', name='', engine='cpu')
        self.guard = threading.RLock()
        self.control = Control()
        self.worker = None
        self.stopping = ''
        self.progress = local(app, '.cache/downloads/session.json')
        self.installed = None
        self.engine = ''
        self.models = None
        self.files = []

    def publish(self, **fields):
        with self.guard:
            self.state = {**self.state, **fields}

    def working(self):
        return self.worker and self.worker.is_alive()

    def start_worker(self, operation):
        self.control = Control()
        self.stopping = ''
        self.worker = threading.Thread(target=self.run, args=(operation,), daemon=True)
        self.worker.start()

    def run(self, operation):
        try:
            operation()
        except Interrupted:
            pass
        except Exception as exc:
            if isinstance(exc, TransferError):
                message = str(exc)
            elif isinstance(exc, PermissionError):
                message = 'Studio cannot write here. Close any other Studio windows and check folder permissions.'
            elif isinstance(exc, OSError) and exc.errno == 28:
                message = 'The disk is full. Free some space and retry.'
            else:
                message = 'Setup could not finish. Check App\\logs\\setup-error.txt and retry.'
            if not self.stopping:
                try:
                    log = local(self.app, 'logs/setup-error.txt')
                    log.parent.mkdir(exist_ok=True)
                    # Signed redirect URLs are temporary credentials and do not belong in logs.
                    log.write_text(''.join(traceback.format_tb(exc.__traceback__)) + type(exc).__name__
                                   + '\n' + self.state.get('name', '') + '\n' + message, encoding='utf8')
                except OSError:
                    pass
                self.publish(phase='error', error=message)
        finally:
            with self.guard:
                if self.stopping == 'cancel':
                    try:
                        self.discard()
                    except (OSError, TransferError):
                        self.publish(phase='error', error='Could not remove all partial downloads. Close other windows and retry.')
                elif self.stopping == 'pause':
                    self.publish(phase='paused', saved=True)
                self.worker = None

    def close(self):
        with self.guard:
            worker = self.worker
            if worker and not self.stopping:
                self.stopping = 'pause'
                self.control.stop()
        if worker:
            worker.join()

    def scan(self, resuming=False, force=False):
        self.current = engine_setup.installed(self.app)
        self.models = Models(self.app, self.pins, force=force)
        self.models.verify(self.control, self.update)
        session = read_json(self.progress)
        session = session if isinstance(session, dict) else {}
        if self.current == 'source':
            self.engine = 'source'
        elif not self.engine:
            self.engine = session.get('engine') if session.get('engine') in ('cpu', 'cu128') else self.current
        if not self.engine:
            self.engine = 'cu128' if engine_setup.gpu_suggestion() else 'cpu'
        self.control.check()
        self.plan(session, resuming, verified=force)

    def plan(self, session=None, resuming=False, verified=False):
        self.installed = self.current == self.engine
        cached = not self.installed and bool(engine_setup.installed(self.app, cached=self.engine))
        pending = list(self.models.downloads())
        packages = [] if self.installed or cached else [a for a, _ in engine_setup.packages(self.engine)]
        self.files = packages + pending
        groups = dict(engine=0, qwen=0, whisper=0)
        self.saved = {f.sha: f.saved(self.app) for f in self.files}
        saved = sum(self.saved.values())
        for item in self.files:
            groups[item.group] += item.size
        total = sum(groups.values())
        complete = self.installed and self.models.ready()
        session = session or {}
        if session.get('engine') == self.engine and type(session.get('total')) == int:
            total = max(total, session['total'])
        needed = sum(i.file.size for i in self.models.pending) + sum(f.size for f in packages) - saved
        if packages:
            # Conservative unpacking allowance for native libraries and both Python package sets.
            needed += (11 if self.engine == 'cu128' else 4) * 1024**3
        remaining = sum(groups.values()) - saved
        local_groups = {item.file.group for item in self.models.pending}
        self.prior = total - sum(groups.values())
        if cached:
            local_groups.add('engine')
        if complete:
            phase = 'managed' if self.manage and not resuming else 'ready'
        else:
            phase = 'running' if resuming else 'paused' if saved or session else 'idle'
        self.publish(phase=phase, engine=self.engine, active=self.current, verified=verified and complete,
                     choose=self.engine != 'source' and (not self.installed or self.manage), error='', name='',
                     groups=groups, packages=len(packages), total=total, done=total - remaining,
                     local=sorted(local_groups), action='', remaining=remaining,
                     drive=self.app.drive if len(self.app.drive) == 2 else '',
                     space=max(0, needed) + 384 * 1024**2, free=shutil.disk_usage(self.app).free,
                     saved=bool(session or saved), speed=0)

    def update(self, action, item, size):
        self.control.check()
        fields = dict(action=action, group=item.group, name=item.name)
        if action in ('download', 'verify', 'retry', 'connect'):
            self.saved[item.sha] = size
            done = self.prior + sum(self.saved.values())
            now = time.monotonic()
            if now - self.last_time >= .6:
                rate = max(0, done - self.last_bytes) / (now - self.last_time)
                self.last_time, self.last_bytes = now, done
                fields['speed'] = rate
            fields.update(done=done, remaining=self.state['total'] - done)
        if action == 'install':
            fields['step'] = size + 1
        self.publish(**fields)

    def get(self, item):
        return item.obtain(self.app, self.control, self.update, self.opener)

    def install(self):
        if shutil.disk_usage(self.app).free < self.state['space']:
            raise TransferError('Free some disk space, then click Retry to check again.')
        write_atomic(self.progress, encoded(dict(engine=self.engine, total=self.state['total'])))
        self.last_time, self.last_bytes = time.monotonic(), self.state['done']
        self.publish(phase='running', saved=True, error='', action='connect', speed=0, group='')
        if not self.installed:
            engine_setup.install(self.app, self.engine, self.control, self.update, self.get)
            self.current = engine_setup.installed(self.app)
            self.installed = self.current == self.engine
            if not self.installed:
                raise TransferError('The speech engine check failed. Retry to repair it.')
            self.publish(choose=False)
        self.models.install(self.control, self.update, self.get)
        if not self.is_ready():
            raise TransferError('Some files changed during setup. Click Retry to check again.')
        self.progress.unlink(missing_ok=True)
        self.publish(phase='done', done=self.state['total'], remaining=0, saved=False, name='', action='')

    def is_ready(self):
        return bool(engine_setup.installed(self.app) and Models(self.app, self.pins).ready())

    def resume(self):
        # Re-check state on disk in case the previous run stopped during verification or unpacking.
        approved = {item.sha for item in self.files}
        self.scan(resuming=True)
        if any(item.sha not in approved for item in self.files):
            # Re-prompt if the inventory changed since the user chose the download.
            self.plan()
            return
        if self.state['phase'] == 'ready':
            self.progress.unlink(missing_ok=True)
            self.publish(phase='done')
        else:
            self.install()

    def discard(self):
        # Keep installed models and engines. Only delete pinned, app-owned download cache entries.
        owned = set(self.files)
        if self.models:
            owned.update(item.file for item in self.models.items)
        if engine_setup.packaged(self.app):
            owned.update(asset for variant in ('cpu', 'cu128') for asset, _ in engine_setup.packages(variant))
        for file in owned:
            file.part(self.app).unlink(missing_ok=True)
        self.progress.unlink(missing_ok=True)
        self.current = engine_setup.installed(self.app)
        self.engine = self.current or self.engine
        self.models = Models(self.app, self.pins)
        self.control = Control()
        self.models.verify(self.control, self.update)
        self.plan()
        if self.state['phase'] not in ('ready', 'managed'):
            self.publish(phase='cancelled', saved=False)

    def command(self, op, data=None):
        with self.guard:
            phase = self.state['phase']
            if op == 'status':
                return self.state.copy()
            if op == 'pause' and phase == 'running' and self.working():
                self.stopping = 'pause'
                self.publish(phase='pausing')
                self.control.stop()
            elif op == 'cancel' and phase in ('running', 'pausing', 'paused', 'error') and self.models:
                self.publish(phase='cancelling')
                if self.working():
                    self.stopping = 'cancel'
                    self.control.stop()
                else:
                    self.start_worker(self.discard)
            elif self.working():
                return self.state.copy()
            elif op == 'verify' and phase == 'managed':
                self.publish(phase='checking', action='check', name='', done=0, total=0)
                self.start_worker(lambda: self.scan(force=True))
            elif op == 'choose' and phase in ('idle', 'cancelled', 'managed') and self.state.get('choose'):
                if data not in ('cpu', 'cu128'):
                    raise ValueError('Invalid recording engine.')
                self.engine = data
                self.plan()
            elif op == 'start' and phase in ('idle', 'cancelled', 'paused', 'error'):
                self.publish(phase='running', error='', action='check')
                self.start_worker(self.resume)
            elif op == 'check' and phase in ('checking', 'error', 'cancelled', 'idle', 'done', 'ready'):
                self.publish(phase='checking', error='', action='check')
                self.start_worker(self.scan)
            return self.state.copy()


def window(setup, cache, snapshots=None):
    """A separate offline page. It cannot open user files or receive arbitrary download URLs."""
    args = [str(APP/'tools/desktop/VoiceStudio.exe'), str(cache), '--resources']
    if snapshots:
        args.append(str(snapshots))
    logs = APP/'logs'
    logs.mkdir(exist_ok=True)
    proceed, passed = False, False
    with (logs/'desktop.log').open('ab') as report, subprocess.Popen(
            args, cwd=APP/'tools/desktop', creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=report) as host:
        timer = threading.Timer(100, host.kill) if snapshots else None
        if timer:
            timer.start()
        try:
            for raw in host.stdout:
                message = json.loads(raw.decode('utf-8-sig'))
                op = message['op']
                if op == 'finish':
                    proceed = setup.state['phase'] in ('ready', 'done', 'managed') and setup.is_ready()
                    if not proceed:
                        setup.publish(phase='error', error='A file changed during setup. Click Retry to check again.')
                    result = proceed
                elif op == 'testDone' and snapshots:
                    passed = message['data']['ok']
                    print(json.dumps(message['data'], ensure_ascii=False), flush=True)
                    result = True
                else:
                    result = setup.command(op, message.get('data'))
                reply = json.dumps(dict(id=message['id'], result=result)) + '\n'
                host.stdin.write(reply.encode('utf8'))
                host.stdin.flush()
        except BrokenPipeError:
            pass
        finally:
            if timer:
                timer.cancel()
            host.stdin.close()
            setup.close()
        if host.wait() or (snapshots and not passed):
            raise RuntimeError('Resource setup window failed.')
    return proceed


def prepare(check=False, manage=False):
    setup = Setup(manage=manage and not check)
    if setup.is_ready() and not setup.manage:
        pending = read_json(setup.progress)
        if (not check and engine_setup.packaged(APP) and isinstance(pending, dict)
                and pending.get('engine') in ('cpu', 'cu128')
                and pending['engine'] != engine_setup.installed(APP)):
            # The installed engine still works while a requested change is paused.
            setup.manage = True
        else:
            return True
    with exclusive(APP):
        if check:
            setup.scan()
            if not setup.is_ready():
                raise RuntimeError('Open Voice Studio to finish the resource download before running the desktop checks.')
            return True
        return window(setup, APP/'.cache/setup-window')
