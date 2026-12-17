import json
import sqlite3
import time
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import deadlines


class DeadlineTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.now = datetime(2026, 1, 1, 8, tzinfo=deadlines.TZ).timestamp()
        self.clock = patch('deadlines.time.time', return_value=self.now)
        self.clock.start()

    def tearDown(self):
        self.clock.stop()
        self.db.close()

    def create(self, scope='g1', request='msg1', rule=''):
        result = deadlines.manage(self.db, 'kb', 'qq_group', scope, 'alice',
            [{'key': 'mentioned1', 'openid': 'bob', 'name': 'Bob'}], request,
            'add', title='提交申请', due='2026-01-03T18:00', owner='mentioned1', rule_json=rule)
        self.db.execute("UPDATE ddl_reminders SET state='sent' WHERE item_id=? AND event='created'", (result['id'],))
        return result

    def test_default_schedule_and_idempotency(self):
        item = self.create()
        self.assertEqual(item['reminders'], ['2026-01-01T09:00:00+08:00', '2026-01-02T09:00:00+08:00', '2026-01-03T09:00:00+08:00', '2026-01-03T18:00:00+08:00'])
        self.assertEqual(self.create()['id'], item['id'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM ddl_items').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT owner FROM ddl_items').fetchone()[0], 'bob')

    def test_custom_weekly_and_interval(self):
        end = deadlines.parse_date('2026-01-08T10:00')
        weekly = deadlines.schedule(end, {'weekdays': [0], 'time': '09:30'}, self.now)
        self.assertEqual([datetime.fromtimestamp(t, deadlines.TZ).isoformat() for t in weekly], ['2026-01-05T09:30:00+08:00'])
        repeat = deadlines.schedule(deadlines.parse_date('2026-01-01T11:00'), {'start': '2026-01-01T09:00', 'every_minutes': 60}, self.now)
        self.assertEqual(len(repeat), 3)

    def test_backfill_existing_default_reminders_only_once(self):
        default = self.create()
        self.db.execute("UPDATE ddl_items SET rule='{}' WHERE id=?", (default['id'],))
        custom = self.create(scope='g2', rule=json.dumps({'times': ['2026-01-02T09:00']}))
        self.db.execute('DELETE FROM ddl_reminders WHERE item_id=? AND at=?',
                        (default['id'], deadlines.parse_date('2026-01-03T17:30')))
        self.db.execute("DELETE FROM ddl_migrations WHERE name='default_half_hour_v1'")
        deadlines.init(self.db)
        deadlines.init(self.db)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM ddl_reminders WHERE item_id=? AND at=?',
                         (default['id'], deadlines.parse_date('2026-01-03T17:30'))).fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM ddl_reminders WHERE item_id=? AND event='reminder'", (custom['id'],)).fetchone()[0], 1)

    def test_half_hour_skipped_when_already_past(self):
        due = deadlines.parse_date('2026-01-01T08:20')
        self.assertEqual(deadlines.schedule(due, deadlines.default_rule(due, self.now), self.now), [self.now+600, due])

    def test_new_default_boundaries(self):
        for seconds, first in [(1200, 600), (3599, 1799.5), (3600, 1800),
                               (86400, 84600)]:
            due = self.now + seconds
            rule = deadlines.default_rule(due, self.now)
            self.assertEqual(deadlines.schedule(due, rule, self.now), [self.now + first, due])
        due = self.now + 86401
        times = deadlines.schedule(due, deadlines.default_rule(due, self.now), self.now)
        self.assertEqual(times, [self.now + 3600, due])

    def test_early_morning_adds_nine_only_when_before_due(self):
        now = deadlines.parse_date('2026-11-09T02:00')
        due = deadlines.parse_date('2026-11-09T15:00')
        rule = deadlines.default_rule(due, now)
        self.assertEqual(deadlines.schedule(due, rule, now), [
            deadlines.parse_date('2026-11-09T09:00'), deadlines.parse_date('2026-11-09T14:30'), due])
        self.assertIn('上午9点', deadlines.describe_rule(rule))
        for created, target in [('2026-11-09T04:00', '2026-11-09T15:00'),
                                ('2026-11-09T02:00', '2026-11-09T08:00'),
                                ('2026-11-09T02:00', '2026-11-10T15:00')]:
            self.assertFalse(deadlines.default_rule(deadlines.parse_date(target), deadlines.parse_date(created)).get('early_morning', False))

    def test_existing_early_morning_default_is_backfilled_once(self):
        with patch('deadlines.time.time', return_value=deadlines.parse_date('2026-11-09T02:00')):
            result = deadlines.manage(self.db, 'kb', 'qq_private', 'u', 'u', [], 'm', 'add',
                                      title='预约', due='2026-11-09T15:00')
            row = self.db.execute('SELECT rule FROM ddl_items WHERE id=?', (result['id'],)).fetchone()
            rule = json.loads(row['rule'])
            del rule['early_morning']
            self.db.execute('UPDATE ddl_items SET rule=? WHERE id=?', (json.dumps(rule), result['id']))
            self.db.execute('DELETE FROM ddl_reminders WHERE item_id=? AND at=?', (result['id'], deadlines.parse_date('2026-11-09T09:00')))
            self.db.execute("DELETE FROM ddl_migrations WHERE name='early_morning_v1'")
            deadlines.init(self.db)
            deadlines.init(self.db)
            self.assertEqual(self.db.execute('SELECT count(*) FROM ddl_reminders WHERE item_id=? AND at=?',
                (result['id'], deadlines.parse_date('2026-11-09T09:00'))).fetchone()[0], 1)

    def test_current_owner_uses_sender_name_or_you(self):
        common = (self.db, 'kb', 'qq_private', 'alice', 'alice', [], 'm1', 'add')
        result = deadlines.manage(*common, title='预约', due='2026-01-03T18:00', creator_name='小花')
        self.assertEqual(result['owner'], '小花')
        result = deadlines.manage(self.db, 'kb', 'qq_private', 'bob', 'bob', [], 'm2', 'add', title='预约', due='2026-01-03T18:00')
        self.assertEqual(result['owner'], '你')

    def test_owner_context_does_not_cross_user_or_conversation(self):
        self.create()
        self.create(scope='g2', request='another')
        self.assertEqual([item['title'] for item in deadlines.owner_context(self.db, 'kb', 'qq_group', 'g1', 'bob')], ['提交申请'])
        self.assertEqual(deadlines.owner_context(self.db, 'kb', 'qq_group', 'g1', 'alice'), [])
        self.assertEqual(deadlines.owner_context(self.db, 'kb', 'qq_private', 'bob', 'bob'), [])
        self.assertEqual(deadlines.owner_context(self.db, 'kb', 'qq_group', 'g3', 'bob'), [])

    def test_bot_repeat_rolls_forward_and_deduplicates_failed_delivery(self):
        args=(self.db,'kb','qq_group','g','alice',[],'r1','add')
        payload=dict(title='打卡',owner='bot',content='早上好',rule_json=json.dumps({'weekdays':list(range(7)),'time':'09:00'}))
        result=deadlines.manage(*args,**payload)
        self.assertTrue(result['recurring'])
        self.assertEqual(deadlines.manage(*args,**payload)['id'],result['id'])
        self.assertFalse(deadlines.claim(self.db,'kb','proactive')['items'])
        for day in [0,1,5]:
            with patch('deadlines.time.time',return_value=self.now+86400*day+3600):
                first=deadlines.claim(self.db,'kb','proactive')
                self.assertEqual(first['items'][0]['content'],'早上好')
                self.assertTrue(first['items'][0]['bot'])
                self.assertEqual(first['items'][0]['due'], self.now+86400*(day+1)+3600)
                self.assertFalse(deadlines.claim(self.db,'kb','proactive')['items'])
                deadlines.ack(self.db,'kb',first['lease'],False)
                self.assertFalse(deadlines.claim(self.db,'kb','fallback','qq_private','alice')['items'])
                self.assertFalse(deadlines.claim(self.db,'kb','fallback','qq_group','other')['items'])
        with patch('deadlines.time.time',return_value=self.now+86400*5+3601):
            retry=deadlines.claim(self.db,'kb','fallback','qq_group','g')
            self.assertEqual(len(retry['items']),1)
            deadlines.ack(self.db,'kb',retry['lease'],True)
            self.assertFalse(deadlines.claim(self.db,'kb','fallback','qq_group','g')['items'])

    def test_rules_and_pause_resume(self):
        rule={'every_minutes':30,'start':'2025-12-31T08:00'}
        self.assertEqual(deadlines.next_time(rule,self.now),self.now+1800)
        self.assertEqual(deadlines.next_time({'month_day':31,'time':'08:00'},deadlines.parse_date('2026-01-31T08:00')),
                         deadlines.parse_date('2026-03-31T08:00'))
        for invalid in [{'weekdays':[]},{'weekdays':[7]},{'month_day':32},{'every_minutes':2},{'weekdays':[2],'time':'24:00'}]:
            with self.assertRaises(ValueError):
                deadlines.next_time(invalid,self.now)
        args=(self.db,'kb','qq_group','g','a',[],'m')
        item=deadlines.manage(*args,'add',title='每半小时',owner='bot',rule_json=json.dumps(rule))
        key=item['id']
        self.assertIn('error',deadlines.manage(self.db,'kb','qq_group','g','b',[],'x','pause',key))
        self.assertTrue(deadlines.manage(*args,'pause',key)['ok'])
        with patch('deadlines.time.time',return_value=self.now+4000):
            self.assertFalse(deadlines.claim(self.db,'kb','proactive')['items'])
            self.assertTrue(deadlines.manage(*args,'resume',key)['ok'])
            self.assertFalse(deadlines.claim(self.db,'kb','proactive')['items'])
            row=self.db.execute('SELECT due FROM ddl_items WHERE id=?',(key,)).fetchone()
            self.assertEqual(row[0],self.now+5400)

    def test_bot_once_private_edit_delivery_and_fallback(self):
        payload={'action':'add','title':'开会','kind':'qq_private','scope':'user1','request_id':'event001',
                 'due':'2026-01-01T09:00','rule':{'times':['2026-01-01T09:00']},'content':'会议开始啦'}
        result=deadlines.admin_action(self.db,'kb',payload)
        self.assertTrue(result['bot'])
        self.assertEqual(deadlines.admin_action(self.db,'kb',payload)['id'],result['id'])
        updated=deadlines.admin_action(self.db,'kb',{'action':'update','id':result['id'],'due':'2026-01-01T10:00'})
        self.assertEqual(updated['reminders'],['2026-01-01T10:00:00+08:00'])
        with patch('deadlines.time.time',return_value=self.now+7200):
            claim=deadlines.claim(self.db,'kb','proactive')
            self.assertEqual(claim['items'][0]['content'],'会议开始啦')
            self.assertIn('error',deadlines.admin_action(self.db,'kb',{'action':'pause','id':result['id']}))
            deadlines.ack(self.db,'kb',claim['lease'],False)
            self.assertFalse(deadlines.claim(self.db,'kb','fallback','qq_group','user1')['items'])
            self.assertTrue(deadlines.claim(self.db,'kb','fallback','qq_private','user1')['items'])

    def test_console_edit_keeps_queue_and_owner(self):
        item=self.create()
        data={'action':'update','id':item['id'],'content':'新内容'}
        self.assertIn('error',deadlines.admin_action(self.db,'other',data))
        count=self.db.execute('SELECT count(*) FROM ddl_reminders').fetchone()[0]
        self.assertTrue(deadlines.admin_action(self.db,'kb',data)['ok'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM ddl_reminders').fetchone()[0],count)
        self.assertEqual(tuple(self.db.execute('SELECT owner,content FROM ddl_items').fetchone()),('bob','新内容'))
        data.update(rule={'weekdays':[0],'time':'09:30'})
        self.assertTrue(deadlines.admin_action(self.db,'kb',data)['recurring'])
        data.update(rule={},due='2026-01-03T18:00')
        self.assertFalse(deadlines.admin_action(self.db,'kb',data)['recurring'])

    def test_fallback_is_scoped_and_acknowledged(self):
        self.create(rule=json.dumps({'times': ['2026-01-01T09:00']}))
        with patch('deadlines.time.time', return_value=self.now + 3700):
            claim = deadlines.claim(self.db, 'kb', 'proactive')
            self.assertEqual(claim['items'][0]['scope'], 'g1')
            deadlines.ack(self.db, 'kb', claim['lease'], False)
            self.assertFalse(deadlines.claim(self.db, 'kb', 'fallback', 'qq_group', 'g1')['items'])
            self.assertFalse(deadlines.claim(self.db, 'kb', 'fallback', 'qq_private', 'alice')['items'])
            retry = deadlines.claim(self.db, 'kb', 'fallback', 'qq_private', 'bob')
            self.assertEqual(len(retry['items']), 1)
            deadlines.ack(self.db, 'kb', retry['lease'], True)
            self.assertFalse(deadlines.claim(self.db, 'kb', 'fallback', 'qq_private', 'bob')['items'])

    def test_complete_authorization_and_cancel(self):
        item = self.create()
        denied = deadlines.manage(self.db, 'kb', 'qq_group', 'g1', 'bob', [], 'msg2', 'complete', item_id=item['id'])
        self.assertIn('error', denied)
        ok = deadlines.manage(self.db, 'kb', 'qq_group', 'g1', 'alice', [], 'msg2', 'complete', item_id=item['id'])
        self.assertTrue(ok['ok'])
        with patch('deadlines.time.time', return_value=self.now + 3700):
            self.assertFalse(deadlines.claim(self.db, 'kb', 'proactive')['items'])

    def test_expired_lease_returns_to_fallback(self):
        self.create(rule=json.dumps({'times': ['2026-01-01T09:00']}))
        with patch('deadlines.time.time', return_value=self.now + 3700):
            deadlines.claim(self.db, 'kb', 'proactive')
        with patch('deadlines.time.time', return_value=self.now + 3900):
            self.assertTrue(deadlines.claim(self.db, 'kb', 'fallback', 'qq_private', 'bob')['items'])

    def test_group_created_receipt_and_deadline_route(self):
        item = deadlines.manage(self.db, 'kb', 'qq_group', 'g1', 'alice',
            [{'key': 'mentioned1', 'openid': 'bob', 'name': 'Bob'}], 'm-new', 'add',
            title='提交', due='2026-01-01T09:00', owner='mentioned1')
        created = deadlines.claim(self.db, 'kb', 'proactive')
        self.assertEqual(created['items'][0]['event'], 'created')
        deadlines.ack(self.db, 'kb', created['lease'], False)
        self.assertFalse(deadlines.claim(self.db, 'kb', 'fallback', 'qq_private', 'bob')['items'])
        self.assertEqual(deadlines.claim(self.db, 'kb', 'fallback', 'qq_private', 'alice')['items'][0]['event'], 'created')
        with patch('deadlines.time.time', return_value=deadlines.parse_date('2026-01-01T09:00')):
            self.db.execute("UPDATE ddl_reminders SET state='sent' WHERE item_id=? AND at<?", (item['id'], deadlines.parse_date('2026-01-01T09:00')))
            due = deadlines.claim(self.db, 'kb', 'proactive')
            deadlines.ack(self.db, 'kb', due['lease'], False)
            self.assertFalse(deadlines.claim(self.db, 'kb', 'fallback', 'qq_private', 'bob')['items'])
            self.assertTrue(deadlines.claim(self.db, 'kb', 'fallback', 'qq_group', 'g1')['items'])


if __name__ == '__main__':
    unittest.main()
