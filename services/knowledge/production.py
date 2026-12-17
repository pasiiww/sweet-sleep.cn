"""Compute dated production evidence without reviving expired sales material."""
import calendar
import datetime as dt
import json
import re

import governance as gov

QUESTION = re.compile(r'进度|进展|工期|排期|做了几个|做了多少|做到哪|做完|做好|开工|完工|出货|发货|还要多久|还需多久|还差几天|还有几天|什么时候寄')
DATE = re.compile(r'(?:(20\d\d)年)?(\d{1,2})月(?:(\d{1,2})[日号]|(上旬|中旬|下旬|月底|底))')
DURATION = re.compile(r'(?P<low>\d{1,3})\s*(?:个)?(?P<u1>月|周|天)?\s*(?:(?:[-~～—至到]|[，,、]?\s*慢则)\s*(?P<high>\d{1,3})\s*(?:个)?)?(?P<unit>月|周|天)')
STATUS = re.compile(r'未开工|没有进展|没动|暂停|延期|延迟|推迟|停工|已开工|开始生产|打样中|生产中|制作中|尚未发货|还没发货|已发货|已出货|已完工|已发完|已完成生产')
PLAN = re.compile(r'工期|倒计时|预计|估计|预估|快则|还需|还要|剩余|计划|发货|出货|完工')
OTHER = re.compile(r'库存|有货|余量|售价|多少钱|价格|购买链接|付款链接|支付链接|尾款链接|定金链接|查单号|改地址|退款')


def add_units(start, n, unit):
    if unit=='月':
        y,m=divmod(start.year*12+start.month-1+n,12)
        return start.replace(year=y,month=m+1,day=min(start.day,calendar.monthrange(y,m+1)[1]))
    return start+dt.timedelta(days=n*(7 if unit=='周' else 1))


def as_date(match, anchor, roll=False):
    year,month,day,part=match.groups()
    y,m=int(year or anchor.year),int(month)
    if not year and roll and anchor.month>=10 and m<=3:
        y+=1
    last=calendar.monthrange(y,m)[1]
    lo,hi={'上旬':(1,10),'中旬':(11,20),'下旬':(21,last),'月底':(last,last),'底':(last,last)}.get(
        part,(int(day or 1),int(day or 1)))
    return dt.date(y,m,lo),dt.date(y,m,hi)


def forecast(text, stamp):
    """Use a stated start where available, otherwise mark the report-date assumption."""
    try:
        text=re.sub(r'(?<!\d)(20\d\d)[./-](\d{1,2})[./-](\d{1,2})(?!\d)',r'\1年\2月\3日',text)
        return parse_plan(text,stamp)
    except (ValueError,OverflowError):
        return None


def parse_plan(text,stamp):
    if re.search('取消|作废|不再|还未确定|未定|待定|不是|不确定|无法预计',text) or not PLAN.search(text) or re.search(r'下单后|付款后|成团后|收款后|付尾款后|补款后|确认后|工作日|订单|快递时效',text):
        return None
    anchor=stamp
    explicit=False
    for m in DATE.finditer(text):
        left=text[max(0,m.start()-9):m.start()]
        right=text[m.end():m.end()+10]
        if re.search(r'开工|开始生产|起算|开始制作',right[:6]):
            anchor=as_date(m,stamp)[0]
            explicit=True
        elif re.search(r'出货|发货|完工|完成生产|交付',right) or re.search(r'预计|预计要到|出货时间|发货时间|延期至|推迟到',left):
            if re.match(r'[，,。\s]*(?:群主|管理员|表示|确认|发布|消息)',right):
                continue
            lo,hi=as_date(m,stamp,True)
            return stamp,lo,hi,'当时预计'
    for m in DURATION.finditer(text):
        if m['u1'] and m['u1']!=m['unit']:
            continue
        if m['unit']=='月' and '个月' not in m[0]:
            continue
        if not m['high'] and not re.search('工期|倒计时|还需|还要|预计|估计|预估|剩余',text):
            continue
        low,high=int(m['low']),int(m['high'] or m['low'])
        if not 0<low<=high or high>{'月':36,'天':1095,'周':156}[m['unit']]:
            continue
        if re.search(r'(?:已过|已经|过去|推迟|延期|延迟|延后|提前|用了|耗时|前)\s*$',text[:m.start()]) or text[m.end():].startswith('前'):
            continue
        label='按开工日推算' if explicit else '按消息日暂作起点推算'
        return anchor,add_units(anchor,low,m['unit']),add_units(anchor,high,m['unit']),label
    return None


def summary(points,today):
    """One scope only. Do not export the raw historical answers to the model."""
    points=sorted(points,key=lambda p:p[0],reverse=True)
    latest=next((p for p in points if p[1]),None)
    plan=next((p for p in points if p[2]),None)
    if not latest and not plan:
        return ''
    notes=[]
    if latest:
        when,status,_,_=latest
        notes.append(f'{when} 的记录为“{status}”，距今 {(today-when).days} 天')
        if status in ('已发货','已出货','已完工','已发完','已完成生产') and (not plan or when>=plan[0]):
            return '。'.join(notes)+'。仅代表当时该批次的记录，不能证明个人订单状态。'
    if plan:
        when,_,(anchor,lo,hi,label),_=plan
        period=str(lo) if lo==hi else f'{lo} 至 {hi}'
        elapsed=(today-anchor).days
        duration=f'已过去 {elapsed} 天' if elapsed>=0 else f'距计划起点还有 {-elapsed} 天'
        notes.append(f'{when} 的工期信息，{label}，起点 {anchor}，{duration}，预计窗口为 {period}')
        if latest and latest[0]>=when and re.search('没动|未开工|没有进展|暂停|延期|延迟|推迟|停工',latest[1]):
            notes.append('后续进展有变，旧窗口可能失效，不能继续按原计划倒计时')
        elif today>hi:
            notes.append(f'原预计时间已过 {(today-hi).days} 天，需核实最新进展')
        elif today>=lo:
            notes.append('已进入预计时间范围')
        else:
            days=str((lo-today).days) if lo==hi else f'{(lo-today).days} 至 {(hi-today).days}'
            notes.append(f'按原计划还约 {days} 天')
    notes.append('仅供估算，实际完成度、是否发货仍需确认')
    return '。'.join(notes)+'。'


def project_snapshot(c,kb,query,normalize,today):
    # Without a rate or a duration, elapsed time is the only safe calculation.
    if not re.search('进度|做了几个|做了多少',query):
        return None
    rows=c.execute("""SELECT id,question,answer,updated_at FROM qa_entries WHERE kb_id=?
        AND publication='active' AND superseded_by IS NULL AND question LIKE '%生产进度%'
        ORDER BY updated_at DESC""",(kb,))
    matched={}
    for ident,title,body,updated in rows:
        match=re.search(r'新企划(.{2,28}?)(?:当前|目前|的)?生产进度',normalize(title))
        if not match or match[1] not in query:
            continue
        ref='qa:'+str(ident)
        if gov.read_policy(c,kb,ref).get('archived'):
            continue
        count=re.search(r'生产进度为(\d{1,6}[个件只])',body)
        stamp=gov.date(updated).date()
        if count and stamp<=today:
            matched.setdefault(match[1],(count[1],stamp,ref))
    if len(matched)!=1:
        return None
    name,(value,stamp,ref)=next(iter(matched.items()))
    ident='timeline:'+ref
    return {'source_type':'production','title':name+' · 最近生产记录',
            'content':f'{stamp} 记录为 {value}，距今 {(today-stamp).days} 天。没有可靠的生产速率，无法按天数推算现在的数量。',
            'updated_at':stamp.isoformat(),'source':ref,'as_of':str(today),
            'document_id':ident,'chunk_id':ident,'ordinal':0,'truncated':False,'score':0}


def timeline(c,kb,query,catalog,today=None):
    if not QUESTION.search(query) or OTHER.search(query) or re.search('我的订单|我的快递|我这单|我的单号|我的物流',query):
        return None
    today=today or dt.datetime.now(gov.SH).date()
    normalize=lambda s:gov.expand(catalog.normalize(s)).replace('阿洛普拉猫','阿洛普拉翻面猫')
    query=re.sub(r'(?<!娃)娃(?!娃)','娃娃',normalize(query))
    batches,channels,kinds=gov.dimensions(query)
    if any(len(v)>1 for v in (batches,channels,kinds)):
        return None
    products={}
    for pid,value in c.execute('SELECT id,value FROM circle_products WHERE kb_id=?',(kb,)):
        p=json.loads(value)
        if not any(normalize(name) in query for name in p['characters']):
            continue
        if kinds and not any(gov.dimensions(t['name'])[2]&kinds for t in p['types']):
            continue
        products[pid]=p
    if not products:
        return project_snapshot(c,kb,query,normalize,today)
    if len(products)!=1:
        return None
    pid,p=next(iter(products.items()))
    if len(p['types'])!=1 or len(p['characters'])!=1:
        return None
    character=normalize(p['character'])
    typ=p['types'][0]['name']
    wanted=gov.dimensions(typ)[2]
    points=[]
    entries=c.execute("""SELECT 'qa:'||id, question,substr(answer,1,1500),updated_at FROM qa_entries
        WHERE kb_id=? AND publication='active' AND superseded_by IS NULL
        UNION ALL SELECT 'doc:'||id,title,substr(content,1,3500),updated_at FROM documents
        WHERE kb_id=? AND id LIKE 'qq-announcement-%'""",(kb,kb))
    policies={r[0]:json.loads(r[1]) for r in c.execute('SELECT ref,value FROM knowledge_policy WHERE kb_id=?',(kb,))}
    for ref,title,body,updated in entries:
        policy=policies.get(ref,{})
        if policy.get('archived') or policy.get('product') not in (None,'',pid):
            continue
        if policy.get('variant') and policy['variant'] not in query:
            continue
        subject=normalize(title.split('〔')[0])
        scope=subject+' '+policy.get('batch','')+' '+policy.get('channel','')
        if not policy.get('product') and (character not in subject or not (gov.dimensions(subject)[2]&wanted)):
            continue
        b,ch,types=gov.dimensions(scope)
        if b!=batches or ch and ch!=channels or types and not types.issubset(wanted):
            continue
        if ref.startswith('qa:') and not re.search('进度|工期|制作|生产|进展|发货|出货|完工|开工',title):
            continue
        if re.search('先行|普通尾款|校服|场贩|海外版|下单后|定金进度',subject+body):
            continue
        when=gov.date(updated).date()
        if when>today:
            continue
        for line in re.split(r'[。\n；]',body):
            if not line.strip() or re.search('https?://|定金|余量|库存|付款|退款|下单|快递单号',line):
                continue
            if ref.startswith('doc:') and not re.search('工期|进度|生产|开工|出货|发货|完工|延期|打样',line):
                continue
            if any(other not in query for other in set(catalog.referenced(line))-{'翻面猫'}):
                continue
            if gov.conflicts(query,line) or gov.dimensions(line)[0]-batches:
                continue
            status=STATUS.search(line)
            known=status.group() if status and not re.search('预计|计划|可能|如果|是否|不是|并非',line[:status.start()]) else ''
            count=re.search(r'(?:生产进度为|已完成|已生产)(\d{1,5}(?:/\d{1,5})?[个件只])',line)
            if count and not re.search('预计|计划|可能|目标',line[:count.start()]):
                known='已记录 '+count[1]
            plan=forecast(line,when)
            if known or plan:
                points.append((when,known,plan,ref))
    content=summary(points,today)
    if not content:
        return None
    ident='timeline:'+pid+':'+''.join(sorted(batches))
    return {'source_type':'production','title':p['character']+typ+''.join(sorted(batches))+' · 工期推算',
            'content':content,'updated_at':max(p[0] for p in points).isoformat(),
            'document_id':ident,'chunk_id':ident,'ordinal':0,'truncated':False,
            'source':'、'.join(dict.fromkeys(p[3] for p in points))[:400],'as_of':str(today),'score':0}
