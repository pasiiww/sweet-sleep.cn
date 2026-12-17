"""Trusted full-group broadcasts, document identity and revision management."""
import hashlib
import json
import re
import time

import governance


def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS group_notice_keys (
        kb_id TEXT NOT NULL REFERENCES bases(id) ON DELETE CASCADE,
        digest TEXT NOT NULL, doc TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        PRIMARY KEY(kb_id,digest)
    );
    CREATE INDEX IF NOT EXISTS notice_doc ON group_notice_keys(doc);
    """)


def resolve(c,kb,target):
    prefix=target.removeprefix('qq-announcement-')
    if not re.fullmatch('[a-f0-9]{8,32}',prefix):
        return None
    rows=c.execute("SELECT * FROM documents WHERE kb_id=? AND id LIKE ? LIMIT 2",
                   (kb,'qq-announcement-'+prefix+'%')).fetchall()
    return rows[0] if len(rows)==1 else None


def save(app,c,kb,doc,title,body,source,stamp,*,hold=False):
    ref='doc:'+doc
    policy=governance.read_policy(c,kb['id'],ref)
    app.save_document(c,kb,{'title':title,'content':body,'source':source},doc)
    c.execute('UPDATE documents SET updated_at=? WHERE kb_id=? AND id=?',(stamp,kb['id'],doc))
    policy['confirmed']=stamp
    if hold:
        policy['archived']=True
    # A generic title can conceal a time-sensitive notice in the body.
    if not policy.get('kind') or policy.get('notice_auto_kind'):
        sample=title.split('〔')[0]+' '+body[:3000]
        kind=governance.classify(sample)
        if kind=='长期' and re.search('工期|进度|出货|发货|开工|生产中',sample):
            kind='进度'
        if kind=='长期' and re.search('定金|尾款|上架|预约|开售|活动',sample):
            kind='活动'
        policy.update(kind=kind,notice_auto_kind=True)
    policy['notice']=True
    c.execute('INSERT OR REPLACE INTO knowledge_policy VALUES(?,?,?)',
              (kb['id'],ref,json.dumps(policy,ensure_ascii=False)))


def ingest(app,c,kb_id,data,cfg):
    """A single transaction with the event key, FTS index and history trigger."""
    import maintenance
    import learning
    if not cfg['enabled'] or data.get('author_bot'):
        return {'accepted':False,'reason':'disabled_or_bot'}
    role=data.get('member_role','')
    group=app.string(data,'group_id',128,True)
    member=app.string(data,'member_id',128,True)
    message=app.string(data,'message_id',200,True)
    content=app.string(data,'content',10000,True)
    native=app.string(data,'announcement_id',200)
    at=data.get('at')
    if type(at) not in (float,int) or not time.time()-1800 < at <= time.time()+60:
        return {'accepted':False,'reason':'expired_event'}
    if content.startswith('/') or data['broadcast'] not in ('announcement','everyone'):
        return {'accepted':False,'reason':'ignored'}
    trusted=role=='owner' or any(b['member_id']==member for b in cfg['bindings'])
    if not trusted and role!='admin':
        return {'accepted':False,'reason':'not_authorized'}
    # Admin broadcasts from outside the learning allowlist are retained for review only.
    def key(kind,value):
        return hashlib.sha256(json.dumps([kb_id,group,kind,value]).encode()).hexdigest()

    def lookup(digest):
        return c.execute("""SELECT d.* FROM documents d JOIN group_notice_keys k ON k.doc=d.id
            WHERE k.kb_id=? AND k.digest=? AND d.kb_id=?""",(kb_id,digest,kb_id)).fetchone()

    identity=key('message',message)
    event=key('event',[native,message,content]) if native else identity
    if lookup(event):
        return {'accepted':False,'reason':'duplicate'}
    clean=re.sub(r'[@＠](全体成员|全体|全员|everyone\b|all\b)','',content,flags=re.I).strip()
    cleaned=re.sub(r'^[【\[]?(?:群公告更新|更新公告|公告更新|群公告|公告)[】\]]?\s*[：:]?\s*','',clean).strip()
    if not cleaned:
        return {'accepted':False,'reason':'empty'}
    update=bool(re.match(r'^[【\[]?(?:群公告更新|公告更新|更新公告)',clean))
    label=cleaned.splitlines()[0].strip()
    topic=key('topic',label) if '\n' in cleaned and 3<=len(label)<=100 else None
    reference=data.get('reference') or {}
    linked=reference.get('message_id') if isinstance(reference,dict) else None
    ref_idx=reference.get('msg_idx') if isinstance(reference,dict) else None
    previous=None
    if trusted:
        if native:
            previous=lookup(key('native',native))
        elif update:
            if linked:
                previous=lookup(key('message',linked))
            elif ref_idx:
                previous=lookup(key('idx',ref_idx))
            elif topic:
                previous=lookup(topic)
    if previous and (governance.date(previous['updated_at']).timestamp() > at or
                     previous['content'].strip()==content):
        return {'accepted':False,'reason':'older_or_unchanged'}
    doc=previous['id'] if previous else 'qq-announcement-'+event[:32]
    is_all=data['broadcast']=='everyone'
    source='QQ群 · @全体成员' if is_all else 'QQ群 · 群公告'
    title=maintenance.announcement_title(cleaned)
    if is_all:
        title=title.replace('群公告｜','全员通知｜',1)
    if not trusted:
        source+='（待核实，已归档）'
    save(app,c,app.base(c,kb_id),doc,title,content,source,learning.utc(at),hold=not trusted)
    keys={event}
    if trusted:
        keys.add(identity)
        if native:
            keys.add(key('native',native))
        if data.get('msg_idx'):
            keys.add(key('idx',data['msg_idx']))
        if topic and not is_all and not native:
            keys.add(topic)
    for digest in keys:
        c.execute('INSERT OR REPLACE INTO group_notice_keys VALUES(?,?,?)',(kb_id,digest,doc))
    return {'accepted':True,'reason':('held' if not trusted else 'updated' if previous else 'created'),
            'document_id':doc}
