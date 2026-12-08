"""Explicit fake-key setup never sends inference or reads unrelated credentials."""
import os
from pathlib import Path
import tempfile
import unittest
from qa.rc_review.openrouter_local_key import store_verified_key


class LocalKeyTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'private';self.root.mkdir(mode=0o700)
        self.active=self.root/'openrouter-test-20261208.key'
        self.cap={'data':{'limit':5,'limit_remaining':5,'limit_reset':None,
                         'include_byok_in_limit':True,'is_management_key':False,'is_provisioning_key':False}}
        self.calls=[]
    def transport(self,method,url,key):
        self.assertEqual(method,'GET');self.assertTrue(url.endswith('/key'))
        self.calls.append(method);return self.cap
    def test_first_install_is_private_and_never_posts(self):
        result=store_verified_key(self.root,'sk-or-synthetic-test-key',self.transport)
        self.assertFalse(result['replaced']);self.assertEqual(self.calls,['GET'])
        self.assertEqual(self.active.stat().st_mode&0o777,0o600)
    def test_replacement_preserves_old_secret_and_does_not_return_new_secret(self):
        self.active.write_text('synthetic-old');self.active.chmod(0o600)
        result=store_verified_key(self.root,'sk-or-synthetic-test-key',self.transport)
        backup=list(self.root.glob('openrouter-previous-*.key'))
        self.assertTrue(result['backup_created']);self.assertEqual(len(backup),1)
        self.assertEqual(backup[0].read_text(),'synthetic-old');self.assertEqual(backup[0].stat().st_mode&0o777,0o600)
        self.assertEqual(self.active.read_text(),'sk-or-synthetic-test-key')
        self.assertNotIn('sk-or-',str(result))
    def test_wrong_cap_keeps_old_file_and_creates_no_candidate_or_backup(self):
        self.active.write_text('synthetic-old');self.active.chmod(0o600)
        self.cap['data']['limit']=25
        with self.assertRaises(ValueError):store_verified_key(self.root,'sk-or-synthetic-test-key',self.transport)
        self.assertEqual(self.active.read_text(),'synthetic-old')
        self.assertEqual(list(self.root.iterdir()),[self.active])
    def test_linked_public_or_invalid_input_is_rejected_before_network(self):
        self.active.symlink_to(self.root/'missing')
        with self.assertRaises(ValueError):store_verified_key(self.root,'sk-or-synthetic-test-key',self.transport)
        self.active.unlink();self.root.chmod(0o755)
        with self.assertRaises(ValueError):store_verified_key(self.root,'sk-or-synthetic-test-key',self.transport)
        self.root.chmod(0o700)
        with self.assertRaises(ValueError):store_verified_key(self.root,'not-a-key',self.transport)
        self.assertEqual(self.calls,[])
