"""Inert single-file .owlroute bundle roundtrip and hostile archive tests."""
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests.test_router import GOAL, fixtures
from workledger import route_bundle
from workledger.portable import canonical, digest
from workledger.router import route, verify
from workledger.route_bundle import pack_route, unpack_route, verify_bundle

CLI = [sys.executable, '-m', 'workledger.route_cli']


def rewrite_zip(source, dest, mutation):
    with zipfile.ZipFile(source) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    mutation(parts)
    with zipfile.ZipFile(dest, 'w', compression=zipfile.ZIP_STORED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)


def tamper_source(route_dir):
    path = route_dir / 'source.original'
    original = json.loads(path.read_bytes())
    original['messages'][0]['content'] = 'tampered synthetic content'
    path.write_bytes(canonical(original))


class RouteBundleTests(unittest.TestCase):
    def test_archive_roundtrips_all_54_text_routes_with_exact_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            paths = fixtures(root)
            for source in paths:
                for target in ('owlpack', 'moirai-chat', 'request-openai',
                               'request-openrouter', 'request-anthropic', 'request-gemini'):
                    with self.subTest(source=source, target=target):
                        prefix = source + '_' + target
                        route_dir = root / ('route_' + prefix)
                        archive = root / (prefix + '.owlroute')
                        restored = root / ('restored_' + prefix)
                        route(source, paths[source], GOAL, target, route_dir,
                              model=None if target == 'owlpack' else 'fixture-model',
                              allow_loss=['source-model','source-metadata',
                                          'source-controls','target-goal'])
                        result = pack_route(route_dir, archive)
                        self.assertFalse(result['native_resume_verified'])
                        self.assertEqual(archive.stat().st_mode & 0o077, 0)
                        self.assertEqual(verify_bundle(archive)['status'], 'verified')
                        unpack_route(archive, restored)
                        self.assertEqual(verify(restored)['status'], 'verified')
                        self.assertEqual({p.name for p in route_dir.iterdir()},
                                         {p.name for p in restored.iterdir()})
                        for file in route_dir.iterdir():
                            self.assertEqual(file.read_bytes(),
                                             (restored / file.name).read_bytes())
                            self.assertEqual((restored / file.name).stat().st_mode & 0o077, 0)
                        self.assertEqual(restored.stat().st_mode & 0o077, 0)

    def test_reproducible_archive_bytes_and_exclusive_names(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixtures(root)['moirai-chat']
            route('moirai-chat', source, GOAL, 'owlpack', root / 'route',
                  allow_loss=['source-model'])
            p1, p2 = root / 'one.owlroute', root / 'two.owlroute'
            pack_route(root / 'route', p1)
            pack_route(root / 'route', p2)
            self.assertEqual(p1.read_bytes(), p2.read_bytes())
            with self.assertRaises(FileExistsError):
                pack_route(root / 'route', p1)
            with self.assertRaises(FileExistsError):
                unpack_route(p1, root / 'route')
            self.assertEqual(verify_bundle(p1)['status'], 'verified')

    def racing_reader(self, route_dir, trigger, *, after_read=False):
        """Tamper source.original before or after one selected file read."""
        real_read = route_bundle._regular_bytes
        fired = []

        def read(path, limit):
            if Path(path).name == trigger and not fired:
                fired.append(path)
                if after_read:
                    original_bytes = real_read(path, limit)
                    tamper_source(route_dir)
                    return original_bytes
                tamper_source(route_dir)
            return real_read(path, limit)
        return read, fired

    def test_pack_route_rejects_source_changed_before_snapshot_read(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixtures(root)['moirai-chat']
            route_dir = root / 'route'
            route('moirai-chat', source, GOAL, 'owlpack', route_dir,
                  allow_loss=['source-model'])
            target = root / 'race.owlroute'
            reader, fired = self.racing_reader(route_dir, 'source.original')
            with mock.patch.object(route_bundle, '_regular_bytes', reader):
                with self.assertRaises(ValueError):
                    pack_route(route_dir, target)
            self.assertTrue(fired)
            self.assertFalse(target.exists())

    def test_pack_route_publishes_snapshot_when_source_changes_after_read(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixtures(root)['moirai-chat']
            route_dir = root / 'route'
            route('moirai-chat', source, GOAL, 'owlpack', route_dir,
                  allow_loss=['source-model'])
            verified_source = (route_dir / 'source.original').read_bytes()
            target = root / 'late.owlroute'
            reader, fired = self.racing_reader(route_dir, 'source.original', after_read=True)
            with mock.patch.object(route_bundle, '_regular_bytes', reader):
                pack_route(route_dir, target)
            self.assertTrue(fired)
            with zipfile.ZipFile(target) as archive:
                self.assertEqual(archive.read('source.original'), verified_source)
            self.assertEqual(verify_bundle(target)['status'], 'verified')

    def test_reject_traversal_suspicious_symlink_and_bad_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixtures(root)['moirai-chat']
            route('moirai-chat', source, GOAL, 'owlpack', root / 'route',
                  allow_loss=['source-model'])
            baseline = root / 'baseline.owlroute'
            pack_route(root / 'route', baseline)
            cases = {
                'traversal': lambda parts: parts.update({'../escaped.txt': b'evil'}),
                'absolute': lambda parts: parts.update({'/tmp/injected': b'evil'}),
                'unknown': lambda parts: parts.update({'unknown.json': b'evil'}),
                'data': lambda parts: parts.__setitem__(
                    'source.original', b'synthetic-tampered-payload'),
                'manifest': lambda parts: parts.__setitem__(
                    'bundle-manifest.json', b'{"schema":"wrong"}'),
            }
            for name, mutate in cases.items():
                with self.subTest(name=name):
                    corrupted = root / (name + '.owlroute')
                    rewrite_zip(baseline, corrupted, mutate)
                    with self.assertRaises(ValueError):
                        verify_bundle(corrupted)
                    output = root / ('output-' + name)
                    with self.assertRaises(ValueError):
                        unpack_route(corrupted, output)
                    self.assertFalse(output.exists())
            # A valid manifest SHA is not source authenticity; validate inner route too.
            def reseal(parts):
                original = json.loads(parts['source.original'])
                original['messages'][0]['content'] = 'tampered synthetic content'
                raw = canonical(original)
                parts['source.original'] = raw
                manifest = json.loads(parts['bundle-manifest.json'])
                manifest['files']['source.original'] = {'sha256': digest(raw), 'size': len(raw)}
                parts['bundle-manifest.json'] = canonical(manifest)
            forged = root / 'resealed.owlroute'
            rewrite_zip(baseline, forged, reseal)
            with self.assertRaises(ValueError):
                verify_bundle(forged)

    def test_reject_duplicate_zip_entries_and_native_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixtures(root)['moirai-chat']
            route('moirai-chat', source, GOAL, 'owlpack', root / 'route',
                  allow_loss=['source-model'])
            baseline = root / 'baseline.owlroute'
            pack_route(root / 'route', baseline)
            duplicate = root / 'duplicate.owlroute'
            with zipfile.ZipFile(baseline) as original, zipfile.ZipFile(duplicate, 'w') as out:
                for info in original.infolist():
                    out.writestr(info.filename, original.read(info.filename))
                out.writestr('READY.json', b'evil')
            with self.assertRaises(ValueError):
                verify_bundle(duplicate)
            symlink = root / 'link.owlroute'
            symlink.symlink_to(baseline)
            with self.assertRaises(ValueError):
                verify_bundle(symlink)

    def test_cli_verify_archive_without_network_and_extract(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            input_file = fixtures(root)['moirai-chat']
            run = subprocess.run(CLI + ['convert','moirai-chat',str(input_file),
                GOAL,'owlpack',str(root/'route'),'--allow-loss','source-model'],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(run.stdout)['status'], 'staged_verified_offline')
            for args in (['pack-route',str(root/'route'),str(root/'handoff.owlroute')],
                         ['verify-bundle',str(root/'handoff.owlroute')],
                         ['unpack-route',str(root/'handoff.owlroute'),str(root/'copy')]):
                out = subprocess.run(CLI + args, capture_output=True, text=True, check=True)
                self.assertFalse(json.loads(out.stdout)['network_permitted'])
            self.assertEqual(verify(root/'copy')['status'], 'verified')


if __name__ == '__main__':
    unittest.main()
