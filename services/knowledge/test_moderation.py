from pathlib import Path
import tempfile
import unittest
import time
from unittest.mock import patch

import answers
import moderation
import server as app


class ModerationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        app.DATA = Path(self.temp.name)
        app.initialize()

    def tearDown(self):
        self.temp.cleanup()

    def call(self, method, path, body=None):
        return app.api(method, '/knowledge/api/' + path, body or {}, {})

    def configure(self, words):
        defaults = answers.defaults()
        return self.call('PUT', 'answer-settings', {
            'enabled': True, 'model': 'deepseek-flash', 'api_key': '',
            'system_prompt': defaults['system_prompt'], 'keyword_prompt': defaults['keyword_prompt'],
            'handoff_groups': {}, 'sensitive_words': words,
        })

    def test_image_review_toggle_validation_and_model_contract(self):
        kb = self.call('POST', 'bases', {'name': '图片审核'})['id']
        image = 'data:image/jpeg;base64,/9j/AA=='
        payload = {'kb_id': kb, 'image_data_urls': [image]}
        self.assertTrue(self.call('GET', 'moderation-settings')['image_moderation_enabled'])
        with self.assertRaises(app.Problem):
            self.call('PUT', 'moderation-settings', {'sensitive_words': [], 'image_moderation_enabled': 1})
        with self.assertRaises(app.Problem):
            self.call('POST', 'group-image-review', payload)
        self.call('PUT', 'answer-settings', {'enabled': True, 'model': 'deepseek-flash',
                  'api_key': 'test-key', 'system_prompt': answers.DEFAULT_PROMPT})
        with patch.object(answers, 'model_call', return_value='EXPLICIT') as model:
            for images in ([], [image, image], ['https://example.test/1']):
                with self.assertRaises(app.Problem):
                    self.call('POST', 'group-image-review', payload | {'image_data_urls': images})
            model.assert_not_called()
            self.assertEqual(self.call('POST', 'group-image-review', payload), {'verdict': 'EXPLICIT'})
            cfg, messages = model.call_args.args
            self.assertEqual(cfg['_thinking'], 'disabled')
            self.assertTrue(model.call_args.kwargs['allow_small_max_tokens'])
            self.assertEqual(messages[-1]['content'][1]['image_url'], {'url': image, 'detail': 'original'})
            for output in ('SOFT_PORN', 'SEXUAL_HINT', 'SAFE', 'UNKNOWN'):
                model.return_value = output
                self.assertEqual(self.call('POST', 'group-image-review', payload)['verdict'], output)
            model.return_value = 'not EXPLICIT'
            with self.assertRaises(app.Problem):
                self.call('POST', 'group-image-review', payload)
            model.side_effect = answers.ModelError('network_timeout')
            with self.assertRaises(app.Problem):
                self.call('POST', 'group-image-review', payload)
            self.call('PUT', 'moderation-settings', {'sensitive_words': [], 'image_moderation_enabled': False})
            self.configure([])
            self.assertFalse(self.call('GET', 'moderation-settings')['image_moderation_enabled'])
            model.reset_mock()
            with self.assertRaises(app.Problem):
                self.call('POST', 'group-image-review', payload)
            model.assert_not_called()
        with app.db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM answer_traces').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT count(*) FROM daily_queries').fetchone()[0], 0)

    def test_image_forward_only_uses_current_private_maintenance_admins(self):
        self.call('PUT','owner-notifications',{'enabled':True,'openids':['other-owner']})
        self.call('PUT','private-maintenance-settings',{'openids':['admin-one','admin-two']})
        self.assertEqual(self.call('POST','image-review-recipients')['openids'], ['admin-one','admin-two'])
        self.call('PUT','private-maintenance-settings',{'openids':['admin-two']})
        self.assertEqual(self.call('POST','image-review-recipients')['openids'], ['admin-two'])
        with self.assertRaises(app.Problem):
            self.call('PUT','moderation-settings',{'sensitive_words':[], 'image_forward_enabled':1})
        for key in ('image_forward_enabled', 'image_moderation_enabled'):
            config = dict(sensitive_words=[], image_forward_enabled=True, image_moderation_enabled=True)
            self.call('PUT','moderation-settings',config | {key:False})
            self.configure([])
            self.assertEqual(self.call('POST','image-review-recipients'), {'enabled':False,'openids':[]})

    def test_observation_stats_are_private_idempotent_and_separate_from_recalls(self):
        kb = self.call('POST', 'bases', {'name': '图片观察'})['id']
        item = {'event_id': 'e' * 64, 'observed': int(time.time()), 'group_key': 'b' * 12,
                'slot': 0, 'source': 'similar', 'score': 95, 'verdict': 'EXPLICIT'}
        data = {'kb_id': kb, 'events': [item, item | {'event_id': 'a' * 64, 'source': 'model',
                                                    'score': None, 'verdict': 'SAFE'}]}
        for label, key in [('SOFT_PORN', 'b'), ('SEXUAL_HINT', 'c')]:
            data['events'].append(item | {'event_id': key * 64, 'verdict': label, 'delivery': 'failed,sent'})
        for _ in range(2):
            self.assertTrue(self.call('POST', 'image-review-events', data)['recorded'])
        for bad in ({'source': 'exact'}, {'score': 94.99}, {'score': True}, {'source': 'invalid'}, {'delivery': 'private_id'},
                    {'group_key': 'https://invalid'}, {'verdict': 'ERROR'}):
            with self.assertRaises(app.Problem):
                self.call('POST', 'image-review-events', {'kb_id': kb, 'events': [item | bad]})
        stats = self.call('GET', 'image-review-events')
        self.assertEqual(stats['totals'], dict(total=4, flagged=3, explicit=1, soft_porn=1, sexual_hint=1,
                                              uncertain=0, errors=0,
                                              model=1, exact=0, similar=3, pending=0))
        self.assertEqual({row['verdict'] for row in stats['flagged']}, {'EXPLICIT', 'SOFT_PORN', 'SEXUAL_HINT'})
        self.assertEqual(stats['flagged'][0]['score'], 95)
        self.assertEqual(stats['flagged'][0]['delivery'], 'failed,sent')
        self.assertNotIn('event_id', stats['flagged'][0])
        self.assertEqual(self.call('GET', 'moderation-recalls')['total'], 0)
        with app.db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM answer_traces').fetchone()[0], 0)
            c.execute('UPDATE image_review_events SET observed=1')
        self.assertEqual(self.call('GET', 'image-review-events')['totals']['total'], 0)

    def test_split_window_defaults_and_persists_when_other_settings_change(self):
        self.assertEqual(self.call('GET','moderation-settings')['sensitive_split_seconds'],120)
        for seconds in (0,12,120):
            self.call('PUT','moderation-settings',{'sensitive_words':['abc'],'sensitive_split_seconds':seconds})
            self.configure(['abc'])
            self.assertEqual(self.call('GET','moderation-settings')['sensitive_split_seconds'],seconds)
        for bad in (False,-1,121,'12'):
            with self.assertRaises(app.Problem):
                self.call('PUT','moderation-settings',{'sensitive_words':[],'sensitive_split_seconds':bad})

    def test_cbz_is_default_and_admin_can_edit_or_disable_terms(self):
        self.assertEqual(self.call('GET', 'answer-settings')['sensitive_words'], answers.DEFAULT_SENSITIVE_WORDS)
        moderation_settings = self.call('GET', 'moderation-settings')
        self.assertFalse(moderation_settings['harassment_mute_enabled'])
        self.assertTrue(moderation_settings['impression_harassment_review_enabled'])
        self.assertEqual(moderation_settings['harassment_mute_threshold'], 3)
        self.assertEqual(moderation_settings['harassment_mute_duration_minutes'], 10)
        self.configure([' cbz ', 'CBZ', 'bad phrase'])
        self.assertEqual(self.call('GET', 'moderation-settings')['sensitive_words'], ['cbz', 'bad phrase'])
        self.configure([])
        self.assertEqual(self.call('GET', 'moderation-settings')['sensitive_words'], [])

    def test_sensitive_word_alternatives_expand_cartesian_products(self):
        pattern = '(A/B/C)(D/E)(F/G)'
        expected = [first + second + third
                    for first in 'ABC' for second in 'DE' for third in 'FG']
        self.assertEqual(moderation.expand_word_pattern(pattern), expected)
        self.assertEqual(len(moderation.expand_word_pattern('(A/B)(C/D)')), 4)
        self.configure([pattern, '(A/B)(C/D)'])
        settings = self.call('GET', 'moderation-settings')
        self.assertEqual(settings['sensitive_words'], [pattern, '(A/B)(C/D)'])
        self.assertEqual(settings['sensitive_word_expansions'][0], expected)
        self.assertEqual(len(settings['sensitive_word_expansions'][1]), 4)
        self.assertEqual(moderation.expand_word_pattern('射(你/)进去'), ['射你进去', '射进去'])
        self.assertEqual(moderation.expand_word_pattern(r'路径\/名字'), ['路径/名字'])

    def test_sensitive_word_alternative_syntax_and_expansion_are_bounded(self):
        for literal in ('(A/B', 'A/B', '(A///B)', '(A/(B/C))'):
            with self.subTest(literal=literal):
                self.assertEqual(moderation.expand_word_pattern(literal), [literal])
        with self.assertRaises(app.Problem):
            self.configure(['(A/B)' * 9])

    def test_dedicated_moderation_settings_update_preserves_answer_configuration(self):
        defaults = answers.defaults()
        self.assertTrue(defaults['impression_maintenance_enabled'])
        self.configure(['cbz'])
        result = self.call('PUT', 'moderation-settings', {
            'sensitive_words': ['(蛇/🐍)(精/米青)'], 'harassment_warning_enabled': False,
            'impression_harassment_review_enabled': False,
            'impression_maintenance_enabled': False})
        self.assertEqual(len(result['sensitive_word_expansions'][0]), 4)
        self.assertFalse(result['harassment_warning_enabled'])
        self.assertFalse(result['impression_harassment_recall_enabled'])
        self.assertFalse(result['impression_harassment_review_enabled'])
        self.assertFalse(result['impression_maintenance_enabled'])
        self.assertFalse(self.call('GET', 'moderation-settings')['impression_harassment_review_enabled'])
        self.assertFalse(self.call('GET', 'moderation-settings')['impression_maintenance_enabled'])
        self.assertEqual(self.call('GET', 'moderation-settings')['sensitive_words'], ['(蛇/🐍)(精/米青)'])
        self.assertTrue(self.call('GET', 'answer-settings')['enabled'])
        self.assertEqual(self.call('GET', 'answer-settings')['system_prompt'], defaults['system_prompt'])
        enabled = self.call('PUT', 'moderation-settings', {
            'sensitive_words': ['(蛇/🐍)(精/米青)'], 'impression_maintenance_enabled': True})
        self.assertTrue(enabled['impression_maintenance_enabled'])

    def test_auto_mute_settings_are_editable_and_persist_through_answer_settings(self):
        result = self.call('PUT', 'moderation-settings', {
            'sensitive_words': ['cbz'], 'harassment_mute_enabled': True,
            'impression_harassment_recall_enabled': True,
            'impression_maintenance_enabled': False,
            'harassment_mute_threshold': 5, 'harassment_mute_duration_minutes': 25,
        })
        self.assertTrue(result['harassment_mute_enabled'])
        self.assertTrue(result['impression_harassment_recall_enabled'])
        self.assertEqual(result['harassment_mute_threshold'], 5)
        self.assertEqual(result['harassment_mute_duration_minutes'], 25)

        answer_cfg = self.call('GET', 'answer-settings')
        answer_cfg['enabled'] = not answer_cfg['enabled']
        self.call('PUT', 'answer-settings', answer_cfg)
        self.assertEqual(self.call('GET', 'moderation-settings')['harassment_mute_enabled'], True)
        self.assertTrue(self.call('GET', 'moderation-settings')['impression_harassment_recall_enabled'])
        self.assertFalse(self.call('GET', 'moderation-settings')['impression_maintenance_enabled'])
        self.assertEqual(self.call('GET', 'moderation-settings')['harassment_mute_threshold'], 5)
        self.assertEqual(self.call('GET', 'moderation-settings')['harassment_mute_duration_minutes'], 25)
        self.assertTrue(self.call('GET', 'moderation-settings')['impression_harassment_review_enabled'])

    def test_auto_mute_settings_reject_invalid_values(self):
        base = {'sensitive_words': []}
        for field, values in (
            ('harassment_mute_enabled', [1, 'true']),
            ('impression_harassment_recall_enabled', [1, 'true']),
            ('impression_harassment_review_enabled', [1, 'true']),
            ('impression_maintenance_enabled', [1, 'true']),
            ('harassment_mute_threshold', [True, 0, 21]),
            ('harassment_mute_duration_minutes', [True, 0, 1441]),
        ):
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(app.Problem) as ctx:
                        self.call('PUT', 'moderation-settings', base | {field: value})
                    self.assertEqual(ctx.exception.status, 400)

    def test_triggered_reports_are_deduplicated_and_include_legacy_recall_counts(self):
        payload = {'event_hash': 'a' * 64, 'terms': ['cbz', 'word']}
        self.call('POST', 'moderation-recalls', payload)
        self.call('POST', 'moderation-recalls', payload)
        self.call('POST', 'moderation-recalls', {'event_hash': 'b' * 64, 'terms': ['cbz']})
        self.assertEqual(self.call('GET', 'moderation-recalls'), {
            'total': 2, 'by_word': [{'word': 'cbz', 'count': 2}, {'word': 'word', 'count': 1}],
            'pending_candidates': 0})

    def test_history_pages_include_legacy_hits_once_per_event(self):
        with app.db() as c:
            for i in range(51):
                moderation.record(c, {'event_hash': f'{i:064x}', 'terms':['a','b']}, app.now())
        def page(n):
            return app.api('GET', '/knowledge/api/moderation-recalls', {}, {'page':[str(n)]})['history']
        self.assertEqual(len(page(1)), 50)
        self.assertEqual(len(page(2)), 1)
        self.assertEqual(page(2)[0]['terms'], ['a','b'])
        self.assertIsNone(page(1)[0]['trace_id'])
        with self.assertRaises(app.Problem):
            page(-1)

    def test_moderation_trigger_creates_one_admin_trace_with_message_context(self):
        kb_id = self.call('POST', 'bases', {'name': '撤回 Trace 测试'})['id']
        payload = {
            'event_hash': '9' * 64, 'terms': ['cbz'], 'candidates': ['新短语'],
            'trace_meta': {'kb_id': kb_id, 'group_id': 'group_1', 'user_id': 'user_2',
                           'message_id': 'message.3', 'content': '有人发了 cbz', 'fragment_ids':['message.2','message.3']},
        }
        first = self.call('POST', 'moderation-recalls', payload)
        with app.db() as c:
            self.assertEqual(moderation.word_history(c)[0]['trace_id'], first['trace_id'])
        second = self.call('POST', 'moderation-recalls', payload)
        self.assertEqual(first['trace_id'], second['trace_id'])
        listed = app.api('GET', '/knowledge/api/traces', {}, {'mode': ['moderation']})
        self.assertEqual(listed['total'], 1)
        self.assertEqual(listed['items'][0]['id'], first['trace_id'])
        with app.db() as c:
            row = c.execute('SELECT * FROM answer_traces WHERE id=?', (first['trace_id'],)).fetchone()
            self.assertEqual(row['mode'], 'moderation')
            self.assertEqual(row['reason'], 'sensitive_word_triggered')
            self.assertEqual(row['origin'], 'qq_group')
            self.assertEqual(row['group_id'], 'group_1')
            self.assertEqual(row['user_id'], 'user_2')
            self.assertEqual(row['delivery'], 'not_applicable')
            self.assertEqual(row['question'], '有人发了 cbz')
            import json
            details = json.loads(row['details'])
            self.assertEqual(details['moderation']['message_id'], 'message.3')
            self.assertEqual(details['moderation']['fragment_ids'],['message.2','message.3'])
            self.assertEqual(details['moderation']['terms'], ['cbz'])
            self.assertEqual(details['moderation']['candidates'], ['新短语'])
            self.assertEqual(c.execute("SELECT count(*) FROM answer_traces WHERE mode='moderation'").fetchone()[0], 1)

    def test_candidates_are_idempotent_and_approval_adds_sensitive_word(self):
        payload = {'event_hash': 'c' * 64, 'terms': ['和你做爱'], 'candidates': ['和你做爱']}
        self.call('POST', 'moderation-recalls', payload)
        self.call('POST', 'moderation-recalls', payload)
        self.assertEqual(self.call('GET', 'moderation-candidates')['items'][0]['hit_count'], 1)
        self.call('POST', 'moderation-candidates', {'term': '和你做爱', 'decision': 'approve'})
        self.assertIn('和你做爱', self.call('GET', 'moderation-settings')['sensitive_words'])
        self.assertEqual(self.call('GET', 'moderation-candidates')['items'], [])
        self.assertEqual(self.call('GET', 'moderation-recalls')['pending_candidates'], 0)

    def test_approving_candidate_already_covered_by_variant_does_not_duplicate_rule(self):
        self.configure(['(A/B)'])
        self.call('POST', 'moderation-recalls', {
            'event_hash': 'f' * 64, 'terms': ['B'], 'candidates': ['B']})
        self.call('POST', 'moderation-candidates', {'term': 'B', 'decision': 'approve'})
        self.assertEqual(self.call('GET', 'moderation-settings')['sensitive_words'], ['(A/B)'])

    def test_rejected_candidates_stay_out_of_sensitive_words(self):
        self.call('POST', 'moderation-recalls', {
            'event_hash': 'd' * 64, 'terms': ['乱讲'], 'candidates': ['乱讲']})
        self.call('POST', 'moderation-candidates', {'term': '乱讲', 'decision': 'reject'})
        self.assertNotIn('乱讲', self.call('GET', 'moderation-settings')['sensitive_words'])
        self.assertEqual(self.call('GET', 'moderation-candidates')['items'], [])

    def test_invalid_terms_and_event_ids_are_rejected(self):
        with self.assertRaises(app.Problem) as ctx:
            self.configure(['x' * 81])
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(app.Problem) as ctx:
            self.call('POST', 'moderation-recalls', {'event_hash': 'bad', 'terms': ['cbz']})
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(app.Problem) as ctx:
            self.call('POST', 'moderation-recalls', {'event_hash': 'c' * 64, 'terms': []})
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(app.Problem) as ctx:
            self.call('POST', 'moderation-recalls', {
                'event_hash': 'e' * 64, 'terms': ['ok'], 'candidates': ['x' * 81]})
        self.assertEqual(ctx.exception.status, 400)


if __name__ == '__main__':
    unittest.main()
