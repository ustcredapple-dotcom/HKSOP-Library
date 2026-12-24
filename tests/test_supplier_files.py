import hashlib
import io
import json
import socket
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from hksop_library import supplier_files as sf

URL = "https://images.lbtek.com/mall/product/MT-AM1S5-FhKRRiCjB00Gm_onAHYq3e8iB8ms.STEP"
DATA = b"ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n"
SHA = hashlib.sha256(DATA).hexdigest()


class Response(io.BytesIO):
    def __init__(self, data=DATA, status=200, **headers):
        super().__init__(data)
        self.status = status
        self.getheader = headers.get


def connection(response):
    conn = Mock()
    conn.getresponse.return_value = response
    return conn


class SupplierTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name) / "cache"
        self.target = self.cache / (SHA + ".step")

    def test_catalog_endpoints(self):
        root = Path(__file__).resolve().parents[1] / "engineering"
        catalog = json.loads((root / "suppliers.json").read_text(encoding="utf-8"))
        for table in catalog.values():
            for item in table.values():
                if "cad_url" in item:
                    sf._endpoint(item["cad_url"], item.get("cad_sha256"))
        for url in (
            "https://images.lbtek.com/Fo8PS8dPQwFfHsyO5VY8riymF-Mo",
            "https://images.lbtek.com/uploads/files/data_file/BCX10613-A/BCX10613-A.STP",
            "https://media.thorlabs.com/globalassets/items/m/mt/mt1/mt1_m/2381-e0w.step?v=0123",
            "https://www.edmundoptics.de/document/download/493020",
        ):
            sf._endpoint(url)

    @patch.object(sf, "_connect")
    def test_hiwonder_exact_file_and_revision(self, connect):
        for url, expected in sf._HIWONDER.items():
            host, resource = sf._endpoint(url, expected)
            self.assertEqual(host, "drive.usercontent.google.com")
            self.assertEqual(f"https://{host}{resource}", url)
            for bad, digest in (
                (url, SHA),
                (url.replace("?id=", "?id=x"), expected),
                (url + "&confirm=t", expected),
            ):
                with self.assertRaises(sf.SupplierFileError):
                    sf.fetch(bad, digest, self.cache)
        connect.assert_not_called()

    @patch.object(sf, "_connect")
    def test_offline_and_cache_verification(self, connect):
        with self.assertRaisesRegex(sf.SupplierFileError, "offline"):
            sf.fetch(URL, SHA, self.cache, offline=True)
        self.assertFalse(self.cache.exists())
        connect.assert_not_called()
        connect.return_value = connection(Response())
        self.assertEqual(sf.fetch(URL, SHA, self.cache), self.target)
        self.assertEqual(self.target.read_bytes(), DATA)
        self.assertEqual(sf.fetch(URL, SHA, self.cache, offline=True), self.target)
        self.assertEqual(sf.fetch(URL, SHA, self.cache), self.target)
        self.target.write_bytes(DATA.replace(b"DATA", b"OTHER"))
        for mode in (True, False):
            with self.assertRaisesRegex(sf.SupplierFileError, "SHA-256"):
                sf.fetch(URL, SHA, self.cache, offline=mode)
        connect.assert_called_once()

    @patch.object(sf, "_connect")
    def test_reject_unsafe_urls_and_hashes_before_io(self, connect):
        for bad in (
            "file:///tmp/example.step",
            "http://images.lbtek.com/mall/product/model.step",
            "https://127.0.0.1/a.step",
            "https://[::1]/a.step",
            "https://[broken",
            URL.replace("images.lbtek.com", "images.lbtek.com.evil.invalid"),
            URL.replace("images.lbtek.com", "user:password@images.lbtek.com"),
            URL.replace("images.lbtek.com", "images.lbtek.com:8443"),
            URL.replace("product/", "product/%2e%2e/"),
            URL.replace("product/", "product/..%2F"),
            URL + "?redirect=https://127.0.0.1/",
            URL + "#x",
            URL + ".zip",
            URL + "\n",
            "https://media.thorlabs.com/globalassets/items/model.step?cookie=invalid",
        ):
            with self.subTest(bad=bad), self.assertRaises(sf.SupplierFileError):
                sf.fetch(bad, SHA, self.cache)
        for digest in ("../unsafe", SHA + "0", "F" * 64, "g" * 64, None):
            with self.assertRaises(sf.SupplierFileError):
                sf.fetch(URL, digest, self.cache)
        connect.assert_not_called()
        self.assertFalse(self.cache.exists())

    @patch.object(sf, "getproxies", return_value={})
    @patch.object(socket, "create_connection")
    def test_private_dns(self, connect, proxies):
        for ip in ("127.0.0.1", "10.0.0.1", "::1", "169.254.169.254", "::ffff:10.0.0.2"):
            with patch.object(socket, "getaddrinfo", return_value=[(None, (ip, 443))]):
                with self.assertRaisesRegex(sf.SupplierFileError, "Non-public"):
                    sf.fetch(URL, SHA, self.cache)
        connect.assert_not_called()

    @patch.object(sf, "_connect")
    def test_no_credentials_redirects_or_invalid_payloads(self, connect):
        for body in (
            b"version https://git-lfs.github.com/spec/v1\noid sha256:" + SHA.encode(),
            b"<html>Sign in</html>",
            b"PK\x03\x04archive",
            DATA[:30],
        ):
            connect.return_value = connection(Response(body))
            with self.assertRaises(sf.SupplierFileError):
                sf.fetch(URL, hashlib.sha256(body).hexdigest(), self.cache)
        for status in (206, 301, 302, 303, 307, 308, 401, 403, 404):
            c = connection(Response(status=status, Location="https://127.0.0.1/"))
            connect.return_value = c
            with self.assertRaisesRegex(sf.SupplierFileError, str(status)):
                sf.fetch(URL, SHA, self.cache)
            c.request.assert_called_once_with(
                "GET", "/" + URL.split("/", 3)[3], headers={"Accept-Encoding": "identity"}
            )
        connect.return_value = connection(Response())
        with self.assertRaisesRegex(sf.SupplierFileError, "SHA-256"):
            sf.fetch(URL, "0" * 64, self.cache)
        self.assertEqual(list(self.cache.iterdir()), [])

    @patch.object(sf, "_connect")
    def test_file_limits_and_tls_fail_closed(self, connect):
        for headers in (
            {"Content-Length": "nan"},
            {"Content-Length": "5000000000"},
            {"Content-Encoding": "gzip"},
        ):
            connect.return_value = connection(Response(**headers))
            with self.assertRaises(sf.SupplierFileError):
                sf.fetch(URL, SHA, self.cache)
        connect.return_value = connection(Response())
        with (
            patch.object(sf, "_MAX_BYTES", 5),
            self.assertRaisesRegex(sf.SupplierFileError, "size"),
        ):
            sf.fetch(URL, SHA, self.cache)
        connect.reset_mock()
        connect.side_effect = ssl.SSLCertVerificationError("invalid")
        with self.assertRaisesRegex(sf.SupplierFileError, "TLS"):
            sf.fetch(URL, SHA, self.cache)
        connect.assert_called_once()
        self.assertEqual(list(self.cache.iterdir()), [])

    @patch.object(sf.time, "sleep")
    @patch.object(sf, "_connect")
    def test_retry_truncated_stream_without_appending(self, connect, sleep):
        truncated = Response(DATA[:18], **{"Content-Length": str(len(DATA))})
        connect.side_effect = [
            connection(truncated),
            connection(Response(status=503)),
            connection(Response()),
        ]
        self.assertEqual(sf.fetch(URL, SHA, self.cache).read_bytes(), DATA)
        self.assertEqual(connect.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(list(self.cache.iterdir()), [self.target])

    @patch.object(sf, "_connect", side_effect=TimeoutError)
    def test_timeout_cleanup(self, connect):
        with patch.object(sf.time, "sleep"), self.assertRaises(sf.SupplierFileError):
            sf.fetch(URL, SHA, self.cache)
        self.assertEqual(connect.call_count, 3)
        self.assertEqual(list(self.cache.iterdir()), [])

    @patch.object(sf, "_connect")
    def test_batch_partial_deduplication(self, connect):
        connect.return_value = connection(Response())
        jobs = {"a": (URL, SHA), "b": (URL, SHA), "bad": (URL, "0"), "empty": (None, None)}
        ok, bad = sf.fetch_many(jobs, self.cache, workers=2)
        self.assertEqual(ok, {"a": self.target, "b": self.target})
        self.assertEqual(list(bad), ["bad", "empty"])
        self.assertEqual(sf.fetch_many(jobs, self.cache, offline=True), (ok, bad))
        connect.assert_called_once()
        with self.assertRaises(sf.SupplierFileError):
            sf.fetch_many({}, self.cache, workers=0)

    @patch.object(sf, "_connect")
    def test_linked_cache(self, connect):
        self.cache.mkdir()
        real = self.cache.parent / "original.step"
        real.write_bytes(DATA)
        self.target.symlink_to(real)
        with self.assertRaisesRegex(sf.SupplierFileError, "Unsafe"):
            sf.fetch(URL, SHA, self.cache)
        folder = self.cache.parent / "alias"
        folder.symlink_to(self.cache, target_is_directory=True)
        with self.assertRaisesRegex(sf.SupplierFileError, "Linked"):
            sf.fetch(URL, SHA, folder)
        self.assertEqual(real.read_bytes(), DATA)
        connect.assert_not_called()

    @patch.object(sf, "proxy_bypass", return_value=False)
    @patch.object(sf.http.client, "HTTPSConnection")
    def test_proxy_auth_is_not_forwarded(self, connection_type, bypass):
        with (
            patch.object(sf, "getproxies", return_value={"https": "http://user:secret@proxy"}),
            self.assertRaisesRegex(sf.SupplierFileError, "credential-free"),
        ):
            sf.fetch(URL, SHA, self.cache)
        connection_type.assert_not_called()
        with patch.object(sf, "getproxies", return_value={"https": "http://proxy:3128"}):
            connection_type.return_value.getresponse.return_value = Response()
            self.assertEqual(sf.fetch(URL, SHA, self.cache), self.target)
        connection_type.return_value.set_tunnel.assert_called_once_with("images.lbtek.com", 443)

    @patch.object(sf, "_connect")
    def test_no_cache_commit_when_install_fails(self, connect):
        connect.return_value = connection(Response())
        with (
            patch.object(sf.os, "replace", side_effect=OSError("storage error")),
            self.assertRaisesRegex(sf.SupplierFileError, "cache I/O"),
        ):
            sf.fetch(URL, SHA, self.cache)
        self.assertEqual(list(self.cache.iterdir()), [])
