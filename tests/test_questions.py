"""排练短会话的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class QuestionsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-question', {'code': 'Q-11', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-question', {'code': 'Q-11'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'Q-11', 'room': 'RIVER-CHOIR', 'topic': 'rehearsal console', 'speaker': 'guest', 'last_query': 'hours', 'context_window': 1200, 'session_end': 1400}
        payload['code'] = ' bad / internal '
        self.rejected('register-question', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-question')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-question', {'code': 'Q-11', 'room': 'RIVER-CHOIR', 'topic': 'rehearsal console', 'speaker': 'guest', 'last_query': 'hours', 'context_window': 1200, 'session_end': 1400}, 'duplicate_code')
        history = self.call('revisions-question', {'code': 'Q-11'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'Q-11')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-question', {'code': 'Q-11', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-question', {'code': 'Q-11'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-question', {'code': 'Q-11', 'if_revision': 1})
        self.assertNotIn('Q-11', [row['code'] for row in self.call('browse-question')['items']])
        changes = self.call('revisions-question', {'code': 'Q-11'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-question', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-question', {'room': 'RIVER-CHOIR'}, 'admin')['items']
        self.assertTrue(any(row['code'] == 'Q-11' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-question', {'code': 'Q-11', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-question', {'code': 'Q-11'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-question', {'code': 'Q-11', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-question', {'code': 'Q-11'})['revisions']), 1)

    def test_short_follow_uses_topic_and_room(self):
        result = self.call('follow-rehearsal-question', {'code': 'Q-11', 'follow': 'when', 'at': 1200})
        self.assertEqual(result['status'], 'cited')

    def test_expired_conversation_context_is_not_reused(self):
        result = self.call('follow-rehearsal-question', {'code': 'Q-11', 'follow': 'when', 'at': 1400})
        self.assertEqual(result['status'], 'clarify_room')
