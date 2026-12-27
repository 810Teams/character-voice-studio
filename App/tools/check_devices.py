"""Offline device and standalone MP3 checks. All writes stay in a disposable library."""
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from types import SimpleNamespace
from unittest.mock import patch
import uuid

import devices


def expect_error(fn, contains=''):
    try:
        fn()
    except (ValueError, RuntimeError, OSError) as exc:
        assert contains in str(exc), exc
        return
    raise AssertionError('Expected to reject an invalid operation')


def exercise(folder):
    import line
    import library_fixture
    import studio_api
    import work_transfer
    assert line.test and line.base == folder and not line.roots
    assert not any(devices.valid(k) for k in ('cuda:1', 'cuda:0,1', 'cuda:-1', None, {}, 'auto'))
    cards = [dict(name='Test adapter', uuid=str(uuid.UUID(int=i+1)), index=i, mib=16384) for i in range(2)]
    first, second = [devices.gpu_key(g['uuid']) for g in cards]
    options = dict(engine='VoiceDesign', who='', voice='', lang='English', lines='Good morning.',
                   style='Relaxed and warm.', device=second)
    assert all(devices.valid(k) for k in (first, second, 'cpu', 'cuda')) and first != second
    assert 'device' not in line.settings_for(**dict(options, device='cuda'))
    work_transfer.options(line.settings_for(**options), True)
    expect_error(lambda: line.settings_for(**dict(options, device='cuda:0,1')))
    expect_error(lambda: work_transfer.options(dict(line.settings_for(**options), device='cuda:9')))
    with patch.object(devices, 'discover', return_value=cards):
        service = studio_api.Studio(lambda msg: None)
        listing = service.settings()['devices']
        assert [d['key'] for d in listing] == [first, second, 'cpu']
        assert all(d['name'] for d in listing) and all('uuid' not in d for d in listing)
        assert listing[0]['name'] == listing[1]['name'] and listing[1]['index'] == 1
        service.dispatch('state', dict(device=second))
        assert studio_api.Studio(lambda msg: None).state['device'] == second
        with patch.object(devices, 'free_gpu_mb', side_effect=lambda g: 1024 if g==cards[0] else 14000), \
             patch.object(service, 'worker', side_effect=lambda job, _: job) as worker:
            expect_error(lambda: service.dispatch('generate', dict(options, device=first)), 'GPU 0')
            worker.assert_not_called()
            job = service.dispatch('generate', options)
            assert line.job_details(job)[1]['options']['device'] == second
            worker.assert_called_once_with(job, 'render')
        with patch.object(devices, 'free_gpu_mb', return_value=1000):
            expect_error(lambda: service.dispatch('generate', options), 'GPU 1')
    with patch.object(subprocess, 'run', return_value=SimpleNamespace(stdout=b'8765\n')) as smi:
        assert devices.free_gpu_mb(cards[1]) == 8765
        assert '--id=GPU-'+cards[1]['uuid'] in smi.call_args.args[0]
    with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('test', 1)):
        assert devices.free_gpu_mb(cards[0]) is None
        assert devices.discover() == []
    # Change the CUDA ordinal after saving. The child must still get the same physical card.
    reordered = [dict(g, index=i) for i, g in enumerate(reversed(cards))]
    parent_mask = os.environ.get('CUDA_VISIBLE_DEVICES')
    with patch.object(devices, 'discover', return_value=reordered), \
         patch.object(subprocess, 'run', side_effect=RuntimeError('intercepted renderer')) as render:
        expect_error(lambda: line.run(job), 'intercepted renderer')
        argv = render.call_args.args[0]
        assert render.call_args.kwargs['env']['CUDA_VISIBLE_DEVICES'] == 'GPU-'+cards[1]['uuid']
        assert argv[argv.index('--gpu-key')+1] == second
        assert os.environ.get('CUDA_VISIBLE_DEVICES') == parent_mask
    cuda = SimpleNamespace(is_available=lambda: True, device_count=lambda: 1,
                           get_device_properties=lambda i: SimpleNamespace(uuid=cards[1]['uuid']))
    devices.verify_target(cuda, second)
    expect_error(lambda: devices.verify_target(cuda, first), 'unavailable')
    cuda.device_count = lambda: 2
    expect_error(lambda: devices.verify_target(cuda, second), 'unavailable')
    print('PASS two identical GPUs, saved selection, VRAM checks, reordered worker and target verification')

    with patch.object(devices, 'cpu_build', return_value=True), patch.object(subprocess, 'run') as proc:
        assert devices.discover() == []
        proc.assert_not_called()
    with patch.object(devices, 'discover', return_value=[]):
        cpu = studio_api.Studio(lambda msg: None)
        assert [d['key'] for d in cpu.settings()['devices']] == ['cpu']
        expect_error(lambda: devices.bind_worker(second, {}, []), 'unavailable')
        expect_error(lambda: cpu.dispatch('generate', options), 'unavailable')
        with patch.object(cpu, 'worker', side_effect=lambda job, _: job), \
             patch('psutil.virtual_memory', return_value=SimpleNamespace(available=10*1024**3)):
            job = cpu.dispatch('generate', dict(options, device='cuda'))
            assert line.job_details(job)[1]['options']['device'] == 'cpu'
        env, command = {}, []
        devices.bind_worker('cpu', env, command)
        assert env['CUDA_VISIBLE_DEVICES'] == '' and command == ['--cpu']
    print('PASS CPU-only installation, no visible CUDA, missing GPU and legacy preferences')

    job = library_fixture.fake_take()
    dest = folder/'Saved MP3s'
    dest.mkdir()
    path = dest/'Test recording.mp3'
    assert not line.rec(job)['options']['who']
    one = dict(job=job, i=1)
    service.dispatch('export', one, path)
    assert path.read_bytes() == line.track_file(job, 1).read_bytes()
    expect_error(lambda: service.dispatch('export', one, path), 'already exists')
    expect_error(lambda: service.dispatch('export', one, path.with_suffix('.wav')))
    batch = dict(job=job, indices=[0, 1, 2])
    expect_error(lambda: service.dispatch('exportBatch', dict(batch, indices=[0, 22]), dest))
    assert list(dest.iterdir()) == [path]
    for _ in range(2):
        saved = service.dispatch('exportBatch', batch, dest)
        for i, name in enumerate(saved['files']):
            assert line.sha(dest/name) == line.sha(line.track_file(job, i))
    assert len(list(dest.glob('*.mp3'))) == 7 and not list(dest.glob('*.partial'))
    assert not service.mirror.listing()['tracks']
    root = folder/'Cast'
    (root/'Example').mkdir(parents=True)
    service.change_locations([str(root)], [])
    expect_error(lambda: service.dispatch('export', one, root/'Example'/'Bad.mp3'), 'Export to character')
    expect_error(lambda: service.dispatch('exportBatch', batch, root/'Example'), 'Export to character')
    assert not list((root/'Example').iterdir())
    assert not line.rec(job)['options']['who']
    print('PASS independent MP3 copies, batch naming, collision recovery and character location boundaries')


if __name__ == '__main__':
    logs = Path(__file__).resolve().parents[1]/'logs'
    logs.mkdir(exist_ok=True)
    if logs.resolve() != logs:
        raise RuntimeError('Expected a local log folder')
    session = 'session-'+secrets.token_hex(8)
    folder = logs/session
    folder.mkdir()
    os.environ['CU_STUDIO_CHECK'] = session
    try:
        exercise(folder)
    finally:
        if folder.resolve() == folder and folder.parent == logs and folder.name == session:
            shutil.rmtree(folder)
