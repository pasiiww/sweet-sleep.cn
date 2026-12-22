from datetime import datetime
import json
import time
import unittest
from unittest.mock import patch

import annual
import answers
import learning
import server as app
import test_learning


class AnnualTests(unittest.TestCase):
    setUp = test_learning.LearningTests.setUp
    tearDown = test_learning.LearningTests.tearDown
    api = test_learning.LearningTests.api
    event = test_learning.LearningTests.event

    def recap(self, **extra):
        return self.api('POST', 'annual-summary', dict(
            kb_id=self.kb, group_id='group001', user_id='visitor1') | extra)

    def test_enable_backfill_scope_expiry_and_dedup(self):
        self.event('1', '旧消息', member='visitor1')
        self.event('2', '另一个群', member='visitor1', group='group002')
        self.assertFalse(self.recap()['ok'])
        with app.db() as c:
            annual.enable(c, self.kb, 'group001')
            annual.enable(c, self.kb, 'group001')
        for _ in range(2):
            self.event('3', '新消息', member='visitor1')
        self.event('4', '/年度总结', member='visitor1')
        self.event('5', '不留', group='group002')
        with app.db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM annual_messages').fetchone()[0], 2)
            for age in (365, 367):
                annual.observe(c, self.kb, 'group001', 'visitor1', time.time()-age*86400, str(age), str(age))
            learning.cleanup(c)
            self.assertEqual({r[0] for r in c.execute('SELECT content FROM annual_messages')},
                             {'旧消息', '新消息', '365'})

    def test_midnight_year_isolation_masking_and_hidden_trace(self):
        start = datetime(2026, 1, 1, tzinfo=annual.CST).timestamp()
        with app.db() as c:
            annual.enable(c, self.kb, 'group001')
            annual.enable(c, self.kb, 'group002')
            for i, (group, member, offset, text) in enumerate([
                    ('group001', 'visitor1', -1, '去年'),
                    ('group001', 'visitor1', 0, '自己的发言 13812345678'),
                    ('group001', 'visitor2', 1, '别人的话'),
                    ('group002', 'visitor1', 2, '别的群')]):
                annual.observe(c, self.kb, group, member, start+offset, str(i), text)
        with patch.object(time, 'time', return_value=start+1000), patch.object(
                answers, '_model_call', return_value='{"summary":"回顾"}') as model:
            result = self.recap()
            self.assertTrue(result['ok'])
            self.assertIn('共 1 条', result['answer'])
            data = model.call_args.args[1][1]['content']
            self.assertIn('自己的发言', data)
            for word in ('去年', '别人的话', '别的群', 'visitor1', '13812345678'):
                self.assertNotIn(word, data)
            trace = self.api('GET', 'traces/' + result['trace_id'])
            self.assertNotIn('自己的发言', json.dumps(trace, ensure_ascii=False))
            self.assertFalse(self.recap(user_id='empty')['ok'])
            self.assertTrue(self.recap()['ok'])
            model.assert_called_once()
            self.assertTrue(self.recap(year=2025)['ok'])
            self.assertIn('去年', model.call_args.args[1][1]['content'])

    def test_all_parts_and_failed_retry(self):
        now = datetime(2026, 9, 15, tzinfo=annual.CST).timestamp()
        with app.db() as c:
            annual.enable(c, self.kb, 'group001')
            for i in range(5):
                annual.observe(c, self.kb, 'group001', 'visitor1', now-10+i, str(i), f'第{i}段'+'z'*70)
        with patch.object(time, 'time', return_value=now), patch.object(annual, 'PART_BYTES', 110), patch.object(
                answers, '_model_call', side_effect=['小结0', answers.ModelError('offline'),
                '小结1', '小结2', '小结3', '小结4', '完整总结']) as model:
            self.assertFalse(self.recap()['ok'])
            self.assertIn('完整总结', self.recap()['answer'])
            inputs = [call.args[1][1]['content'] for call in model.call_args_list]
            for i in range(5):
                self.assertIn(f'第{i}段', ''.join(inputs))
                self.assertIn(f'小结{i}', inputs[-1])
            self.assertEqual(''.join(inputs).count('第0段'), 1)
