import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from datetime import datetime, timezone
import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer
from bot import KnowledgeBot, SeenMessages, Retriever, conversation_key
from group_summary import GroupSummary, clean, LIMIT


class SummaryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.seen = SeenMessages(':memory:')
        self.retriever = SimpleNamespace(kb_id='kb', summarize=AsyncMock(return_value={'ok':True,'answer':'讨论了活动安排。'}),
                                         report_delivery=AsyncMock())
        self.bot = KnowledgeBot(self.retriever, self.seen)
        self.now = time.time()

    def tearDown(self):
        self.seen.conn.close()

    def message(self, mid, content, offset=0, group='g', name=''):
        return SimpleNamespace(id=mid, content=content, group_openid=group, sweet_sender_name=name,
            timestamp=datetime.fromtimestamp(self.now+offset, timezone.utc).isoformat(),
            author=SimpleNamespace(member_openid='u'), reply=AsyncMock(return_value={'id':'reply'}))

    async def test_annual_only_sender_dedup_and_no_checkpoint(self):
        result = {'ok': True, 'answer': '年度总结', 'trace_id': 't', 'trace_receipt': 'r'}
        self.retriever.personal_summary = AsyncMock(return_value=result)
        query = self.message('annual', '/年度总结')
        query.sweet_learning = {'reference': {'member_id': 'other'}, 'mentions': ['other']}
        await self.bot.on_group_message_create(query)
        await self.bot.on_group_at_message_create(query)
        self.retriever.personal_summary.assert_awaited_once()
        self.assertEqual(self.retriever.personal_summary.call_args.args[:2], ('g', 'u'))
        self.retriever.summarize.assert_not_called()
        self.retriever.report_delivery.assert_awaited_once_with(result, 'delivered', '年度总结', '')
        self.assertIsNone(self.seen.conn.execute('SELECT * FROM summary_checkpoint').fetchone())
        self.assertFalse(self.bot.summaries.busy)
        query = self.message('private', '/个人年度总结')
        await self.bot.answer(query, 'c2c')
        self.assertIn('群内', query.reply.call_args.kwargs['content'])
        self.retriever.personal_summary.assert_awaited_once()

    async def test_recent_summary_only_sender_and_only_group(self):
        self.retriever.personal_summary = AsyncMock(return_value={'ok': True, 'answer': '近7天'})
        query = self.message('recent', '/近期总结')
        await self.bot.on_group_message_create(query)
        await self.bot.on_group_at_message_create(query)
        self.retriever.personal_summary.assert_awaited_once()
        self.assertEqual(self.retriever.personal_summary.call_args.args[:3], ('g', 'u', None))
        self.assertEqual(query.reply.call_args.kwargs['content'], '近7天')
        private = self.message('recent-private', '/近期总结')
        await self.bot.answer(private, 'c2c')
        self.assertIn('/近期总结', private.reply.call_args.kwargs['content'])
        self.retriever.personal_summary.assert_awaited_once()
        self.retriever.summarize.assert_not_called()
        self.assertIsNone(self.seen.conn.execute('SELECT * FROM summary_checkpoint').fetchone())

    async def test_command_checkpoint_success_no_model_on_empty_and_group_isolation(self):
        await self.bot.on_group_message_create(self.message('one','明天晚上八点公布结果',-3,name='超过十二字的群昵称样例长长长'))
        await self.bot.on_group_message_create(self.message('other','别的群的秘密',-2,'other'))
        query=self.message('q','/总结')
        await self.bot.on_group_message_create(query)
        self.assertIn('明天晚上八点',self.retriever.summarize.call_args.args[0])
        self.assertIn('超过十二字的群昵称样例长：',self.retriever.summarize.call_args.args[0])
        self.assertNotIn('秘密',self.retriever.summarize.call_args.args[0])
        await self.bot.on_group_at_message_create(query)
        self.assertEqual(self.retriever.summarize.await_count,1)
        await self.bot.on_group_message_create(self.message('q2','/总结',1))
        self.assertEqual(self.retriever.summarize.await_count,1)
        self.assertEqual(self.seen.conn.execute('SELECT count(*) FROM dialogue').fetchone()[0],0)

    async def test_model_or_delivery_failure_does_not_advance(self):
        self.bot.summaries.observe(self.message('one','群活动下周五举办',-1))
        self.retriever.summarize.return_value={'ok':False,'answer':'失败'}
        await self.bot.on_group_message_create(self.message('q','/总结'))
        self.assertIsNone(self.seen.conn.execute('SELECT * FROM summary_checkpoint').fetchone())
        self.retriever.summarize.return_value={'ok':True,'answer':'总结'}
        query=self.message('q2','/总结');query.reply.side_effect=RuntimeError('failed')
        await self.bot.on_group_message_create(query)
        self.assertIsNone(self.seen.conn.execute('SELECT * FROM summary_checkpoint').fetchone())

    def test_shortest_window_dedup_and_char_limit(self):
        for i in range(420):
            self.bot.summaries.observe(self.message(str(i),'内容'+str(i),-420+i))
        transcript,checkpoint,count=self.bot.summaries.snapshot('g',self.now)
        self.assertEqual(count,400)
        self.assertNotIn('：内容0\n',transcript)
        self.bot.summaries.delivered('g',(self.now-10,0))
        self.assertLessEqual(self.bot.summaries.snapshot('g',self.now)[2],10)
        self.bot.summaries.observe(self.message('long','甲'*LIMIT,1))
        text,_,_=self.bot.summaries.snapshot('g',self.now+2)
        self.assertLessEqual(len(text),LIMIT)
        self.assertNotIn('内容',text)
        self.assertEqual(self.bot.summaries.snapshot('g',self.now+36002)[2],0)

    def test_clean_and_no_raw_json_or_repeat(self):
        self.assertEqual(clean('{"text":"明天发货", "auth_token":"secret", "attachments":[]}'),'明天发货')
        self.assertEqual(clean('[图片] 😀 <face id="1"/>'),'')
        for i,text in enumerate(['明天发货！','明天发货','[表情包]','😀']):
            self.bot.summaries.observe(self.message(str(i),text,-4+i))
        self.assertEqual(self.bot.summaries.snapshot('g',self.now)[2],1)

    async def test_inflight_new_messages_survive_checkpoint(self):
        self.bot.summaries.observe(self.message('one','活动开始',-1))
        async def generate(_, group='', members=None, trace_meta=None):
            self.assertEqual(group, 'g')
            self.bot.summaries.observe(self.message('later','活动新增事项',1))
            return {'ok':True,'answer':'活动开始'}
        self.retriever.summarize.side_effect=generate
        await self.bot.on_group_message_create(self.message('q','/总结'))
        text,_,count=self.bot.summaries.snapshot('g',self.now+2)
        self.assertEqual(count,1)
        self.assertIn('新增事项',text)

    async def test_summary_trace_metadata_and_delivery_are_reported(self):
        self.bot.summaries.observe(self.message('one', '下周五群里举办活动', -1))
        result = {'ok': True, 'answer': '下周五有群活动。',
                  'trace_id': 'summary-trace', 'trace_receipt': 'private-receipt'}
        self.retriever.summarize.return_value = result
        query = self.message('q', '/总结')
        await self.bot.on_group_message_create(query)
        self.assertEqual(self.retriever.summarize.call_args.kwargs['trace_meta'], {
            'origin': 'qq_group', 'user_id': 'u',
            'session_id': conversation_key(query, 'group', 'kb')})
        self.retriever.report_delivery.assert_awaited_once_with(
            result, 'delivered', query.reply.call_args.kwargs['content'], '')

    async def test_failed_generation_still_reports_sent_error_message(self):
        self.bot.summaries.observe(self.message('one', '下周五群里举办活动', -1))
        result = {'ok': False, 'reason': 'network_timeout', 'answer': '总结失败，请重试。',
                  'trace_id': 'summary-trace', 'trace_receipt': 'private-receipt'}
        self.retriever.summarize.return_value = result
        await self.bot.on_group_message_create(self.message('q', '/总结'))
        self.retriever.report_delivery.assert_awaited_once_with(
            result, 'delivered', '总结失败，请重试。', '')
        self.assertIsNone(self.seen.conn.execute('SELECT * FROM summary_checkpoint').fetchone())

    async def test_failed_or_empty_qq_delivery_is_distinct_from_generation(self):
        self.bot.summaries.observe(self.message('one', '下周五群里举办活动', -1))
        result = {'ok': True, 'answer': '下周五有群活动。',
                  'trace_id': 'summary-trace', 'trace_receipt': 'private-receipt'}
        self.retriever.summarize.return_value = result
        for mid, failure, error in [('q1', RuntimeError('private error'), 'RuntimeError'),
                                    ('q2', None, 'EmptyReply')]:
            with self.subTest(error=error):
                self.retriever.report_delivery.reset_mock()
                query = self.message(mid, '/总结')
                if failure:
                    query.reply.side_effect = failure
                else:
                    query.reply.return_value = None
                await self.bot.on_group_message_create(query)
                self.retriever.report_delivery.assert_awaited_once_with(result, 'failed', '', error)
                self.assertIsNone(self.seen.conn.execute('SELECT * FROM summary_checkpoint').fetchone())
                self.assertNotIn('g', self.bot.summaries.busy)

    async def test_summary_request_waits_longer_than_model_and_sends_trace_metadata(self):
        meta = {'origin': 'qq_group', 'user_id': 'u', 'session_id': 's'}
        async def handler(request):
            self.assertEqual(request.headers['Authorization'], 'Bearer token')
            self.assertEqual(await request.json(), {
                'kb_id': 'kb', 'group_id': 'g', 'transcript': '聊天', **meta})
            return web.json_response({'ok': True, 'answer': '总结', 'trace_id': 'trace'})
        app = web.Application()
        app.router.add_post('/knowledge/api/group-summary', handler)
        with patch('bot.aiohttp.ClientTimeout', wraps=aiohttp.ClientTimeout) as timeout:
            async with TestServer(app) as server:
                result = await Retriever(str(server.make_url('/knowledge/api')), 'token', 'kb').summarize('聊天', 'g', meta)
        self.assertEqual(timeout.call_args.kwargs['total'], 90)
        self.assertEqual(result['trace_id'], 'trace')

    def test_previous_summary_only_when_checkpoint_is_reached(self):
        store=self.bot.summaries
        store.delivered('g',(self.now-20,0),'上轮：发货日期尚未确定。')
        store.observe(self.message('new','现在确定周五发货',-1))
        text,_,_=store.snapshot('g',self.now)
        self.assertIn('上轮：发货日期尚未确定',text)
        self.assertIn('现在确定周五发货',text)
        self.assertIn('上轮',GroupSummary(self.seen.conn).snapshot('g',self.now)[0])
        store.delivered('g',(self.now-36001,0),'不该出现的过期总结')
        self.assertNotIn('过期总结',store.snapshot('g',self.now)[0])
        store.delivered('g',(self.now-500,0),'不该出现的超条数总结')
        for i in range(401):
            store.observe(self.message('many'+str(i),'不同发言'+str(i),-450+i))
        self.assertNotIn('超条数总结',store.snapshot('g',self.now)[0])

    def test_previous_summary_counts_toward_character_budget(self):
        store=self.bot.summaries
        store.delivered('g',(self.now-5,0),'旧总结'*300)
        store.observe(self.message('long','甲'*(LIMIT-100),-1))
        text,_,_=store.snapshot('g',self.now)
        self.assertLessEqual(len(text),LIMIT)
        self.assertNotIn('旧总结',text)

    async def test_actual_successful_reply_retained_and_failure_keeps_it(self):
        store=self.bot.summaries
        store.observe(self.message('one','第一次讨论',-2))
        query=self.message('q','/总结',-1)
        await self.bot.on_group_message_create(query)
        actual=query.reply.call_args.kwargs['content']
        self.assertTrue(actual.startswith('刚刚群里主要聊了这些～'))
        store.observe(self.message('two','第二次讨论',0))
        self.assertIn(actual,store.snapshot('g',self.now+1)[0])
        self.retriever.summarize.return_value={'ok':False,'answer':'失败'}
        await self.bot.on_group_message_create(self.message('q2','/总结',1))
        self.assertEqual(self.seen.conn.execute('SELECT summary FROM summary_checkpoint WHERE group_id=?',('g',)).fetchone()[0],actual)


    def test_summary_member_mapping_disambiguates_same_names(self):
        one = self.message('one', '喜欢日奈', -2, name='同名')
        two = self.message('two', '喜欢星野', -1, name='同名')
        two.author.member_openid = 'other-user'
        self.bot.summaries.observe(one)
        self.bot.summaries.observe(two)
        text, _, _, members = self.bot.summaries.snapshot('g', self.now, include_members=True)
        self.assertEqual(len(members), 2)
        self.assertEqual({m['openid'] for m in members}, {'u', 'other-user'})
        for member in members:
            self.assertIn('[' + member['key'] + ']', text)
            self.assertNotIn(member['openid'] + '：', text)


    def test_member_mapping_excludes_messages_outside_character_window(self):
        old = self.message('old', '较旧发言', -2, name='旧群友')
        old.author.member_openid = 'old-user'
        self.bot.summaries.observe(old)
        self.bot.summaries.observe(self.message('long', '甲' * LIMIT, -1, name='新群友'))
        text, _, count, members = self.bot.summaries.snapshot('g', self.now, include_members=True)
        self.assertEqual(count, 1)
        self.assertEqual([m['openid'] for m in members], ['u'])
        self.assertLessEqual(len(text), LIMIT)
