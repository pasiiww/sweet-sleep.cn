"""Per-base knowledge lifecycle. Content remains in the original QA/document tables."""
import datetime as dt
import hashlib
import json
import re
import secrets

SH = dt.timezone(dt.timedelta(hours=8))
FIELDS = ('product', 'batch', 'channel', 'variant', 'attribute')
PERIODS = {'库存': 1, '进度': 7, '活动': 7, '规则': 90, '长期': None}
BATCH = re.compile(r'([一二三四五六七八九十\d]+)团')
CHANNEL = re.compile('微店|淘宝|拼多多|线下')
ITEM = re.compile('翻面猫|手偶|娃娃|学生证|专武|魔芋|筹码|挂件|明信片')
VOLATILE = re.compile('库存|余量|现货|有货|卖完|售罄|还有几个|剩多少|还剩|还有吗|发货|出货|进度|工期|补款|尾款|定金|上架|截止|链接|价格|多少钱')
PROTECTED = re.compile('库存|余量|现货|有货|售罄|发货|出货|工期|截止|链接|https?://|价格|售价|单价|总价|定价|优惠|多少钱|[0-9]+元|定金|尾款|补款|付款')


def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS knowledge_policy(
      kb_id TEXT REFERENCES bases(id) ON DELETE CASCADE, ref TEXT, value TEXT NOT NULL,
      PRIMARY KEY(kb_id,ref));
    CREATE TABLE IF NOT EXISTS knowledge_history(
      id INTEGER PRIMARY KEY, kb_id TEXT REFERENCES bases(id) ON DELETE CASCADE,
      ref TEXT, title TEXT, body TEXT, updated TEXT, actor TEXT, policy TEXT);
    CREATE INDEX IF NOT EXISTS history_ref ON knowledge_history(kb_id,ref,id);
    CREATE TABLE IF NOT EXISTS knowledge_issues(
      id INTEGER PRIMARY KEY AUTOINCREMENT, kb_id TEXT REFERENCES bases(id) ON DELETE CASCADE,
      fingerprint TEXT, target INTEGER, reason TEXT, title TEXT, body TEXT, quote TEXT,
      created TEXT, closed TEXT, UNIQUE(kb_id,fingerprint));
    """)
    for table, ref, title, body, updated, actor in (
        ('qa_entries', "'qa:'||old.id", 'question', 'answer', 'old.updated_at', 'old.updated_by'),
        ('documents', "'doc:'||old.id", 'title', 'content', 'old.updated_at', 'old.source'),
        ('circle_products', "'product:'||old.id", 'id', 'value', 'old.updated_at', "'制品档案'")):
        c.executescript(f"""
        CREATE TRIGGER IF NOT EXISTS version_{table} BEFORE UPDATE OF {title},{body} ON {table}
        WHEN old.{title}<>new.{title} OR old.{body}<>new.{body}
        BEGIN
          INSERT INTO knowledge_history(kb_id,ref,title,body,updated,actor,policy)
          VALUES(old.kb_id,{ref},old.{title},old.{body},{updated},{actor},
            (SELECT value FROM knowledge_policy WHERE kb_id=old.kb_id AND ref={ref}));
        END;
        CREATE TRIGGER IF NOT EXISTS forget_{table} AFTER DELETE ON {table}
        BEGIN
          DELETE FROM knowledge_policy WHERE kb_id=old.kb_id AND ref={ref};
          DELETE FROM knowledge_history WHERE kb_id=old.kb_id AND ref={ref};
        END;
        """)


def expand(text):
    return re.sub('凯伊猫', '凯伊翻面猫', text).replace('机爱', '临战爱丽丝换装棉花娃娃') \
        .replace('凯伊学生卡', '凯伊学生证').replace('阿洛普拉猫', '阿洛普拉翻面猫')


def dimensions(text):
    text = re.sub('凯伊娃(?!娃)', '凯伊娃娃', expand(text.split('〔')[0]))
    text = re.sub('pdd', '拼多多', text, flags=re.I)
    batch = {v.translate(str.maketrans('123456789', '一二三四五六七八九'))+'团' for v in BATCH.findall(text)}
    return batch, set(CHANNEL.findall(text)), set(ITEM.findall(text))


def conflicts(query, title):
    return any(a and b and a.isdisjoint(b)
               for a, b in zip(dimensions(query), dimensions(title)))


def classify(title):
    t = title.split('〔')[0]
    if re.search('为什么采用余量预约|在什么条件下开始打样|预约截止后再购买会涨价|发货顺序|什么时候填写',t):
        return '长期'
    if re.search('余量|库存|有货|售罄|现货.*(上架|还有|分别)|还有现货', t):
        return '库存'
    if re.search('进度|目前|当前|状态|倒计时|工期|什么时候.*[发出]货|预计.*到货|多久.*[发出]货|已经发货|样品出|开始发货|发货时间', t):
        return '进度'
    if re.search('已上架|上架哪些平台|什么时候补款|参展|尾款通知|截止|定金活动|什么时候.*[开放售架]|现在.*(开放|购买|补)|上架了吗|群公告.*团定金', t):
        return '活动'
    if re.search('购前|购买说明|咨询|售后|改地址|修改收货地址|购买链接|尾款链接', t):
        return '规则'
    return '长期'


def read_policy(c, kb, ref):
    row = c.execute('SELECT value FROM knowledge_policy WHERE kb_id=? AND ref=?', (kb, ref)).fetchone()
    return json.loads(row[0]) if row else {}


def date(value):
    return dt.datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(SH)


def describe(title, updated, policy):
    kind = policy.get('kind') or classify(title)
    expires = policy.get('expires', '')
    if not expires and PERIODS[kind]:
        expires = (date(policy.get('confirmed') or updated) + dt.timedelta(days=PERIODS[kind])).isoformat(timespec='minutes')
    status = 'archived' if policy.get('archived') else (
        'expired' if expires and date(expires) <= dt.datetime.now(SH) else 'current')
    return dict(policy, kind=kind, due=expires, status=status)


def visible(c, kb, row, query):
    ref = 'qa:'+str(row['qa_id']) if 'qa_id' in row else 'doc:'+row['document_id']
    policy = describe(row['title'], row['updated_at'], read_policy(c, kb, ref))
    if policy['status'] != 'current':
        return False
    scope = ' '.join(policy.get(k, '') for k in FIELDS[1:])
    if policy.get('product'):
        product = c.execute('SELECT value FROM circle_products WHERE kb_id=? AND id=?',
                            (kb,policy['product'])).fetchone()
        if product:
            p=json.loads(product[0])
            scope=' '.join([p['character'],*(t['name'] for t in p['types']),scope])
    title = row['title'].split('〔')[0]+' '+scope
    if conflicts(query, title):
        return False
    # A record with no batch cannot establish a specific batch's current state.
    if dimensions(query)[0] and not dimensions(title)[0] and VOLATILE.search(query) and (
            policy['kind'] in ('库存','进度','活动') or VOLATILE.search(title) and dimensions(title)[2]):
        return False
    if ('魔芋' in query) != ('魔芋' in title) and VOLATILE.search(query):
        return False
    # Broad lexical matches must not fill an empty live stock/shipping result.
    asking_stock = re.search('还有几个|剩多少|余量|库存|有货|还有现货|还剩',query)
    multi = re.search('多少钱|怎么买|哪里买|价格|多少元|全款|链接',query)
    if asking_stock and not multi and not re.search(
            '余量|剩余|库存|有货|现货|售罄|卖完|还剩|数量|几[个份]',title):
        return False
    if not multi and re.search('什么时候发货|什么时候出货|发货了吗|出货了吗|多久发货',query) and not re.search(
            '发货|出货|工期|寄出|到货|进度',title):
        return False
    if not multi and (asking_stock or re.search('什么时候发货|什么时候出货|发货了吗|出货了吗|多久发货',query)):
        if asking_stock and re.search('为什么|会怎样|发货顺序|如何申请|起做',title):
            return False
        if dimensions(query)[2] and not dimensions(title)[2]:
            return False
        if dimensions(query)[0] and not dimensions(title)[0]:
            return False
    if '链接' in query and '链接' not in title and 'http' not in row['content']:
        return False
    if policy.get('confirmed'):
        row['updated_at'] = policy['confirmed']
    if scope.strip():
        # Only append missing dimensions; avoid giving the reranker duplicate words.
        extra = [word for word in scope.split() if word not in row['title']]
        if extra:
            row['title'] += ' 【'+' '.join(extra)+'】'
    return True


def attach_learned(c,kb,row,f,tokenize):
    """Link new learning only on an unambiguous character + product type."""
    q=row['question']
    batches,channels,kinds=dimensions(q)
    candidates=[]
    for item in c.execute('SELECT id,value FROM circle_products WHERE kb_id=?',(kb,)):
        product=json.loads(item['value'])
        if not any(name in q for name in product['characters']):
            continue
        if any(t['name'] in q or dimensions(t['name'])[2]&kinds for t in product['types']):
            candidates.append(item['id'])
    if len(candidates)!=1:
        return
    policy={'product':candidates[0],'attribute':f['attribute'][:100],'confirmed':row['updated_at']}
    if len(batches)==1:
        policy['batch']=next(iter(batches))
    if len(channels)==1:
        policy['channel']=next(iter(channels))
    c.execute('INSERT OR IGNORE INTO knowledge_policy VALUES(?,?,?)',
              (kb,'qa:'+str(row['id']),json.dumps(policy,ensure_ascii=False)))
    index_scope(c,kb,row['id'],q,tokenize)


def issue(c, kb, change, stamp):
    f = change.get('proposed')
    if not f:
        return
    fp = hashlib.sha256(json.dumps([f.get('source_id'),f['question'],f['answer']]).encode()).hexdigest()
    c.execute("""INSERT OR IGNORE INTO knowledge_issues
        (kb_id,fingerprint,target,reason,title,body,quote,created) VALUES(?,?,?,?,?,?,?,?)""",
        (kb,fp,change.get('qa_id'),change['action'],f['question'],f['answer'],f.get('quote',''),stamp))


def record(c, kb, ref):
    prefix, _, ident = ref.partition(':')
    if prefix == 'qa':
        row = c.execute("""SELECT question title,answer body,updated_at updated,updated_by actor,
            publication,superseded_by,revision FROM qa_entries WHERE kb_id=? AND id=?""", (kb,ident)).fetchone()
    elif prefix == 'doc':
        row = c.execute("""SELECT title,content body,updated_at updated,source actor,
            'active' publication,NULL superseded_by,updated_at revision FROM documents WHERE kb_id=? AND id=?""", (kb,ident)).fetchone()
    elif prefix == 'product':
        row = c.execute("""SELECT id title,value body,updated_at updated,'制品档案' actor,
            'active' publication,NULL superseded_by,revision FROM circle_products WHERE kb_id=? AND id=?""", (kb,ident)).fetchone()
    else:
        return None
    if not row:
        return None
    p = read_policy(c,kb,ref)
    token = hashlib.sha256(json.dumps([row['revision'],row['publication'],row['superseded_by'],p],sort_keys=True).encode()).hexdigest()
    return dict(row,ref=ref,policy=p,token=token,**describe(row['title'],row['updated'],p))


def overview(c, kb):
    refs = ['qa:'+str(r[0]) for r in c.execute("""SELECT id FROM qa_entries WHERE kb_id=?
        AND publication IN ('active','pending') AND superseded_by IS NULL ORDER BY updated_at DESC""",(kb,))]
    refs += ['doc:'+r[0] for r in c.execute('SELECT id FROM documents WHERE kb_id=?',(kb,))]
    items = []
    groups = {}
    for ref in refs:
        item = record(c,kb,ref)
        item.pop('body')
        if item['publication']=='pending':
            item['status']='pending'
        if item.get('attribute') and item.get('product') and item['status']=='current':
            key = tuple(item.get(k,'').casefold() for k in FIELDS)
            groups.setdefault(key,[]).append(item)
        items.append(item)
    for group in groups.values():
        if len(group)>1:
            for item in group:
                item['conflicts']=[other['ref'] for other in group if other!=item]
    issues = [dict(r) for r in c.execute("""SELECT * FROM knowledge_issues WHERE kb_id=? AND closed IS NULL
        ORDER BY id DESC""",(kb,))]
    return {'items':items,'issues':issues,'periods':PERIODS}


def handle(app,c,kb,method,data,params):
    if method=='GET':
        ref = params.get('ref',[''])[0]
        if not ref:
            return overview(c,kb)
        current = record(c,kb,ref)
        if not current:
            app.fail(404,'记录不存在')
        history = [dict(r) for r in c.execute("""SELECT title,body,updated,actor,policy FROM knowledge_history
            WHERE kb_id=? AND ref=? ORDER BY id DESC LIMIT 30""",(kb,ref))]
        if ref.startswith('qa:'):
            src=json.loads(c.execute('SELECT source_context FROM qa_entries WHERE id=? AND kb_id=?',(ref[3:],kb)).fetchone()[0])
            current['quote']=str(src.get('quote') or '')[:1500]
            if not history:
                for entry in reversed(src.get('history') or []):
                    if isinstance(entry,dict) and entry.get('question') and entry.get('answer'):
                        history.append(dict(title=entry['question'],body=entry['answer'],updated=entry.get('updated_at') or current['updated'],actor='早期记录',policy=None))
        return {'current':current,'history':history}
    if method!='POST':
        app.fail(405,'操作不支持')
    if data.get('action')=='close':
        if not c.execute('UPDATE knowledge_issues SET closed=? WHERE id=? AND kb_id=? AND closed IS NULL',
                         (app.now(),app.integer(data,'id',0,1,2**53),kb)).rowcount:
            app.fail(409,'该事项已处理')
        return {'ok':True}
    ref=app.string(data,'ref',100)
    current=record(c,kb,ref) if ref else None
    if ref and (not current or current['token']!=data.get('token')):
        app.fail(409,'内容或状态已改变，请刷新后再操作')
    if current and (current['superseded_by'] or current['publication']!='active' or ref.startswith('product:')):
        app.fail(409,'请先完成审核或使用制品编辑器')
    p={key:app.string(data,key,100) for key in FIELDS}
    if p['product'] and not c.execute('SELECT 1 FROM circle_products WHERE kb_id=? AND id=?',(kb,p['product'])).fetchone():
        app.fail(400,'请选择本库的制品')
    kind=app.string(data,'kind',10)
    if kind and kind not in PERIODS:
        app.fail(400,'未知时效类型')
    expires=app.string(data,'expires',25)
    if expires:
        try:
            expires=dt.datetime.strptime(expires,'%Y-%m-%dT%H:%M').replace(tzinfo=SH).isoformat(timespec='minutes')
        except ValueError:
            app.fail(400,'请填写北京时间')
    p.update(kind=kind,expires=expires,archived=data.get('archived') is True)
    title=app.string(data,'title',200 if ref.startswith('doc:') else 1000,True)
    body=app.string(data,'body',100000 if ref.startswith('doc:') else 10000,True)
    if current:
        old=current['policy']
        changed=(title,body)!=(current['title'],current['body'])
        if ref.startswith('doc:') and changed and c.execute('SELECT 1 FROM circle_products WHERE document_id=?',(ref[4:],)).fetchone():
            app.fail(409,'此文档由制品自动生成，请编辑对应制品')
        if not changed:
            c.execute("""INSERT INTO knowledge_history(kb_id,ref,title,body,updated,actor,policy)
                VALUES(?,?,?,?,?,?,?)""",(kb,ref,title,body,current['updated'],current['actor'],json.dumps(old,ensure_ascii=False)))
        elif ref.startswith('qa:'):
            app.save_qa(c,kb,{'question':title,'answer':body},int(ref[3:]))
        else:
            app.save_document(c,app.base(c,kb),{'title':title,'content':body,'source':current['actor']},ref[4:])
        p['confirmed']=app.now() if data.get('confirm') is True else old.get('confirmed') or current['updated']
    else:
        if c.execute('SELECT count(*) FROM qa_entries WHERE kb_id=?',(kb,)).fetchone()[0]>=1000:
            app.fail(400,'QA 已达上限')
        row=app.save_qa(c,kb,{'question':title,'answer':body})
        ref='qa:'+str(row['id'])
        p['confirmed']=row['updated_at']
    p['modified']=secrets.token_hex(8)
    c.execute('INSERT OR REPLACE INTO knowledge_policy VALUES(?,?,?)',(kb,ref,json.dumps(p,ensure_ascii=False)))
    if ref.startswith('qa:'):
        index_scope(c,kb,int(ref[3:]),title,app.tokens)
    return {'ok':True,'ref':ref}


def index_scope(c,kb,ident,title,tokenize):
    policy=read_policy(c,kb,'qa:'+str(ident))
    if not policy:
        return
    words=[title]+[policy.get(k,'') for k in FIELDS[1:]]
    if policy.get('product'):
        row=c.execute('SELECT value FROM circle_products WHERE kb_id=? AND id=?',(kb,policy['product'])).fetchone()
        if row:
            p=json.loads(row[0])
            words.extend([p['character'],*(t['name'] for t in p['types'])])
    c.execute('DELETE FROM qa_fts WHERE rowid=?',(ident,))
    c.execute('INSERT INTO qa_fts(rowid,question) VALUES (?,?)',(ident,' '.join(tokenize(' '.join(words)))))
