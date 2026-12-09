"""排练通知簿的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class RehearsalNoticesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-notice', {'code': 'NO-26', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-notice', {'code': 'NO-26'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'NO-26', 'room': 'RIVER-CHOIR', 'edition': 26, 'audience': 'public', 'opens': 800, 'expires': 2200, 'title': 'December rehearsal permissions', 'publisher': '音乐周统筹'}
        payload['code'] = ' bad / internal '
        self.rejected('register-notice', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-notice')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-notice', {'code': 'NO-26', 'room': 'RIVER-CHOIR', 'edition': 26, 'audience': 'public', 'opens': 800, 'expires': 2200, 'title': 'December rehearsal permissions', 'publisher': '音乐周统筹'}, 'duplicate_code')
        history = self.call('revisions-notice', {'code': 'NO-26'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'NO-26')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-notice', {'code': 'NO-26', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-notice', {'code': 'NO-26'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-notice', {'code': 'NO-26', 'if_revision': 1})
        self.assertNotIn('NO-26', [row['code'] for row in self.call('browse-notice')['items']])
        changes = self.call('revisions-notice', {'code': 'NO-26'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-notice', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-notice', {'room': 'RIVER-CHOIR'}, 'admin')['items']
        self.assertTrue(any(row['code'] == 'NO-26' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-notice', {'code': 'NO-26', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-notice', {'code': 'NO-26'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-notice', {'code': 'NO-26', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-notice', {'code': 'NO-26'})['revisions']), 1)

    def test_after_hours_refuses_text(self):
        result = self.call('notice-status', {'code': 'NO-26', 'at': 2200})
        self.assertEqual(result['status'], 'outside_session')

    def test_session_exposes_current_revision_not_only_print_number(self):
        result = self.call('notice-status', {'code': 'NO-26', 'at': 1000})
        self.assertEqual(result['notice_revision'], 1)
        self.assertEqual(result['edition'], 26)
