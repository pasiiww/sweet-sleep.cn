"""Persistent, conversation-scoped deadline reminders."""
import json
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))


def init(c):
    c.execute('''CREATE TABLE IF NOT EXISTS ddl_items (
      id INTEGER PRIMARY KEY AUTOINCREMENT, kb TEXT NOT NULL, kind TEXT NOT NULL,
      scope TEXT NOT NULL, creator TEXT NOT NULL, owner TEXT NOT NULL,
      owner_name TEXT NOT NULL, title TEXT NOT NULL, due REAL NOT NULL,
      rule TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', request_id TEXT NOT NULL,
      UNIQUE(kb,kind,scope,request_id))''')
    c.execute('''CREATE TABLE IF NOT EXISTS ddl_reminders (
      id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL REFERENCES ddl_items(id),
      at REAL NOT NULL, state TEXT NOT NULL DEFAULT 'pending', lease TEXT NOT NULL DEFAULT '',
      leased_until REAL NOT NULL DEFAULT 0, UNIQUE(item_id,at))''')
    if 'event' not in {row[1] for row in c.execute('PRAGMA table_info(ddl_reminders)')}:
        c.execute("ALTER TABLE ddl_reminders ADD COLUMN event TEXT NOT NULL DEFAULT 'reminder'")
    columns = {r[1] for r in c.execute('PRAGMA table_info(ddl_items)')}
    if 'recurring' not in columns:
        c.execute("ALTER TABLE ddl_items ADD COLUMN recurring INTEGER NOT NULL DEFAULT 0")
    if 'content' not in columns:
        c.execute("ALTER TABLE ddl_items ADD COLUMN content TEXT NOT NULL DEFAULT ''")
    c.execute('CREATE INDEX IF NOT EXISTS ddl_schedule ON ddl_items(kb,status,recurring,due)')
    c.execute('CREATE INDEX IF NOT EXISTS ddl_queue ON ddl_reminders(state,at)')
    c.execute('CREATE TABLE IF NOT EXISTS ddl_migrations (name TEXT PRIMARY KEY)')
    if c.execute("INSERT OR IGNORE INTO ddl_migrations(name) VALUES('default_half_hour_v1')").rowcount:
        c.execute('''INSERT OR IGNORE INTO ddl_reminders(item_id,at)
          SELECT id,due-1800 FROM ddl_items
          WHERE status='active' AND rule='{}' AND due-1800>?''', (time.time(),))
    if c.execute("INSERT OR IGNORE INTO ddl_migrations(name) VALUES('early_morning_v1')").rowcount:
        for row in c.execute("SELECT id,due,rule FROM ddl_items WHERE status='active'").fetchall():
            try:
                rule = json.loads(row['rule'])
                start = rule.get('created_at')
                if not rule.get('default_policy') or start is None or not default_rule(row['due'], start).get('early_morning'):
                    continue
                morning = datetime.fromtimestamp(start, TZ).replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
                rule['early_morning'] = True
                c.execute('UPDATE ddl_items SET rule=? WHERE id=?', (json.dumps(rule, ensure_ascii=False), row['id']))
                if morning > time.time():
                    c.execute('INSERT OR IGNORE INTO ddl_reminders(item_id,at) VALUES(?,?)', (row['id'], morning))
            except (ValueError, TypeError, KeyError, OverflowError, AttributeError):
                continue


def parse_date(value):
    value = datetime.fromisoformat(value)
    return (value.replace(tzinfo=TZ) if value.tzinfo is None else value).timestamp()


def describe_rule(rule):
    if not rule:
        return '原默认提醒规则（以已安排时间为准）'
    if rule.get('default_policy'):
        description = {'short': '剩余时间过半及到时提醒', 'medium': '截止前30分钟及到时提醒',
                       'long': '截止当天及提前1、2、4、7、15天的上午9点，以及到时提醒'}[rule['default_policy']]
        return description + ('；另在当天上午9点提醒' if rule.get('early_morning') else '')
    parts = []
    if rule.get('times'):
        values = rule['times']
        parts.append('指定时间：' + '、'.join(values[:6]) + (f'等共{len(values)}次' if len(values) > 6 else ''))
    if rule.get('every_minutes'):
        parts.append('自' + rule['start'] + '起每' + str(rule['every_minutes']) + '分钟')
    if rule.get('month_day'):
        parts.append(f"每月{rule['month_day']}日 " + rule.get('time','09:00') + '（当月无此日跳过）')
    if rule.get('weekdays'):
        days = '一二三四五六日'
        parts.append(('每天' if set(rule['weekdays']) == set(range(7)) else '每周' + '、'.join(days[d] for d in rule['weekdays'])) + ' ' + rule.get('time', '09:00'))
    return '；'.join(parts) or '没有设置提醒'


def owner_context(c, kb, kind, scope, owner):
    """Expose only the current speaker's deadlines within the current conversation."""
    if kind not in ('qq_group', 'qq_private') or not scope or not owner:
        return []
    init(c)
    rows = c.execute("""SELECT id,title,due,rule,recurring,owner FROM ddl_items
        WHERE kb=? AND kind=? AND scope=? AND (owner=? OR owner='') AND status='active'
        ORDER BY due LIMIT 20""", (kb, kind, scope, owner)).fetchall()
    return [{'id': r['id'], 'title': r['title'],
             'due': datetime.fromtimestamp(r['due'], TZ).isoformat(),
             'bot':not r['owner'], 'recurring':bool(r['recurring']), 'reminder_rule': describe_rule(json.loads(r['rule']))} for r in rows]


def default_rule(due, now):
    remaining = due - now
    rule = {'default_policy': 'short' if remaining < 3600 else 'medium' if remaining <= 86400 else 'long',
            'created_at': now}
    start, end = datetime.fromtimestamp(now, TZ), datetime.fromtimestamp(due, TZ)
    morning = start.replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
    if start.hour < 4 and start.date() == end.date() and now < morning < due:
        rule['early_morning'] = True
    return rule


def schedule(due, rule, now):
    if due > now + 50 * 366 * 86400:
        raise ValueError('截止时间不能超过50年')
    if not isinstance(rule, dict):
        raise ValueError('提醒规则格式无效')
    end = datetime.fromtimestamp(due, TZ)
    times = set()
    if rule.get('default_policy'):
        policy = rule['default_policy']
        if policy not in ('short', 'medium', 'long') or not {'default_policy', 'created_at'} <= set(rule) or set(rule) - {'default_policy', 'created_at', 'early_morning'} or type(rule.get('early_morning', False)) is not bool:
            raise ValueError('默认提醒规则无效')
        start = float(rule['created_at'])
        times.add(due)
        if rule.get('early_morning'):
            times.add(datetime.fromtimestamp(start, TZ).replace(hour=9, minute=0, second=0, microsecond=0).timestamp())
        if policy == 'short':
            times.add(start + (due-start)/2)
        elif policy == 'medium':
            times.add(due - 1800)
        else:
            for day in (0, 1, 2, 4, 7, 15):
                date = end.date() - timedelta(days=day)
                times.add(datetime.combine(date, datetime.min.time(), TZ).replace(hour=9).timestamp())
    elif not rule:
        times.add(due - 1800)
        days = [0, 1, 2, 4, 7, 15, 30, 60, 90]
        n, step = 90, 60
        while n < (due-now)/86400 and n < 10000:
            n += step
            days.append(n)
            step *= 2
        for day in days:
            date = end.date() - timedelta(days=day)
            t = datetime.combine(date, datetime.min.time(), TZ).replace(hour=9).timestamp()
            if day == 0 and t >= due:
                t = due - 3600
            times.add(t)
    else:
        if not isinstance(rule, dict) or set(rule) - {'times', 'every_minutes', 'start', 'weekdays', 'time'}:
            raise ValueError('提醒规则格式无效')
        if not isinstance(rule.get('times', []), list) or len(rule.get('times', [])) > 2000:
            raise ValueError('提醒时间列表最多2000项')
        for value in rule.get('times', []):
            times.add(parse_date(value))
        if rule.get('every_minutes'):
            interval = int(rule['every_minutes'])
            if interval < 5 or interval > 525600:
                raise ValueError('提醒间隔须为5分钟至365天')
            t = parse_date(rule['start'])
            if t < now:
                t += max(0, int((now-t)//(interval*60))) * interval*60
            while t <= due and len(times) <= 2000:
                times.add(t)
                t += interval * 60
        if 'weekdays' in rule:
            weekdays = rule['weekdays']
            if not isinstance(weekdays, list) or not weekdays or any(type(d) is not int or d not in range(7) for d in weekdays):
                raise ValueError('星期必须为0至6（周一为0）')
            hour, minute = map(int, rule.get('time', '09:00').split(':'))
            start = parse_date(rule['start']) if rule.get('start') else now
            day = datetime.fromtimestamp(max(now,start), TZ).date()
            while day <= end.date() and len(times) <= 2000:
                if day.weekday() in weekdays:
                    at = datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()
                    if at >= start:
                        times.add(at)
                day += timedelta(days=1)
    result = sorted(t for t in times if now < t <= due)
    if len(result) > 2000:
        raise ValueError('提醒次数不能超过2000次')
    return result


def next_time(rule, now):
    """One strictly future occurrence in Beijing time, even after a long outage."""
    if not isinstance(rule, dict):
        raise ValueError('周期规则格式无效')
    if 'every_minutes' in rule:
        interval = rule['every_minutes']
        if (type(interval) is not int or not 5 <= interval <= 525600
                or set(rule) - {'every_minutes', 'start'}):
            raise ValueError('间隔须为5分钟至365天，且需指定起始时间')
        start = parse_date(rule['start'])
        step = interval * 60
        result = start + max(0, int((now - start) // step) + 1) * step
    else:
        days = rule.get('weekdays')
        month = rule.get('month_day')
        if month is not None:
            if type(month) is not int or not 1 <= month <= 31 or 'weekdays' in rule:
                raise ValueError('每月日期应为1至31')
        elif not isinstance(days, list) or not days or any(type(d) is not int or d not in range(7) for d in days):
            raise ValueError('请选择每周的提醒日，周一为0，周日为6')
        if set(rule) - {'weekdays', 'month_day', 'time', 'start'}:
            raise ValueError('请只指定一种周期规则')
        clock = rule.get('time', '09:00')
        if not isinstance(clock, str):
            raise ValueError('提醒时刻应为HH:MM')
        hour, minute = map(int, clock.split(':'))
        start = parse_date(rule['start']) if rule.get('start') else now
        day = datetime.fromtimestamp(max(now, start), TZ).replace(hour=hour, minute=minute, second=0, microsecond=0)
        while (day.timestamp() <= now or day.timestamp() < start or
               (day.day != month if month else day.weekday() not in days)):
            day += timedelta(days=1)
        result = day.timestamp()
    if result > now + 50 * 366 * 86400:
        raise ValueError('首次提醒不能超过50年')
    return result


def plan(due, raw, now, old=None):
    rule = json.loads(raw) if raw else json.loads(old['rule']) if old else {}
    if not isinstance(rule, dict):
        raise ValueError('提醒规则应为对象')
    recurring = not due and (old is None or old['recurring'] or bool(raw and
        any(key in rule for key in ('every_minutes', 'weekdays', 'month_day'))))
    if recurring:
        end = next_time(rule, now)
        return end, rule, [end], 1
    end = parse_date(due) if due else old['due']
    if end <= now:
        raise ValueError('截止时间必须在未来')
    if due and old and not raw:
        if old['recurring'] or rule.get('default_policy'):
            rule = default_rule(end, now)
        elif set(rule) == {'times'} and len(rule['times']) == 1 and parse_date(rule['times'][0]) == old['due']:
            rule = {'times':[due]}
    if not rule and (raw or not old):
        rule = default_rule(end, now)
    times = schedule(end, rule, now)
    if not times:
        raise ValueError('没有未来的提醒时间，请检查规则和截止时间')
    return end, rule, times, 0


def reschedule(c, item, times):
    c.execute("DELETE FROM ddl_reminders WHERE item_id=? AND event='reminder' AND state<>'sent'", (item,))
    c.executemany('INSERT OR IGNORE INTO ddl_reminders(item_id,at) VALUES(?,?)', [(item,t) for t in times])


def advance_cycles(c, kb, now):
    # Keep one future occurrence and at most one outstanding catch-up per task.
    rows = c.execute("""SELECT id,rule FROM ddl_items
        WHERE kb=? AND recurring=1 AND status='active' AND due<=?""", (kb,now)).fetchall()
    for row in rows:
        item = row['id']
        future = next_time(json.loads(row['rule']), now)
        c.execute("""DELETE FROM ddl_reminders WHERE item_id=? AND event='reminder' AND
          state IN ('fallback','pending') AND at < (SELECT max(at) FROM ddl_reminders
          WHERE item_id=? AND event='reminder' AND at<=?)""", (item,item,now))
        c.execute('INSERT OR IGNORE INTO ddl_reminders(item_id,at) VALUES(?,?)', (item,future))
        c.execute('UPDATE ddl_items SET due=? WHERE id=?', (future,item))
        c.execute("DELETE FROM ddl_reminders WHERE item_id=? AND state='sent' AND at<?", (item,now-30*86400))


def manage(c, kb, kind, scope, creator, mentions, request_id, action, item_id=0, title='', due='', owner='current', rule_json='', creator_name='', content=None, *, admin=False):
    init(c)
    if not scope or not creator or not request_id:
        return {'error': '缺少会话或消息身份，无法操作'}
    if action == 'list':
        rows = c.execute("""SELECT id,title,due,owner_name,status,rule,recurring,content FROM ddl_items
            WHERE kb=? AND kind=? AND scope=? AND status IN ('active','paused') ORDER BY due LIMIT 100""",
            (kb,kind,scope)).fetchall()
        return {'items': [dict(r) | {'due': datetime.fromtimestamp(r['due'], TZ).isoformat()} for r in rows]}
    if len(title) > 200 or (content is not None and len(content) > 800):
        return {'error':'标题最多200字，提醒正文最多800字'}
    if action == 'add':
        if not title.strip():
            return {'error':'请填写事项名称'}
        if not due and not rule_json:
            return {'error':'请指定截止时间或周期规则'}
        owners = {'current': (creator, creator_name.strip()[:100] or '你'), 'bot': ('', '社团娘')}
        owners.update({m['key']: (m['openid'], m['name']) for m in mentions})
        if owner not in owners:
            return {'error': '负责人无法确认，请让用户明确指定自己或在当前消息中@负责人'}
        member, name = owners[owner]
        now = time.time()
        try:
            end, rule, times, recurring = plan(due, rule_json, now)
        except (ValueError, TypeError, KeyError, OverflowError, OSError, AttributeError) as exc:
            return {'error': '时间或提醒规则无效：' + str(exc)}
        inserted = c.execute("""INSERT OR IGNORE INTO ddl_items
            (kb,kind,scope,creator,owner,owner_name,title,due,rule,request_id,recurring,content)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (kb,kind,scope,creator,member,name,title.strip(),end,
            json.dumps(rule,ensure_ascii=False),request_id,recurring,(content or '').strip())).rowcount
        row = c.execute('SELECT * FROM ddl_items WHERE kb=? AND kind=? AND scope=? AND request_id=?',
                        (kb,kind,scope,request_id)).fetchone()
        if inserted:
            reschedule(c, row['id'], times)
            if kind == 'qq_group' and member and not admin:
                c.execute("INSERT INTO ddl_reminders(item_id,at,event) VALUES(?,?,'created')", (row['id'], now))
        else:
            times = [r[0] for r in c.execute("SELECT at FROM ddl_reminders WHERE item_id=? AND event='reminder' ORDER BY at",(row['id'],))]
        return {'ok': True, 'id': row['id'], 'title': row['title'], 'due': datetime.fromtimestamp(row['due'], TZ).isoformat(),
                'owner': row['owner_name'], 'bot': not row['owner'], 'recurring': bool(row['recurring']),
                'reminder_rule': describe_rule(json.loads(row['rule'])), 'reminders': [datetime.fromtimestamp(t,TZ).isoformat() for t in times]}
    if action not in ('complete','delete','pause','resume','update'):
        return {'error':'不支持的操作'}
    row = c.execute("""SELECT * FROM ddl_items WHERE id=? AND kb=? AND kind=? AND scope=?
                        AND status IN ('active','paused')""", (item_id,kb,kind,scope)).fetchone()
    if not row:
        return {'error':'未找到该事项'}
    if not admin and row['creator'] != creator:
        return {'error':'只有创建者可以更改事项'}
    if c.execute("SELECT 1 FROM ddl_reminders WHERE item_id=? AND state='sending' AND leased_until>?",
                 (item_id,time.time())).fetchone():
        return {'error':'提醒投递中，请稍后重试'}
    result = {'ok':True, 'id':item_id, 'title':row['title']}
    if action == 'update':
        if due or rule_json:
            try:
                end, rule, times, recurring = plan(due, rule_json, time.time(), row)
            except (ValueError, TypeError, KeyError, OverflowError, OSError, AttributeError) as exc:
                return {'error':'时间或提醒规则无效：' + str(exc)}
            c.execute('UPDATE ddl_items SET due=?,rule=?,recurring=? WHERE id=?',
                      (end,json.dumps(rule,ensure_ascii=False),recurring,item_id))
            reschedule(c, item_id, times)
            result.update(due=datetime.fromtimestamp(end,TZ).isoformat(), recurring=bool(recurring),
                          reminders=[datetime.fromtimestamp(t,TZ).isoformat() for t in times])
        result['title'] = title.strip() or row['title']
        c.execute('UPDATE ddl_items SET title=?,content=? WHERE id=?',
                  (result['title'],row['content'] if content is None else content.strip(),item_id))
    else:
        if action == 'resume':
            if row['status'] != 'paused':
                return {'error':'该提醒未暂停'}
            if row['recurring']:
                end = next_time(json.loads(row['rule']),time.time())
                c.execute('UPDATE ddl_items SET due=? WHERE id=?',(end,item_id))
                reschedule(c, item_id, [end])
            elif row['due'] <= time.time():
                return {'error':'已过截止时间，请先修改时间'}
            else:
                c.execute("DELETE FROM ddl_reminders WHERE item_id=? AND state<>'sent' AND at<=?", (item_id,time.time()))
        status = {'pause':'paused','resume':'active','complete':'completed','delete':'deleted'}[action]
        c.execute('UPDATE ddl_items SET status=? WHERE id=?', (status,item_id))
        if status in ('completed','deleted'):
            c.execute("DELETE FROM ddl_reminders WHERE item_id=? AND state<>'sent'", (item_id,))
        result['status'] = status
    return result


def dashboard(c, kb):
    init(c)
    rows = c.execute("""SELECT i.*, (SELECT MIN(at) FROM ddl_reminders
        WHERE item_id=i.id AND event='reminder' AND state='pending') AS upcoming,
        (SELECT state FROM ddl_reminders WHERE item_id=i.id AND event='reminder'
        AND state<>'pending' ORDER BY at DESC LIMIT 1) AS delivery
        FROM ddl_items i WHERE kb=? AND status IN ('active','paused') ORDER BY due""", (kb,))
    items = []
    for r in rows:
        rule = json.loads(r['rule'])
        items.append({k:r[k] for k in ('id','kind','scope','title','content','status','owner_name','recurring','delivery')} |
            {'bot':not r['owner'], 'rule':rule, 'description':describe_rule(rule),
             'due':datetime.fromtimestamp(r['due'],TZ).isoformat(timespec='minutes'),
             'next':datetime.fromtimestamp(r['upcoming'],TZ).isoformat(timespec='minutes') if r['upcoming'] else ''})
    targets = c.execute("""SELECT DISTINCT origin, CASE WHEN origin='qq_group' THEN group_id ELSE user_id END
        FROM conversation_memory_scopes WHERE kb_id=? AND origin IN ('qq_group','qq_private') ORDER BY updated DESC LIMIT 300""", (kb,))
    return {'items':items,'targets':[{'kind':r[0],'scope':r[1]} for r in targets if r[1]]}


def admin_action(c, kb, data):
    init(c)
    action = data.get('action')
    if action == 'add':
        kind, scope = data.get('kind'), data.get('scope')
        if kind not in ('qq_group','qq_private') or not isinstance(scope,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',scope):
            return {'error':'请指定群或私聊 OpenID'}
        if not isinstance(data.get('request_id'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,100}',data['request_id']):
            return {'error':'缺少请求编号'}
        creator, request = 'admin:console', 'console:' + data['request_id']
    elif action in ('update','pause','resume','complete','delete') and type(data.get('id')) is int:
        row = c.execute('SELECT kind,scope FROM ddl_items WHERE kb=? AND id=?',(kb,data['id'])).fetchone()
        if not row:
            return {'error':'未找到该事项'}
        kind, scope = row
        creator, request = 'admin:console', 'edit'
    else:
        return {'error':'操作无效'}
    if any(not isinstance(data[k],str) for k in ('title','content','due') if k in data):
        return {'error':'标题、正文和时间必须为文字'}
    if 'rule' in data and not isinstance(data['rule'],dict):
        return {'error':'规则格式错误'}
    return manage(c,kb,kind,scope,creator,[],request,action,item_id=data.get('id',0),
                  title=data.get('title',''),content=data.get('content'),due=data.get('due',''),
                  owner='bot',rule_json=json.dumps(data['rule']) if 'rule' in data else '',admin=True)


def claim(c, kb, mode, kind='', scope=''):
    init(c)
    now = time.time()
    c.execute('UPDATE ddl_reminders SET state=CASE WHEN state="sending" THEN "fallback" ELSE state END,lease="" WHERE state="sending" AND leased_until<?', (now,))
    state = 'pending' if mode == 'proactive' else 'fallback'
    c.execute('BEGIN IMMEDIATE') if not c.in_transaction else None
    advance_cycles(c, kb, now)
    sql = '''SELECT r.id,r.item_id,r.at,r.event,i.kind,i.scope,i.owner,i.creator,i.owner_name,i.title,i.due,i.rule,i.recurring,i.content FROM ddl_reminders r JOIN ddl_items i ON i.id=r.item_id WHERE i.kb=? AND i.status='active' AND r.state=? AND r.at<=?'''
    args = [kb,state,now]
    if mode == 'fallback':
        if kind == 'qq_group':
            sql += " AND i.kind='qq_group' AND i.scope=? AND r.event='reminder' AND (i.owner='' OR (i.recurring=0 AND r.at>=i.due))"
            args += [scope]
        else:
            sql += " AND ((i.kind='qq_private' AND i.scope=?) OR (i.kind='qq_group' AND ((r.event='created' AND i.creator=?) OR (r.event='reminder' AND (i.recurring=1 OR r.at<i.due) AND i.owner=?))))"
            args += [scope,scope,scope]
    rows = c.execute(sql+' ORDER BY r.at LIMIT 1',args).fetchall()
    token = secrets.token_urlsafe(24)
    for row in rows:
        c.execute("UPDATE ddl_reminders SET state='sending',lease=?,leased_until=? WHERE id=?",(token,now+120,row['id']))
    items = []
    for row in rows:
        item = dict(row)
        item['bot'] = not item['owner']
        item['reminder_rule'] = describe_rule(json.loads(item.pop('rule')))
        if item['event'] == 'created':
            next_row = c.execute("SELECT MIN(at) FROM ddl_reminders WHERE item_id=? AND event='reminder' AND at>?", (item['item_id'], now)).fetchone()
            item['next_reminder'] = next_row[0]
        items.append(item)
    return {'lease': token, 'items': items}


def ack(c, kb, token, sent):
    init(c)
    c.execute('''UPDATE ddl_reminders SET state=?,lease='',leased_until=0 WHERE lease=? AND item_id IN (SELECT id FROM ddl_items WHERE kb=?)''', ('sent' if sent else 'fallback',token,kb))
    return {'ok': True}
