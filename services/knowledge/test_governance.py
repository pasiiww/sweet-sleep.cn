import tempfile
import unittest
from pathlib import Path

import governance
import server
import tool_service


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server.DATA = Path(tmp.name)
        server.initialize()
        self.k = self.api('POST','bases',{'name':'测试'})['id']
        self.path = 'bases/'+self.k+'/governance'
        self.product = self.api('POST','products',{'kb_id':self.k,'character':'凯伊','types':[{'name':'换装娃娃'}]})

    def api(self,method,path,data=None,**params):
        return server.api(method,'/knowledge/api/'+path,data or {},{k:[v] for k,v in params.items()})

    def detail(self,ref):
        return self.api('GET',self.path,ref=ref)['current']

    def search(self,query):
        return tool_service.search_knowledge(server,self.k,query,original_query=query)['results']

    def test_archive_expire_reconfirm_and_versions(self):
        data={'title':'凯伊换装娃娃三团当前库存','body':'两个','product':self.product['id'],'batch':'三团','attribute':'库存'}
        ref=self.api('POST',self.path,data)['ref']
        old=self.detail(ref)
        self.assertTrue(self.search('凯伊娃三团库存'))
        self.assertFalse(self.search('凯伊娃二团库存'))
        self.assertFalse(self.search('凯伊翻面猫三团库存'))
        self.api('POST',self.path,dict(data,ref=ref,token=old['token'],expires='2020-01-01T10:00'))
        self.assertFalse(self.search('凯伊娃三团库存'))
        with self.assertRaises(server.Problem):
            self.api('POST',self.path,dict(data,ref=ref,token=old['token']))
        self.api('POST',self.path,dict(data,ref=ref,token=self.detail(ref)['token'],archived=True))
        self.assertFalse(self.search('凯伊娃三团库存'))
        self.api('POST',self.path,dict(data,ref=ref,token=self.detail(ref)['token'],confirm=True,body='已售罄'))
        self.assertEqual(self.search('凯伊娃三团库存')[0]['content'],'已售罄')
        self.assertEqual(self.api('GET',self.path,ref=ref)['history'][0]['body'],'两个')
        with self.assertRaises(server.Problem):
            self.api('DELETE','products/'+self.product['id'],{'revision':self.product['revision']})

    def test_scoped_index_and_conflict(self):
        data={'product':self.product['id'],'batch':'三团','channel':'微店','attribute':'尾款','body':'特殊答案词'}
        for title in ('补款','支付'):
            self.api('POST',self.path,dict(data,title=title))
        rows=self.api('GET',self.path)['items']
        self.assertEqual(rows[0]['conflicts'],[rows[1]['ref']])
        self.assertTrue(self.api('POST','retrieve',{'kb_id':self.k,'query':'微店'})['results'])
        self.assertFalse(self.search('淘宝三团尾款'))
        self.assertFalse(self.api('POST','retrieve',{'kb_id':self.k,'query':'特殊答案词'})['results'])

    def test_documents_and_scope_isolation(self):
        row=self.api('POST','bases/'+self.k+'/documents',{'title':'鹿江手偶三团定金','content':'资料'})
        ref='doc:'+row['id']
        self.assertTrue(self.search('鹿江手偶'))
        self.api('POST',self.path,dict(self.detail(ref),archived=True))
        self.assertFalse(self.search('鹿江手偶'))
        other=self.api('POST','bases',{'name':'其他'})['id']
        with self.assertRaises(server.Problem):
            self.api('GET','bases/'+other+'/governance',ref=ref)
        with self.assertRaises(server.Problem):
            self.api('POST','bases/'+other+'/governance',dict(self.detail(ref)))
        self.assertFalse(self.api('GET','bases/'+other+'/governance')['items'])

    def test_stale_suggestion_and_persistence(self):
        entry={'proposed':{'question':'问题','answer':'答案'},'action':'skipped_possible_duplicate'}
        with server.db() as c:
            for _ in range(2):
                governance.issue(c,self.k,entry,server.now())
            server.learning.cleanup(c)
        issues=self.api('GET',self.path)['issues']
        self.assertEqual(len(issues),1)
        self.api('POST',self.path,{'action':'close','id':issues[0]['id']})
        self.assertFalse(self.api('GET',self.path)['issues'])

    def test_shorthand_and_original_query(self):
        self.api('POST',self.path,{'title':'临战爱丽丝换装棉花娃娃多久出货','body':'近期','kind':'进度'})
        self.assertTrue(self.search('机爱什么时候发货'))
        self.api('POST',self.path,{'title':'凯伊翻面猫二团发货时间','body':'明天'})
        result=tool_service.search_knowledge(server,self.k,'凯伊发货',original_query='凯伊翻面猫三团什么时候发货')
        self.assertFalse(result['results'])
