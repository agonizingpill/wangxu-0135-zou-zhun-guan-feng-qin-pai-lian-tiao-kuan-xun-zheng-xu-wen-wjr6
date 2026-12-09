"""临时查阅范围的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class PermissionLeasesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-access-lease', {'code': 'ACL-A', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-access-lease', {'code': 'ACL-A'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'ACL-A', 'notice': 'NO-26', 'role_floor': 'viewer', 'begin': 900, 'expire': 1900, 'room': 'RIVER-CHOIR', 'signed': '当班领队串章'}
        payload['code'] = ' bad / internal '
        self.rejected('register-access-lease', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-access-lease')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-access-lease', {'code': 'ACL-A', 'notice': 'NO-26', 'role_floor': 'viewer', 'begin': 900, 'expire': 1900, 'room': 'RIVER-CHOIR', 'signed': '当班领队串章'}, 'duplicate_code')
        history = self.call('revisions-access-lease', {'code': 'ACL-A'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'ACL-A')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-access-lease', {'code': 'ACL-A', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-access-lease', {'code': 'ACL-A'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-access-lease', {'code': 'ACL-A', 'if_revision': 1})
        self.assertNotIn('ACL-A', [row['code'] for row in self.call('browse-access-lease')['items']])
        changes = self.call('revisions-access-lease', {'code': 'ACL-A'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-access-lease', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-access-lease', {'notice': 'NO-26'}, 'admin')['items']
        self.assertTrue(any(row['code'] == 'ACL-A' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-access-lease', {'code': 'ACL-A', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-access-lease', {'code': 'ACL-A'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-access-lease', {'code': 'ACL-A', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-access-lease', {'code': 'ACL-A'})['revisions']), 1)

    def test_room_lease_at_noon(self):
        result = self.call('permission-at-minute', {'notice': 'NO-26', 'at': 1200})
        self.assertEqual(result['status'], 'allowed')

    def test_expired_lease_blocks_document_before_notice_close(self):
        result = self.call('permission-at-minute', {'notice': 'NO-26', 'at': 1930})
        self.assertEqual(result['status'], 'denied')
