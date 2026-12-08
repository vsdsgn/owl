"""Opt-in age encryption/decryption of synthetic route bundles.

Tests skip on platforms without age and age-keygen. No production key material
or user sessions are used; short-lived test keys remain under temp dir.
"""
import json
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_router import GOAL, fixtures
from workledger.router import route
from workledger.route_bundle import pack_route, verify_bundle, unpack_route
from workledger.route_crypto import encrypt_bundle, decrypt_bundle

AVAILABLE = bool(shutil.which('age') and shutil.which('age-keygen'))
CLI = [sys.executable, '-m', 'workledger.route_cli']


def local_key(root, name):
    key = root / (name + '.identity')
    subprocess.run(['age-keygen', '-o', str(key)], check=True, capture_output=True)
    key.chmod(0o600)
    public = subprocess.run(['age-keygen', '-y', str(key)],
                            check=True, capture_output=True, text=True).stdout.strip()
    assert public.startswith('age1')
    return key, public


def sample(root):
    source = fixtures(root)['moirai-chat']
    route_dir = root / 'source-route'
    route('moirai-chat', source, GOAL, 'owlpack', route_dir,
          allow_loss=['source-model'])
    archive = root / 'source.owlroute'
    pack_route(route_dir, archive)
    return source, route_dir, archive


@unittest.skipUnless(AVAILABLE, 'age CLI required')
class RouteAgeCryptoTests(unittest.TestCase):
    def test_independent_age_roundtrip_and_byte_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            key, public = local_key(root, 'recipient')
            source, route_dir, bundle = sample(root)
            crypt = root / 'handoff.owlroute.age'
            result = encrypt_bundle(bundle, crypt, [public])
            self.assertEqual(result['status'], 'encrypted')
            self.assertFalse(result['network_permitted'])
            self.assertNotIn(source.read_bytes(), crypt.read_bytes())
            self.assertNotIn(b'SYNTHETIC_PRIVATE_NONLIVE_CONTEXT', crypt.read_bytes())
            self.assertEqual(crypt.stat().st_mode & 0o077, 0)
            restored_bundle = root / 'received.owlroute'
            result = decrypt_bundle(crypt, restored_bundle, key)
            self.assertEqual(result['status'], 'decrypted_verified')
            self.assertEqual(restored_bundle.read_bytes(), bundle.read_bytes())
            destination = root / 'received-route'
            unpack_route(restored_bundle, destination)
            for item in route_dir.iterdir():
                self.assertEqual(item.read_bytes(), (destination / item.name).read_bytes())

    def test_wrong_key_and_tampering_never_publish_plaintext(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            correct, recipient = local_key(root, 'correct')
            wrong, _ = local_key(root, 'wrong')
            _, _, bundle = sample(root)
            crypt = root / 'secret.age'
            encrypt_bundle(bundle, crypt, [recipient])
            with self.assertRaises(ValueError):
                decrypt_bundle(crypt, root / 'never-created.owlroute', wrong)
            self.assertFalse((root / 'never-created.owlroute').exists())
            corrupted = root / 'corrupted.age'
            ciphertext = bytearray(crypt.read_bytes())
            ciphertext[-1] ^= 0x01
            corrupted.write_bytes(ciphertext)
            with self.assertRaises(ValueError):
                decrypt_bundle(corrupted, root / 'not-restored.owlroute', correct)
            self.assertFalse((root / 'not-restored.owlroute').exists())
            self.assertEqual(verify_bundle(bundle)['status'], 'verified')

    def test_reject_overwrite_invalid_recipient_and_weak_identity_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            key, public = local_key(root, 'recipient')
            _, _, bundle = sample(root)
            target = root / 'encrypted.age'
            with self.assertRaises(ValueError):
                encrypt_bundle(bundle, target, ['not-a-recipient'])
            self.assertFalse(target.exists())
            encrypt_bundle(bundle, target, [public])
            with self.assertRaises(FileExistsError):
                encrypt_bundle(bundle, target, [public])
            plaintext = root / 'plaintext.owlroute'
            plaintext.write_text('EXISTING')
            with self.assertRaises(FileExistsError):
                decrypt_bundle(target, plaintext, key)
            self.assertEqual(plaintext.read_text(), 'EXISTING')
            key.chmod(0o644)
            with self.assertRaisesRegex(ValueError, 'owner-only'):
                decrypt_bundle(target, root / 'not-written', key)
            self.assertFalse((root / 'not-written').exists())

    def test_multiple_recipient_keys_and_cli_execution(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            first_key, first = local_key(root, 'first')
            second_key, second = local_key(root, 'second')
            _, _, bundle = sample(root)
            target = root / 'two-recipients.age'
            result = subprocess.run(
                CLI + ['encrypt-bundle', str(bundle), str(target),
                       '--recipient', first, '--recipient', second],
                capture_output=True, text=True, check=True)
            response = json.loads(result.stdout)
            self.assertEqual(response['recipients'], 2)
            self.assertFalse(response['network_permitted'])
            result = subprocess.run(
                CLI + ['decrypt-bundle', str(target), str(root / 'second.owlroute'),
                       '--identity', str(second_key)],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout)['status'], 'decrypted_verified')
            self.assertEqual((root / 'second.owlroute').read_bytes(), bundle.read_bytes())


if __name__ == '__main__':
    unittest.main()
