import datetime as dt
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage
import agent_service
import announcements
import answers
import entities
import learning
import maintenance
import production
import server
import tool_service


class NoticeTimelineTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server.DATA=Path(tmp.name)
        server.initialize()
        self.k=self.post('bases',name='测试')['id']
        self.now=time.time()-60
        with server.db() as c:
            learning.save_config(c,self.k,learning.defaults()|{'enabled':True})
            maintenance.settings(c,{'openids':['allowed-user']})
        self.event=dict(kb_id=self.k,member_role='owner',member_id='owner',group_id='g',
                        message_id='m1',at=self.now,broadcast='announcement',content='【群公告】春季安排\n旧正文')
        self.product=self.post('products',kb_id=self.k,character='爱丽丝',types=[{'name':'换装娃娃'}])

    def post(self,path,**body):
        return server.api('POST','/knowledge/api/'+path,body,{})

    def send(self,**kw):
        return self.post('learning/events',**(self.event|kw))

    def get(self,path):
        return server.api('GET','/knowledge/api/'+path,{},{})

    def test_versioned_group_documents(self):
        first=self.send()['document_id']
        self.assertFalse(self.send()['accepted'])
        second=self.send(message_id='m2',content='【群公告更新】春季安排\n新正文',at=self.now+1)
        self.assertEqual(first,second['document_id'])
        self.assertEqual(self.get('documents/'+first)['content'],'【群公告更新】春季安排\n新正文')
        with server.db() as c:
            self.assertIn('旧正文',c.execute('SELECT body FROM knowledge_history').fetchone()[0])
            self.assertEqual(c.execute('SELECT count(*) FROM learning_jobs').fetchone()[0],0)
        self.assertFalse(self.send(message_id='m3',at=self.now-1,content='【群公告更新】春季安排\n更早')['accepted'])
        other=self.send(message_id='m4',group_id='g2',content='【群公告更新】春季安排\n另一群')
        self.assertNotEqual(first,other['document_id'])

    def test_long_broadcast_permissions_and_native_edit(self):
        self.assertFalse(self.send(member_role='member')['accepted'])
        self.assertFalse(self.send(author_bot=True)['accepted'])
        held=self.send(member_role='admin',message_id='unbound')
        self.assertEqual(held['reason'],'held')
        self.assertFalse(self.post('retrieve',kb_id=self.k,query='春季安排')['results'])
        content='@全体成员 生产安排\n'+'原文'*1800
        first=self.send(message_id='all',broadcast='everyone',content=content)['document_id']
        self.assertEqual(self.get('documents/'+first)['content'],content)
        update=self.send(message_id='edit',at=self.now+1,content='【公告更新】执行新安排',reference={'message_id':'all'})
        self.assertEqual(update['document_id'],first)
        old=self.send(announcement_id='notice',message_id='n1')
        new=self.send(announcement_id='notice',message_id='n2',at=self.now+5,content='另一个标题与正文')
        self.assertEqual(new['document_id'],old['document_id'])
        self.assertEqual(self.get('documents/'+new['document_id'])['content'],'另一个标题与正文')

    def test_private_target(self):
        p={'kb_id':self.k,'message_id':'p1','user_id':'allowed-user','content':'最初版本'}
        r=self.post('private-announcement',**p)
        update=p|{'message_id':'p2','content':'改过的版本','target':r['id'].removeprefix('qq-announcement-')[:12]}
        self.assertFalse(self.post('private-announcement',**(update|{'user_id':'other'}))['ok'])
        second=self.post('private-announcement',**update)
        self.assertEqual(second['id'],r['id'])
        self.assertEqual(self.post('private-announcement',**update),second)
        self.assertEqual(self.get('documents/'+r['id'])['content'],'改过的版本')

    def test_calendar_and_deadline(self):
        day=dt.date(2026,10,7)
        plan=production.forecast('群主估计快则4个月、慢则5个月',day)
        self.assertEqual(plan[1:3],(dt.date(2027,2,7),dt.date(2027,3,7)))
        self.assertEqual(production.forecast('预计12月下旬出货',day)[1:3],
                         (dt.date(2026,12,21),dt.date(2026,12,31)))
        self.assertEqual(production.add_units(dt.date(2024,1,31),1,'月'),dt.date(2024,2,29))
        self.assertIsNone(production.forecast('预计下单后5天内发货',day))
        short=production.forecast('工期倒计时为55天',day)
        self.assertIn('时间已过',production.summary([(day,'',short,'qa:1')],day+dt.timedelta(days=70)))
        self.assertIn('旧窗口可能失效',production.summary([(day,'',plan,'qa:1'),
                      (day+dt.timedelta(days=1),'没动',None,'qa:2')],day+dt.timedelta(days=3)))

    def test_harness_uses_historical_qa_without_unhiding(self):
        path='bases/'+self.k+'/governance'
        ref=self.post(path,title='临战爱丽丝换装娃娃工期',body='预计工期90天',
                      product=self.product['id'],kind='进度',expires='2020-01-01T10:00')['ref']
        self.assertFalse(self.post('retrieve',kb_id=self.k,query='机爱工期')['results'])
        with server.db() as c:
            c.execute("UPDATE app_settings SET value=? WHERE name='answer'",
                      (json.dumps(answers.defaults()|{'enabled':True,'api_key':'mock-key'}),))
            for q in ('机爱库存','机爱三团发货','机爱手偶进度','我的订单机爱发货了吗'):
                self.assertIsNone(production.timeline(c,self.k,q,entities.Catalog([])))
        def run(cfg,tools,messages,system,limit):
            timeline=json.loads(messages[-1]['content'])['production_timeline']
            self.assertIn('90 天',timeline['content'])
            return {'messages':[AIMessage(content='按原工期估算，还约90天。')]}
        with patch.object(agent_service,'run',side_effect=run):
            reply=self.post('agent/answer',kb_id=self.k,query='机爱什么时候出货')
        self.assertEqual(reply['results'][0]['source'],ref)
        self.assertEqual(reply['mode'],'model')
        with server.db() as c:
            c.execute("UPDATE knowledge_policy SET value=json_set(value,'$.archived',1) WHERE ref=?",(ref,))
        self.assertFalse(tool_service.search_knowledge(server,self.k,'机爱什么时候出货')['results'])

    def test_broadcast_production_lifecycle(self):
        doc=self.send(content='【群公告】临战爱丽丝换装娃娃\n预计工期30天')['document_id']
        with server.db() as c:
            estimate=production.timeline(c,self.k,'机爱生产进度',entities.Catalog([]))
            self.assertIn(doc,estimate['source'])
            self.assertIn('预计窗口',estimate['content'])
