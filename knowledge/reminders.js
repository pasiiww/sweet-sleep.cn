'use strict';
const reminderView = (() => {
  const el = key => $('rem-' + key);
  const dialog = el('dialog');
  let items = [], targets = [], current, requestId, generation = 0;
  const fmt = value => value ? value.slice(0,16).replace('T',' ') : '暂无';
  const route = row => (row.kind === 'qq_group' ? '群聊 ' : '私聊 ') + row.scope;
  const states = {sent:'已发送',sending:'投递中',fallback:'待补发'};
  const mode = () => el('mode').value;
  el('days').innerHTML = [...'一二三四五六日'].map((day,i) =>
    '<label><input type="checkbox" value="'+i+'">周'+day+'</label>').join('');
  const weekdays = [...el('days').querySelectorAll('input')];
  function render() {
    const q = el('search').value.trim().toLowerCase(), filter = el('filter').value;
    const rows = items.filter(r => [r.title,r.content,r.scope,r.owner_name].join(' ').toLowerCase().includes(q) &&
      (!filter || (filter==='cycle' && r.recurring) || (filter==='bot' && r.bot) ||
      (filter==='paused' && r.status==='paused') || (filter==='fallback' && r.delivery==='fallback')));
    el('count').textContent = '显示 '+rows.length+' / '+items.length+' 条 · '+items.filter(r=>r.status==='paused').length+' 条已暂停';
    el('list').innerHTML = rows.map(row => {
      const paused = row.status==='paused';
      const next = paused ? '已暂停' : '下一次 '+fmt(row.next);
      const summary = row.recurring ? row.description : '截止 '+fmt(row.due)+' · '+row.description;
      return `<article class="gov-row" data-id="${row.id}">
        <span class="badge">${row.recurring?'周期提醒':'DDL / 定时'}</span>
        <div><strong>#${row.id}　${esc(row.title)}</strong>
        ${row.content?'<p>'+esc(row.content)+'</p>':''}
        <p>${esc(next)}${row.delivery?' · '+esc(states[row.delivery]):''}</p>
        <small>${esc(summary)}<br>${esc(route(row))} · ${esc(row.bot?'机器人负责':row.owner_name+' 负责')}</small></div>
        <footer class="actions"><button data-op="edit">编辑</button><button data-op="${paused?'resume':'pause'}">${paused?'恢复':'暂停'}</button>
        <button data-op="complete">完成</button><button class="danger" data-op="delete">删除</button></footer>
      </article>`;
    }).join('') || '<div class="gov-row">暂无匹配的提醒</div>';
  }
  async function load() {
    const seq = ++generation, kb = el('base').value;
    items=[]; targets=[]; el('list').replaceChildren(); el('new').disabled=!kb;
    el('count').textContent=kb?'正在读取提醒…':'请先创建知识库';
    if (!kb) return;
    try {
      const result=await api('reminders?kb_id='+encodeURIComponent(kb));
      if (seq!==generation) return;
      items=result.items; targets=result.targets;
      render();
    } catch (e) { if(seq===generation) el('count').textContent=e.message; }
  }
  function setOptions() {
    el('options').innerHTML=targets.filter(t=>t.kind===el('kind').value)
      .map(t=>'<option value="'+esc(t.scope)+'"></option>').join('');
  }
  function showFields() {
    const m = mode();
    for (const [id,show] of Object.entries({date:['once','ddl','interval'].includes(m),
      month:m==='month',time:['daily','week','month'].includes(m),step:m==='interval'})) {
      el(id+'-wrap').hidden=!show;
      el(id).disabled=!show;
      el(id).required=show;
    }
    el('days').hidden=m!=='week';
    el('date-label').textContent=m==='interval'?'首次提醒':m==='ddl'?'截止时间':'提醒时间';
    el('description').textContent=m==='keep'?current?.description || '':m==='ddl'?'按剩余时间安排提前提醒，截止时再提醒一次。':
      m==='once'?'仅在指定时间投递一次。':'持续重复，直到暂停、完成或删除。';
  }
  function edit(row) {
    current=row;
    requestId=crypto.randomUUID();
    el('form').reset();
    el('heading').textContent=row?'编辑提醒 #'+row.id:'新建机器人提醒';
    el('target').hidden=!!row;
    el('scope').disabled=!!row;
    el('route').textContent=row?route(row)+' · '+row.owner_name+' 负责':'由社团娘向指定会话发送纯文本，不会自动 @ 群友。';
    el('title').value=row?.title || '';
    el('body').value=row?.content || '';
    el('mode').options[0].disabled=!row;
    el('mode').value=row?'keep':'once';
    el('date').value=(row?.rule.start || row?.due || '').slice(0,16);
    el('time').value=row?.rule.time || '09:00';
    el('step').value=row?.rule.every_minutes || 60;
    el('month').value=row?.rule.month_day || 1;
    weekdays.forEach((box,i)=>box.checked=!!row?.rule.weekdays?.includes(i));
    el('error').textContent='';
    setOptions(); showFields(); dialog.showModal();
  }
  el('form').onsubmit=e=>{
    e.preventDefault();
    const m=mode(), date=el('date').value, time=el('time').value;
    const payload={kb_id:el('base').value,title:el('title').value.trim(),content:el('body').value.trim(),
      ...(current?{action:'update',id:current.id}:{action:'add',kind:el('kind').value,scope:el('scope').value.trim(),request_id:requestId})};
    if(!payload.title){el('error').textContent='请填写事项名称';return;}
    if(m==='once'||m==='ddl'){payload.due=date;payload.rule=m==='once'?{times:[date]}:{};}
    if(m==='week'||m==='daily'){
      const days=weekdays.filter(b=>m==='daily'||b.checked).map(b=>Number(b.value));
      if(!days.length){el('error').textContent='请选择每周的提醒日';return;}
      payload.rule={weekdays:days,time};
    }
    if(m==='month')payload.rule={month_day:el('month').valueAsNumber,time};
    if(m==='interval')payload.rule={every_minutes:el('step').valueAsNumber,start:date};
    busy(el('save'),async()=>{
      try{
        await api('reminders','POST',payload);
        dialog.close(); toast('提醒已保存'); await load();
      } catch(err){el('error').textContent=err.message;}
    });
  };
  el('list').onclick=e=>{
    const btn=e.target.closest('[data-op]');
    if(!btn)return;
    const row=items.find(x=>x.id===Number(btn.closest('article').dataset.id)), action=btn.dataset.op;
    if(action==='edit'){edit(row);return;}
    if(['delete','complete'].includes(action)&&!confirm('确定'+btn.textContent+'「'+row.title+'」并停止后续提醒吗？'))return;
    busy(btn,async()=>{await api('reminders','POST',{kb_id:el('base').value,id:row.id,action});await load();});
  };
  el('cancel').onclick=el('close').onclick=()=>dialog.close();
  el('kind').onchange=()=>{el('scope').value='';setOptions();};
  el('mode').onchange=showFields;
  el('new').onclick=()=>edit(null);
  el('reload').onclick=el('base').onchange=load;
  el('search').oninput=el('filter').onchange=render;
  return {
    clear(){
      ++generation;items=[];targets=[];current=null;dialog.close();el('form').reset();
      for(const key of ['list','base','options','route','description','count'])el(key).replaceChildren();
      el('search').value=el('filter').value='';
    },
    open(){
      el('base').innerHTML=state.bases.map(b=>'<option value="'+esc(b.id)+'">'+esc(b.name)+'</option>').join('');
      el('base').value=state.selected || state.bases[0]?.id || '';
      load();
    }
  };
})();
