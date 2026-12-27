"""Discover recording devices without importing torch or loading a model in the desktop app."""
import ctypes as ct
import hashlib
from importlib.metadata import distribution, PackageNotFoundError
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import uuid


def cpu_name():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            name = ' '.join(winreg.QueryValueEx(key, 'ProcessorNameString')[0].split())
            if name:
                return name
    except (ImportError, OSError, AttributeError):
        pass
    return platform.processor() or 'System processor'


def gpu_key(raw_uuid):
    # Never put a hardware UUID into a draft, transfer archive or UI message.
    return 'cuda:' + hashlib.sha256(uuid.UUID(str(raw_uuid)).bytes).hexdigest()[:24]


def valid(key):
    # "cuda" is the implicit first visible device in older recordings.
    return isinstance(key, str) and bool(re.fullmatch(r'cpu|cuda(?::[0-9a-f]{24})?', key))


def _probe():
    """Use the installed torch runtime and CUDA driver, respecting inherited visibility."""
    torch = distribution('torch')
    if torch.version.endswith('+cpu') or os.environ.get('CUDA_VISIBLE_DEVICES') in ('', '-1'):
        return []
    runtime = next(Path(torch.locate_file('torch/lib')).glob('cudart64_*.dll'), None)
    if not runtime:
        return []
    count = ct.c_int()
    cuda = ct.WinDLL(str(runtime))
    if cuda.cudaGetDeviceCount(ct.byref(count)) or count.value < 1:
        return []
    driver = ct.WinDLL('nvcuda.dll', winmode=0x0800)  # System32
    if driver.cuInit(0):
        return []
    items = []
    for index in range(count.value):
        handle = ct.c_int()
        name = ct.create_string_buffer(256)
        identifier = ct.create_string_buffer(16)
        memory = ct.c_size_t()
        major = ct.c_int()
        # CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MAJOR. The pinned CUDA wheel starts at sm_70.
        if (driver.cuDeviceGet(ct.byref(handle), index)
                or driver.cuDeviceGetAttribute(ct.byref(major), 75, handle) or major.value < 7
                or driver.cuDeviceGetName(name, len(name), handle)
                or driver.cuDeviceGetUuid_v2(identifier, handle)
                or driver.cuDeviceTotalMem_v2(ct.byref(memory), handle)):
            continue
        items.append(dict(index=index, name=name.value.decode('utf8', 'replace').strip(),
                          uuid=str(uuid.UUID(bytes=identifier.raw)), mib=memory.value // 2**20))
    return items


def cpu_build():
    try:
        return distribution('torch').version.endswith('+cpu')
    except PackageNotFoundError:
        return False


def discover():
    """Keep faulty drivers and slow initializations out of the desktop process."""
    try:
        if cpu_build():
            return []
        result = subprocess.run([sys.executable, '-s', '-B', '-X', 'utf8', str(Path(__file__).resolve())],
                                capture_output=True, check=True, timeout=8,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError, PackageNotFoundError):
        return []


def choices(gpus):
    items = [dict(key=gpu_key(g['uuid']), name=g['name'], index=g['index'], mib=g['mib']) for g in gpus]
    return items + [dict(key='cpu', name=cpu_name())]


def selected(key, gpus):
    if key == 'cuda' and gpus:
        return gpus[0]
    for gpu in gpus:
        if gpu_key(gpu['uuid']) == key:
            return gpu
    raise ValueError('The selected GPU is unavailable. Choose a recording device or restart Studio to check again.')


def free_gpu_mb(gpu):
    """Preflight the selected adapter only. The renderer also checks its actual CUDA context."""
    try:
        tool = Path(os.environ['SystemRoot']) / 'System32/nvidia-smi.exe'
        out = subprocess.run([str(tool), '--id=GPU-' + gpu['uuid'], '--query-gpu=memory.free',
                              '--format=csv,noheader,nounits'], capture_output=True, timeout=4,
                             check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        return int(out.stdout.strip())
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        return None


def bind_worker(key, env, command):
    """Only change the child environment. Its one selected GPU becomes logical cuda:0."""
    if key == 'cpu':
        command.append('--cpu')
        env.update(CUDA_VISIBLE_DEVICES='', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='3',
                   MKL_NUM_THREADS='3', TOKENIZERS_PARALLELISM='false')
    else:
        gpu = selected(key, discover())
        env['CUDA_VISIBLE_DEVICES'] = 'GPU-' + gpu['uuid']
        command.extend(['--gpu-key', gpu_key(gpu['uuid'])])


def verify_target(cuda, key):
    if not cuda.is_available():
        raise RuntimeError('NVIDIA GPU unavailable')
    if key and (cuda.device_count() != 1 or gpu_key(cuda.get_device_properties(0).uuid) != key):
        raise RuntimeError('The selected GPU is unavailable. Restart Studio and check the device list.')


if __name__ == '__main__':
    try:
        print(json.dumps(_probe()))
    except (OSError, AttributeError, PackageNotFoundError):
        print('[]')
