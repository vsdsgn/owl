"""Public export guard must not need embedded private infrastructure literals."""
from pathlib import Path
import tempfile
import unittest

from ops.build_public_preview import _checked_bytes


class PublicationAddressGuardTests(unittest.TestCase):
    def check(self, value):
        with tempfile.TemporaryDirectory(prefix='owl-publication-guard-') as name:
            path=Path(name)/'sample.txt';path.write_text(value)
            return _checked_bytes(path)

    def test_actual_network_addresses_rejected_without_echoing_value(self):
        for address in ('1.2.3.4','10.0.0.7','192.168.0.7'):
            with self.subTest(address=address), self.assertRaises(ValueError) as error:
                self.check('Endpoint: '+address)
            self.assertIn('network address',str(error.exception))
            self.assertNotIn(address,str(error.exception))

    def test_documentation_and_loopback_addresses_are_inert_allowed_examples(self):
        for address in ('192.0.2.10','198.51.100.10','203.0.113.10','127.0.0.1','0.0.0.0'):
            with self.subTest(address=address):
                self.assertEqual(self.check(address),address.encode())

    def test_versions_and_invalid_addresses_are_not_misclassified(self):
        for value in ('Python 3.11.16','gitleaks v8.30.1','999.999.999.999'):
            self.assertEqual(self.check(value),value.encode())

    def test_existing_personal_email_guard_still_refuses_without_echo(self):
        address='person@example.invalid'
        with self.assertRaisesRegex(ValueError,'non-fixture email') as error:
            self.check(address)
        self.assertNotIn(address,str(error.exception))
