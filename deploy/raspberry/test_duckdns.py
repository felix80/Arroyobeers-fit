from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse
import duckdns

TOKEN = "test-token-not-a-real-credential"


class DuckDNSTests(unittest.TestCase):
    def test_domain_validation(self):
        self.assertEqual(duckdns.normalize_domain("Arroyobeers-fit.DuckDNS.org"), "arroyobeers-fit")
        for value in ("https://example.com", "abc,def", "x.duckdns.org.evil", "-bad", ""):
            with self.assertRaises(ValueError):
                duckdns.normalize_domain(value)

    def test_private_file_and_rotation(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "duckdns.json"
            duckdns.save_config("example", TOKEN, path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(duckdns.read_config(path), ("example", TOKEN))
            duckdns.save_config("different", TOKEN, path)
            self.assertEqual(duckdns.read_config(path)[0], "different")
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                duckdns.read_config(path)

    def test_update(self):
        opener = MagicMock()
        response = opener.open.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b"OK\n"
        self.assertTrue(duckdns.update("example", TOKEN, opener))
        request = urlparse(opener.open.call_args.args[0])
        self.assertEqual((request.scheme, request.netloc), ("https", "www.duckdns.org"))
        self.assertEqual(parse_qs(request.query), {"domains": ["example"], "token": [TOKEN]})
        response.read.return_value = b"KO"
        self.assertFalse(duckdns.update("example", TOKEN, opener))
        opener.open.side_effect = OSError("fake URL with secret")
        self.assertFalse(duckdns.update("example", TOKEN, opener))

    def test_redirect_denied(self):
        self.assertIsNone(duckdns.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com"))


if __name__ == "__main__":
    unittest.main()
