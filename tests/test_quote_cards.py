"""排练答复引用卡的持久状态、脏输入及在线操作。"""
from tests.setup_case import Scenario


class QuoteCardsTests(Scenario):
    def test_seed_does_not_replace_live_revision(self):
        from app import seed
        self.call('withdraw-quote-card', {'code': 'CARD-2', 'if_revision': 1})
        seed(self.path)
        record = self.call('get-quote-card', {'code': 'CARD-2'})
        self.assertEqual((record['revision'], record['withdrawn']), (2, 1))

    def test_dirty_key_rejected(self):
        payload = {'code': 'CARD-2', 'question': 'Q-11', 'clause': 'CL-17', 'grant': 'ACL-A', 'known_notice': 1, 'known_grant': 1, 'known_clause': 1, 'known_question': 1}
        payload['code'] = ' bad / internal '
        self.rejected('register-quote-card', payload, 'invalid_field')
        self.assertEqual(len(self.call('browse-quote-card')['items']), 1)

    def test_duplicate_code_keeps_original_history(self):
        self.rejected('register-quote-card', {'code': 'CARD-2', 'question': 'Q-11', 'clause': 'CL-17', 'grant': 'ACL-A', 'known_notice': 1, 'known_grant': 1, 'known_clause': 1, 'known_question': 1}, 'duplicate_code')
        history = self.call('revisions-quote-card', {'code': 'CARD-2'})['revisions']
        self.assertEqual([r['action'] for r in history], ['registered'])
        self.assertEqual(history[0]['snapshot']['code'], 'CARD-2')

    def test_old_writer_cannot_replace_current_state(self):
        self.rejected('revise-quote-card', {'code': 'CARD-2', 'if_revision': 2}, 'stale_revision')
        self.assertEqual(self.call('get-quote-card', {'code': 'CARD-2'})['revision'], 1)

    def test_withdrawal_changes_online_list_but_preserves_history(self):
        self.call('withdraw-quote-card', {'code': 'CARD-2', 'if_revision': 1})
        self.assertNotIn('CARD-2', [row['code'] for row in self.call('browse-quote-card')['items']])
        changes = self.call('revisions-quote-card', {'code': 'CARD-2'})['revisions']
        self.assertEqual([(r['revision'], r['snapshot']['withdrawn']) for r in changes], [(2, 1), (1, 0)])

    def test_unknown_filter_is_not_silently_ignored(self):
        self.rejected('browse-quote-card', {'star_meter': 1}, 'unknown_fields')
        results = self.call('browse-quote-card', {'question': 'Q-11'}, 'admin')['items']
        self.assertTrue(any(row['code'] == 'CARD-2' for row in results))

    def test_reviewer_permissions(self):
        self.rejected('withdraw-quote-card', {'code': 'CARD-2', 'if_revision': 1}, 'forbidden', 'viewer')
        self.assertEqual(self.call('get-quote-card', {'code': 'CARD-2'}, 'admin')['withdrawn'], 0)

    def test_noop_does_not_advance_revision(self):
        record = self.call('revise-quote-card', {'code': 'CARD-2', 'if_revision': 1})
        self.assertEqual(record['revision'], 1)
        self.assertEqual(len(self.call('revisions-quote-card', {'code': 'CARD-2'})['revisions']), 1)

    def test_direct_low_role_clause_lookups_are_forbidden(self):
        self.rejected('get-clause', {'code':'CL-17'}, 'forbidden','viewer')
        self.rejected('browse-clause', {}, 'forbidden','viewer')
        self.rejected('revisions-clause', {'code':'CL-17'}, 'forbidden','operator')

    def test_changed_permissions_do_not_return_previous_answer(self):
        self.call('revise-access-lease', {'code':'ACL-A','if_revision':1,'role_floor':'admin'})
        body = {'code':'CARD-2','at':1200,'follow':'when'}
        response = self.call('revalidate-quote-card', body,'viewer')
        self.assertEqual(response, {'status':'citation_expired','quote':None,'page':None})
        question = self.call('follow-rehearsal-question', {'code':'Q-11','at':1200,'follow':'when'},'viewer')
        self.assertIsNone(question['answer'])

    def test_current_grant_and_clause_revalidate(self):
        result = self.call('revalidate-quote-card', {'code': 'CARD-2', 'at': 1200, 'follow': 'when'})
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['page'], 3)
