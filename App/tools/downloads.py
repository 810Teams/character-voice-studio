"""Resumable, consent-driven transfers. No network calls happen on import or inspection."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import html
import http.client
import re
import secrets
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request

BLOCK = 256 * 1024


class Interrupted(Exception):
    """The user paused, closed the window or cancelled."""


class TransferError(RuntimeError):
    """A friendly, actionable explanation safe to show in the desktop window."""


class InvalidRange(http.client.HTTPException):
    """A server answered a range request with inconsistent boundaries."""


class Control:
    def __init__(self):
        self.event = threading.Event()
        self.socket = None

    def stop(self):
        self.event.set()
        # Interrupt a stalled read without waiting on the UI thread for close().
        sock = self.socket
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def check(self):
        if self.event.is_set():
            raise Interrupted()


def local(root, relative):
    """Work only on ordinary children of the installation, including for cleanup."""
    path = root / relative
    if (not path.is_relative_to(root) or path == root or '..' in path.parts
            or path.resolve() != path or path.is_symlink() or path.is_junction()):
        raise TransferError('A setup path points outside this installation. Use a regular local folder.')
    return path


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + secrets.token_hex(8) + '.tmp')
    try:
        with temp.open('xb') as out:
            out.write(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def exclusive(app):
    """The OS releases this installation's lock on exit, including after a crash."""
    import msvcrt
    lock = local(app, '.cache/downloads.lock')
    lock.parent.mkdir(exist_ok=True)
    with lock.open('a+b') as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise TransferError('Setup is already open. Continue in the other Voice Studio window.') from error
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def digest(path, control):
    sha = hashlib.sha256()
    with path.open('rb') as stream:
        while block := stream.read(2**20):
            control.check()
            sha.update(block)
    return sha.hexdigest()


class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != 'https':
            raise TransferError('The server redirected to an insecure connection. Try again later.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url, offset):
    """Use a fresh signed redirect for every attempt. Never save expiring download URLs."""
    if urllib.parse.urlsplit(url).scheme != 'https':
        raise TransferError('A download address is invalid. Reinstall the app.')
    headers = {'User-Agent': 'Character-Voice-Studio/1.0', 'Accept-Encoding': 'identity'}
    if offset:
        headers['Range'] = 'bytes=%d-' % offset
    opener = urllib.request.build_opener(SecureRedirect)
    def get(link):
        return opener.open(urllib.request.Request(link, headers=headers), timeout=18)
    response = get(url)
    if url.startswith('https://downloads.sourceforge.net/') and response.headers.get_content_type() == 'text/html':
        with response:
            page = html.unescape(response.read(500000).decode('utf-8', 'replace'))
        match = re.search('url=(' + re.escape(url) + r'\?[^"<> ]+)"', page, re.I)
        if not match:
            raise TransferError('The SoX download is unavailable. Try again later.')
        response = get(match[1])
    return response


@dataclass(frozen=True)
class File:
    name: str
    url: str
    size: int
    sha: str
    group: str

    def part(self, app):
        if not re.fullmatch('[a-f0-9]{64}', self.sha) or self.size < 1:
            raise TransferError('A download entry is invalid. Reinstall the app.')
        path = local(app, '.cache/downloads/' + self.sha + '.part')
        if path.exists() and (not path.is_file() or path.stat().st_nlink > 1):
            raise TransferError('A download cache entry is not a private file. Check App\\.cache\\downloads and retry.')
        return path

    def saved(self, app):
        path = self.part(app)
        size = path.stat().st_size if path.is_file() else 0
        return size if size <= self.size else 0

    def receive(self, part, start, control, update, opener):
        with opener(self.url, start) as response:
            control.check()
            if response.status == 206:
                match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
                if not match or tuple(map(int, match.groups())) != (start, self.size-1, self.size):
                    raise InvalidRange('Unexpected byte range')
            elif response.status == 200:
                # A host may ignore Range. Never append a full response to a partial file.
                start = 0
            else:
                raise http.client.HTTPException('Unexpected response')
            length = response.headers.get('Content-Length')
            if length is not None and length != str(self.size - start):
                raise http.client.HTTPException('Unexpected size')
            control.socket = getattr(getattr(getattr(response, 'fp', None), 'raw', None), '_sock', None)
            try:
                control.check()
                with part.open('ab' if start else 'wb') as out:
                    while out.tell() < self.size:
                        control.check()
                        block = response.read1(min(BLOCK, self.size - out.tell()))
                        control.check()
                        if not block:
                            raise http.client.HTTPException('Short response')
                        out.write(block)
                        update('download', self, out.tell())
            finally:
                control.socket = None

    def obtain(self, app, control, update, opener=request):
        """Return only fully verified data. Keep partial bytes on a network error or pause."""
        part = self.part(app)
        part.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(4):
            control.check()
            start = self.saved(app)
            try:
                if start < self.size:
                    update('connect', self, start)
                    self.receive(part, start, control, update, opener)
                control.check()
                update('verify', self, self.size)
                if part.stat().st_size == self.size and digest(part, control) == self.sha:
                    return part
                part.unlink()
                if not start:
                    raise TransferError('A file failed verification. Nothing from that file was installed. Retry the download.')
            except urllib.error.HTTPError as error:
                with error:
                    if error.code == 416 and start:
                        part.unlink(missing_ok=True)
                    elif 400 <= error.code < 500 and error.code not in (403, 408, 429):
                        raise TransferError(f'The server returned HTTP {error.code}. Try again or check for a newer release.') from error
            except InvalidRange:
                # Never append bytes from the wrong offset. Retry this file from zero.
                if start:
                    part.unlink(missing_ok=True)
            except (http.client.HTTPException, OSError) as error:
                if isinstance(error, (PermissionError, FileNotFoundError)) or getattr(error, 'errno', None) == 28:
                    raise
            if attempt < 3:
                update('retry', self, self.saved(app))
                control.event.wait(2**attempt)
        control.check()
        raise TransferError('Download interrupted. Check the connection and retry. Your progress is saved.')
