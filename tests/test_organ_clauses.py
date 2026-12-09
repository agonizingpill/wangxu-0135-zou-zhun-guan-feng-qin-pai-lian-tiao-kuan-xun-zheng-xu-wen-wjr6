"""分段证据索引的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class OrganClausesTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-clause', {'code': 'CL-17', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-clause', {'code': 'CL-17'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'CL-17', 'notice': 'NO-26', 'anchor': 'A-1', 'page': 3, 'topic': 'console access rehearsal hour', 'text': 'The south console opens for rehearsal at 14:30 after the hall keeper signs.', 'notice_seen': 1, 'witness': '原件第 3 页签阅'}
        payload['code'] = ' bad / internal '
        self.rejected('register-clause', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-clause')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-clause', {'code': 'CL-17', 'notice': 'NO-26', 'anchor': 'A-1', 'page': 3, 'topic': 'console access rehearsal hour', 'text': 'The south console opens for rehearsal at 14:30 after the hall keeper signs.', 'notice_seen': 1, 'witness': '原件第 3 页签阅'}, 'duplicate_code')
        history = self.call('revisions-clause', {'code': 'CL-17'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'CL-17')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-clause', {'code': 'CL-17', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-clause', {'code': 'CL-17'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-clause', {'code': 'CL-17', 'if_revision': 1})
        self.assertNotIn('CL-17', [row['code'] for row in self.call('browse-clause')['items']])
        changes = self.call('revisions-clause', {'code': 'CL-17'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-clause', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-clause', {'notice': 'NO-26'}, 'admin')['items']
        self.assertTrue(any(row['code'] == 'CL-17' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-clause', {'code': 'CL-17', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-clause', {'code': 'CL-17'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-clause', {'code': 'CL-17', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-clause', {'code': 'CL-17'})['revisions']), 1)

    def test_query_returns_current_page(self):
        result = self.call('find-rehearsal-clause', {'query': 'console at 14:30', 'at': 1200, 'room': 'RIVER-CHOIR'})
        self.assertEqual(result['status'], 'evidence')

    def test_unrelated_topic_abstains(self):
        result = self.call('find-rehearsal-clause', {'query': 'restaurant coupons', 'at': 1200, 'room': 'RIVER-CHOIR'})
        self.assertEqual(result['status'], 'no_citable_clause')
