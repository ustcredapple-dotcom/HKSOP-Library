"""Fetch a public manufacturer STEP by URL and digest. No cookies, accounts or redirects."""

import hashlib
import http.client
import io
import ipaddress
import os
import re
import socket
import ssl
import stat
import sys
import time
import zipfile
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit
from urllib.request import getproxies, proxy_bypass

_MAX_BYTES = 192 * 1024 * 1024
_CHUNK = 256 * 1024
_TIMEOUT = 25
_DEADLINE = 240
_RETRIES = 2
_EDMUND = {f"www.edmundoptics.{zone}" for zone in ("de", "es", "fr", "jp", "com.tw")}

# The HX-30HM manufacturer links to these two public files. Drive is not a general
# supplier domain. Both the exact anonymous URL and its expected revision are pinned.
_HIWONDER = {
    "https://drive.usercontent.google.com/download?id=1LS3cizvNKFOIIMLmUDeMT0-VcW8TMGUd"
    "&export=download": "64c17dbf7908d6c366313953af0a575f27ebea98ee428cfb2405415b63ca2547",
    "https://drive.usercontent.google.com/download?id=1_G9rTeujNCA0BhDlBWFsojOa9U4fKScV"
    "&export=download": "83f75f953cb96854110a04cbabbe7f5cea0d7ea6f3f0e66402598e1df8882d75",
}

# The manufacturer distributes the CS body in a multi-model archive. Never unpack
# its directory tree. Authenticate the entire release before reading just this item.
_FLIR = "https://flir.netx.net/file/asset/60962/original/attachment"
_ARCHIVE_DIGEST = "f84cc98bb4b9b5adce31d6f1294a3a21077d1e00b846c8f7652b87d2bdc284e5"
_CS_DIGEST = "aaeb9b513e4d3cb721b3ac83f1941597fd0a0f26c4bad95dfbcd14da480ec7be"
_CS_STEP = "BFS-U3-standard-case-CAD/BFS-U3-16S2-CS.STEP"


class SupplierFileError(ValueError):
    """The requested model could not be obtained and verified."""


class _Transient(Exception):
    pass


def _endpoint(url, expected=None):
    if (
        not isinstance(url, str)
        or not url.isascii()
        or len(url) > 2048
        or not url.startswith("https://")
        or re.search(r"[\x00-\x20\x7f#\\]", url)
    ):
        raise SupplierFileError("Expected a public HTTPS STEP URL")
    try:
        parts = urlsplit(url)
        path = unquote(parts.path, errors="strict")
    except ValueError as exc:
        raise SupplierFileError("Malformed supplier URL") from exc
    # Require exact authorities and reject encoded separators.
    host = parts.netloc
    if (
        re.search(r"[\\%:?#\x00-\x1f\x7f]", path)
        or path.count("/") != parts.path.count("/")
        or any(p in ("", ".", "..") for p in path.split("/")[1:])
    ):
        raise SupplierFileError("Invalid supplier path")
    if host == "drive.usercontent.google.com":
        ok = url in _HIWONDER and expected == _HIWONDER[url]
    elif host == "flir.netx.net":
        ok = url == _FLIR and expected == _CS_DIGEST
    elif host == "files.multifields.com":
        # Shared LS35x.Lab reference. The E revision still needs an interface check.
        ok = (
            parts.path == "/design/motion/LS35x.Lab%20WebUser.STEP"
            and not parts.query
            and expected == "937fc7353cb051fdc482a7a2851fcdd66e9f52727f3493f45df221832613131f"
        )
    elif host == "images.lbtek.com":
        ok = not parts.query and re.fullmatch(
            r"/(?:[\w-]{28}|(?:mall/product|uploads/files/data_file/[^/]+)/[^/]+\.(?i:step|stp))",
            path,
        )
    elif host == "media.thorlabs.com":
        ok = re.fullmatch(r"/globalassets/items/[\w./-]+\.(?i:step|stp)", path) and (
            not parts.query or re.fullmatch(r"v=[0-9]{1,20}", parts.query)
        )
    elif host in _EDMUND:
        ok = not parts.query and re.fullmatch(r"/document/download/[0-9]+", path)
    else:
        ok = False
    if not ok:
        raise SupplierFileError("Unapproved manufacturer STEP endpoint")
    return host, parts.path + ("?" + parts.query if parts.query else "")


def _connect(host):
    """Pin direct sockets to public IPs. Only use locally configured CONNECT proxies."""
    context = ssl.create_default_context()
    # The macOS Python.org build can omit the system CA bundle used by a managed proxy.
    if sys.platform == "darwin" and not ({"SSL_CERT_FILE", "SSL_CERT_DIR"} & os.environ.keys()):
        if Path("/etc/ssl/cert.pem").is_file():
            context.load_verify_locations(cafile="/etc/ssl/cert.pem")
    proxy = getproxies().get("https")
    if proxy and not proxy_bypass(host):
        try:
            parsed = urlsplit(proxy)
            port = parsed.port or 80
        except ValueError as exc:
            raise SupplierFileError("Malformed proxy configuration") from exc
        if (
            parsed.scheme != "http"
            or parsed.username is not None
            or not parsed.hostname
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise SupplierFileError("Expected a credential-free HTTP CONNECT proxy")
        conn = http.client.HTTPSConnection(
            parsed.hostname,
            port,
            timeout=_TIMEOUT,
            context=context,
        )
        conn.set_tunnel(host, 443)
        return conn
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses:
        raise _Transient("No supplier DNS result")
    for *_, sockaddr in addresses:
        ip = ipaddress.ip_address(sockaddr[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise SupplierFileError("Non-public supplier address")
    for *_, sockaddr in addresses[:3]:
        try:
            sock = socket.create_connection((sockaddr[0], 443), timeout=_TIMEOUT)
            break
        except OSError as exc:
            last_error = exc
    else:
        raise last_error
    conn = http.client.HTTPSConnection(host, timeout=_TIMEOUT, context=context)
    with sock:
        conn.sock = context.wrap_socket(sock, server_hostname=host)
    return conn


def _stream(src, expected, out=None, *, length=None, deadline=None):
    hasher = hashlib.sha256()
    first = last = b""
    size = 0
    while True:
        if deadline is not None and time.monotonic() > deadline:
            raise _Transient("Download timed out")
        block = src.read1(_CHUNK)
        if not block:
            break
        size += len(block)
        if size > _MAX_BYTES:
            raise SupplierFileError("STEP exceeds size limit")
        if len(first) < 256:
            first += block[: 256 - len(first)]
        last = (last + block)[-1024:]
        hasher.update(block)
        if out is not None:
            out.write(block)
    if length is not None and size != length:
        raise _Transient("Truncated STEP response")
    if not first.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"ISO-10303-21;"):
        raise SupplierFileError("Not a STEP file (HTML, archive or Git LFS pointer)")
    if not last.rstrip().endswith(b"END-ISO-10303-21;"):
        raise SupplierFileError("Missing STEP end marker")
    if hasher.hexdigest() != expected:
        raise SupplierFileError("STEP SHA-256 mismatch")


def _camera(response, out, length, deadline):
    blob = io.BytesIO()
    while True:
        if time.monotonic() > deadline:
            raise _Transient("Camera download timed out")
        block = response.read1(_CHUNK)
        if not block:
            break
        if blob.tell() + len(block) > 5_331_356:
            raise SupplierFileError("Unexpected camera archive size")
        blob.write(block)
    if length is not None and blob.tell() != length:
        raise _Transient("Truncated camera archive")
    if hashlib.sha256(blob.getbuffer()).hexdigest() != _ARCHIVE_DIGEST:
        raise SupplierFileError("Camera archive SHA-256 mismatch")
    with zipfile.ZipFile(blob) as archive, archive.open(_CS_STEP) as model:
        _stream(model, _CS_DIGEST, out, length=1_324_717, deadline=deadline)


def _download(host, path, expected, out):
    deadline = time.monotonic() + _DEADLINE
    with closing(_connect(host)) as connection:
        connection.request("GET", path, headers={"Accept-Encoding": "identity"})
        with connection.getresponse() as response:
            if response.status in (408, 429, 500, 502, 503, 504):
                raise _Transient(f"Supplier HTTP {response.status}")
            if response.status != 200:
                raise SupplierFileError(f"Supplier HTTP {response.status}, expected 200")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise SupplierFileError("Unexpected STEP encoding")
            length = response.getheader("Content-Length")
            if length is not None:
                if not re.fullmatch(r"[0-9]{1,12}", length) or int(length) > _MAX_BYTES:
                    raise SupplierFileError("Invalid STEP content length")
                length = int(length)
            if host == "flir.netx.net":
                _camera(response, out, length, deadline)
            else:
                _stream(response, expected, out, length=length, deadline=deadline)


def _cached(path, expected):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode):
        raise SupplierFileError("Unsafe cached STEP path")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        actual = os.fstat(stream.fileno())
        if not stat.S_ISREG(actual.st_mode) or not os.path.samestat(info, actual):
            raise SupplierFileError("Cached STEP was replaced")
        _stream(stream, expected)
    return True


def fetch(url: str, sha256: str, cache: Path, *, offline=False) -> Path:
    """Return a verified file. Offline reads never attempt DNS, create folders or change files."""
    host, path = _endpoint(url, sha256)
    if not isinstance(sha256, str) or not re.fullmatch("[a-f0-9]{64}", sha256):
        raise SupplierFileError("Expected a lowercase SHA-256")
    root = Path(cache)
    target = root / (sha256 + ".step")
    if root.is_symlink():
        raise SupplierFileError("Linked cache directory")
    try:
        if _cached(target, sha256):
            return target
        if offline:
            raise SupplierFileError("Verified STEP not cached (offline)")
        root.mkdir(parents=True, exist_ok=True)
        for attempt in range(_RETRIES + 1):
            # Each attempt starts with an empty file, including after a partial response.
            tmp = NamedTemporaryFile(dir=root, prefix=".supplier-", delete=False)
            staged = Path(tmp.name)
            try:
                try:
                    with tmp:
                        _download(host, path, sha256, tmp)
                        tmp.flush()
                        os.fsync(tmp.fileno())
                except ssl.SSLCertVerificationError as exc:
                    raise SupplierFileError("Supplier TLS verification failed") from exc
                except (OSError, http.client.HTTPException, _Transient) as exc:
                    if attempt == _RETRIES:
                        detail = str(exc) if isinstance(exc, _Transient) else type(exc).__name__
                        raise SupplierFileError(f"Supplier download failed: {detail}") from exc
                    time.sleep(2**attempt)
                    continue
                if not _cached(target, sha256):
                    os.replace(staged, target)
                return target
            finally:
                staged.unlink(missing_ok=True)
    except OSError as exc:
        raise SupplierFileError(f"STEP cache I/O failed: {exc}") from exc


def fetch_many(
    items: Mapping[str, tuple[str, str]], cache: Path, *, offline=False, workers=4
) -> tuple[dict[str, Path], dict[str, str]]:
    """Resolve ID -> (URL, SHA-256) in input order. Return (paths, errors) keyed by ID."""
    if type(workers) is not int or not 1 <= workers <= 16:
        raise SupplierFileError("Expected 1 to 16 download workers")
    paths, errors, jobs, by_id = {}, {}, {}, {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for key, pair in items.items():
            if (
                not isinstance(pair, (tuple, list))
                or len(pair) != 2
                or not all(isinstance(v, str) for v in pair)
            ):
                errors[key] = "Expected a URL and SHA-256"
                continue
            task = tuple(pair)
            if task not in jobs:
                jobs[task] = pool.submit(fetch, *task, cache, offline=offline)
            by_id[key] = jobs[task]
        for key, job in by_id.items():
            try:
                paths[key] = job.result()
            except SupplierFileError as exc:
                errors[key] = str(exc)
    return paths, {k: errors[k] for k in items if k in errors}
