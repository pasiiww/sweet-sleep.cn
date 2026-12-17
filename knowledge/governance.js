'use strict';
const governanceView = (() => {
  const el = id => $('gov-' + id);
  const form = el('form'), dialog = el('dialog'), f = form.elements;
  const labels = {all:'全部',current:'生效',pending:'待审核',expired:'已过期',soon:'即将到期',issues:'冲突与疑点',archived:'已归档'};
  const reasons = {skipped_ambiguous_question:'范围不明',skipped_scope_mismatch:'范围冲突',skipped_possible_duplicate:'疑似重复',needs_review_existing:'更新待核实'};
  const option = (value,name) => '<option value="'+esc(value)+'">'+esc(name)+'</option>';
  const when = stamp => stamp ? new Date(stamp).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}) : '长期有效';
  const text = value => '<div class="gov-text">'+esc(value)+'</div>';
  const name = p => [p.series,p.character,p.types.map(t=>t.name).join(' / ')].filter(Boolean).join(' · ');
  let products=[],items=[],issues=[],tab='all',page=0,sequence=0,selected=null,kb='';
  const path = () => 'bases/'+encodeURIComponent(kb)+'/governance';
  const options = () => products.map(p=>option(p.id,name(p))).join('');
  const productName = id => products.find(p=>p.id===id);
  const scope = r => [productName(r.product)?.character,r.batch,r.channel,r.variant,r.attribute].filter(Boolean).join(' · ');
  function draw(){
    const product=el('product').value,batch=el('batch').value,word=el('search').value.trim().toLowerCase().replace(/^#/,'');
    const match = r => (!product || (product==='-'?!r.product:r.product===product)) && (!batch || r.batch===batch)
       && [r.ref,r.title,scope(r)].join(' ').toLowerCase().includes(word);
    const rows=items.filter(match);
    const todo=issues.filter(i=>match({...items.find(r=>r.ref==='qa:'+i.target),title:i.title,ref:'issue:'+i.id}));
    const groups={all:rows,issues:[...todo,...rows.filter(r=>r.conflicts)],soon:rows.filter(r=>r.status==='current'&&r.due&&Date.parse(r.due)-Date.now()<86400000)};
    for(const key of ['current','pending','expired','archived'])groups[key]=rows.filter(r=>r.status===key);
    el('tabs').innerHTML=Object.entries(labels).map(([key,label])=>'<button data-filter="'+key+'" aria-pressed="'+(tab===key)+'">'+label+' '+groups[key].length+'</button>').join('');
    const p=productName(product);
    el('summary').innerHTML=p?'<div class="gov-info"><strong>'+esc(name(p))+'</strong> '+esc(p.types.map(t=>t.price?t.name+' ¥'+t.price:'').filter(Boolean).join(' · '))+
       ' <button data-record="product:'+esc(p.id)+'">档案版本</button><button id="gov-edit-one">编辑制品与链接</button></div>':'';
    const list=groups[tab],total=Math.max(1,Math.ceil(list.length/15));
    page=Math.min(page,total-1);
    el('list').innerHTML=list.slice(page*15,page*15+15).map(r=>{
      const issue=!!r.reason, label=issue?(reasons[r.reason]||'需核实'):labels[r.status];
      const info=issue?'提议于 '+when(r.created):[scope(r),r.kind,r.due?'复核时间 '+when(r.due):'长期有效',r.conflicts?'同范围记录 '+r.conflicts.join('、'):''].filter(Boolean).join(' · ');
      return '<div class="gov-row"><span class="badge '+(r.status==='current'&&!r.conflicts?'':'pending')+'">'+esc(label)+'</span><div><strong>'+esc(r.title)+'</strong><p class="hint">'+esc((r.ref||'建议 '+r.id)+' · '+info)+'</p></div><button data-record="'+esc(issue?'issue:'+r.id:r.ref)+'">'+(issue||r.status==='pending'?'审核':'查看 / 编辑')+'</button></div>';
    }).join('')||'<p class="empty">此分类没有记录</p>';
    el('pages').innerHTML='<span>共 '+list.length+' 条 · '+(page+1)+' / '+total+'</span><div class="actions"><button data-step="-1" '+(!page?'disabled':'')+'>上一页</button><button data-step="1" '+(page+1>=total?'disabled':'')+'>下一页</button></div>';
  }
  async function load(){
    const n=++sequence;
    kb=el('base').value;
    const prev=el('product').value, batch=el('batch').value;
    for(const id of ['list','summary','tabs','pages'])el(id).replaceChildren();
    el('add').disabled=el('product-edit').disabled=true;
    if(!kb){el('list').textContent='请先创建知识库';return;}
    const [data,catalog]=await Promise.all([api(path()),api('products?kb_id='+encodeURIComponent(kb))]);
    if(n!==sequence)return;
    items=data.items; issues=data.issues; products=catalog.items;
    el('product').innerHTML=option('','所有商品')+option('-','未关联')+options();
    if(prev==='-'||productName(prev))el('product').value=prev;
    el('batch').innerHTML=option('','全部团次')+[...new Set(items.map(r=>r.batch).filter(Boolean))].sort().map(s=>option(s,s)).join('');
    if(items.some(r=>r.batch===batch))el('batch').value=batch;
    el('add').disabled=el('product-edit').disabled=false;
    draw();
  }
  const refresh = ()=>load().catch(e=>toast(e.message));
  function open(){
    tab='all';page=0;
    el('base').innerHTML=state.bases.map(b=>option(b.id,b.name)).join('');
    el('base').value=state.selected;
    refresh();
  }
  function versions(current, history){
    if(!history.length)return '<p class="hint">暂无早期版本</p>';
    const detail = v => {
      const policy=typeof v.policy==='string'?JSON.parse(v.policy):v.policy;
      const extra=policy?[scope(policy),policy.kind,policy.expires,policy.archived?'已归档':'',policy.confirmed?'确认于 '+when(policy.confirmed):''].filter(Boolean).join(' · '):'';
      const body=current.ref.startsWith('product:')?JSON.stringify(JSON.parse(v.body),null,2):v.body;
      return '<div><strong>'+esc(v.title)+'</strong><p class="hint">'+esc(extra)+'</p>'+text(body)+'</div>';
    };
    return '<details><summary>查看修改对比 · 最近 '+history.length+' 个版本</summary>'+history.map((h,i)=>'<details><summary>'+esc(when(h.updated)+' · '+h.actor)+'</summary><div class="gov-grid"><div>更改前'+detail(h)+'</div><div>更改后'+detail(i?history[i-1]:current)+'</div></div></details>').join('')+'</details>';
  }
  async function show(ref){
    const n=sequence;
    const issue=issues.find(i=>'issue:'+i.id===ref);
    let target=issue?(issue.target?'qa:'+issue.target:''):ref;
    if(issue&&!items.some(r=>r.ref===target))target='';
    const {current:r,history}=target?await api(path()+'?ref='+encodeURIComponent(target)):{current:null,history:[]};
    if(n!==sequence)return;
    const product=target.startsWith('product:'),pending=r?.publication==='pending',doc=target.startsWith('doc:');
    selected={r,issue,kb};
    form.reset();el('error').textContent='';
    el('fields').disabled=el('fields').hidden=!!(issue||product||pending);
    el('heading').textContent=issue?'核对学习建议':product?'制品版本':pending?'审核候选问答':r?'知识详情 · '+r.ref:'新增商品事实';
    el('note').textContent=r?'更新于 '+when(r.updated)+' · '+r.actor+' · '+(r.due?'复核时间 '+when(r.due):'长期有效'):'';
    el('compare').innerHTML=issue?'<div class="gov-grid"><div>原记录'+text(r?r.title+'\n'+r.body:'未绑定')+'</div><div>学习建议'+text(issue.title+'\n'+issue.body)+'</div></div>来源摘录'+text(issue.quote):
      r?((pending||product?text(r.title)+text(product?JSON.stringify(JSON.parse(r.body),null,2):r.body):'')+versions(r,history)):'';
    if(r?.quote)el('compare').insertAdjacentHTML('afterbegin','<details><summary>来源摘录</summary>'+text(r.quote)+'</details>');
    f.namedItem('product').innerHTML=option('','不关联商品')+options();
    const defaults=r?.policy||{product:productName(el('product').value)?.id||'',batch:el('batch').value};
    for(const key of ['product','batch','variant','channel','attribute','kind'])f.namedItem(key).value=defaults[key]||'';
    for(const key of ['title','body']){
      f.namedItem(key).value=r?.[key]||'';
      f.namedItem(key).maxLength=key==='title'?(doc?200:1000):(doc?100000:10000);
    }
    f.namedItem('expires').value=(defaults.expires||'').slice(0,16);
    f.namedItem('archived').checked=!!defaults.archived;
    el('actions').innerHTML=issue?'<button type="button" data-do="dismiss">关闭建议</button><button type="button" data-do="edit" class="primary">人工修订</button>':
      pending?'<button type="button" class="danger" data-do="reject">拒绝</button><button type="button" class="primary" data-do="approve">批准</button>':
      product?'':'<button type="submit" class="primary">保存记录</button>';
    if(!dialog.open)dialog.showModal();
  }
  async function act(button,action){
    if(!selected||kb!==selected.kb||button.disabled)return;
    const {r,issue}=selected;
    button.disabled=true;
    try{
      if(action==='edit'){
        await show(r?.ref||'');
        f.namedItem('title').value=issue.title;f.namedItem('body').value=issue.body;
        el('note').textContent='请核对商品和团次。保存后回到疑点列表关闭建议。';return;
      }
      if(action==='dismiss')await api(path(),'POST',{action:'close',id:issue.id});
      else if(action==='approve'||action==='reject'){
        if(!confirm(action==='approve'?'确认信息准确并批准？过期内容仍需重新核实。':'确认拒绝这条候选？'))return;
        await api('learning/reviews/'+r.ref.slice(3)+'/'+action,'POST',{revision:r.revision});
      }else{
        const data=Object.fromEntries(new FormData(form));
        data.archived=f.namedItem('archived').checked;data.confirm=f.namedItem('confirm').checked;
        await api(path(),'POST',{...data,ref:r?.ref||'',token:r?.token||''});
      }
      dialog.close();toast('已保存');await refresh();
    }catch(e){el('error').textContent=e.message;}
    finally{button.disabled=false;}
  }
  form.onsubmit=e=>{e.preventDefault();act(e.submitter,'save');};
  el('actions').onclick=e=>{if(e.target.dataset.do)act(e.target,e.target.dataset.do);};
  el('base').onchange=()=>{page=0;refresh();};
  el('refresh').onclick=refresh;
  for(const id of ['product','batch','search'])el(id).oninput=()=>{page=0;draw();};
  el('tabs').onclick=e=>{if(e.target.dataset.filter){tab=e.target.dataset.filter;page=0;draw();}};
  el('pages').onclick=e=>{if(e.target.dataset.step){page+=Number(e.target.dataset.step);draw();}};
  el('add').onclick=()=>show('').catch(e=>toast(e.message));
  function manage(edit){
    document.querySelector('[data-view="products"]').click();
    $('product-base').value=kb;$('product-search').value='';
    loadProducts().catch(e=>toast(e.message));
    if(edit)editProduct(productName(el('product').value));
  }
  el('product-edit').onclick=()=>manage(false);
  for(const id of ['summary','list'])el(id).onclick=e=>{
    if(e.target.id==='gov-edit-one')manage(true);
    if(e.target.dataset.record)show(e.target.dataset.record).catch(err=>toast(err.message));
  };
  function clear(){
    sequence++;selected=null;items=[];products=[];issues=[];kb='';form.reset();
    for(const id of ['compare','summary','list','product','base','tabs','pages'])el(id).replaceChildren();
  }
  return {open,clear};
})();
