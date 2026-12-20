'use strict';
const $ = id => document.getElementById(id);
const state = { token: '', bases: [], selected: '', editBase: null, editDoc: null, context: '', settings: {}, embedding: false };
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
document.querySelector('.sidebar nav').insertAdjacentHTML('beforeend','<button data-view="products" class="nav-item"><span>▦</span> 社团制品</button>');
document.querySelector('.sidebar nav').insertAdjacentHTML('beforeend','<button data-view="drinks" class="nav-item"><span>☕</span> 饮品推荐</button>');
document.querySelector('.main-content .footer').insertAdjacentHTML('beforebegin',`<section id="view-drinks" class="view" hidden><section class="panel"><div class="panel-heading"><div><div class="section-kicker">RANDOM DRINK PICK</div><h2>今天喝什么 · 推荐清单</h2><p>群友发送“/今天喝什么”时，机器人会结合杭州天气，从这里推荐两款候选。可编辑品牌和饮品，也可添加、删除或恢复初始清单。</p></div><div class="actions"><button id="drink-add">＋ 添加饮品</button><button id="drink-restore">恢复初始清单</button><button id="drink-refresh">刷新</button></div></div><div class="info-box">初始内容按品牌公开的主推产品与长销经典整理，方便群内天气推荐，不代表全国销量排名；产品与供应会随地区和季节变化，请按需要维护。</div><div class="table-wrap"><table class="drink-table"><thead><tr><th>品牌</th><th>推荐饮品</th><th>适合温度</th><th>操作</th></tr></thead><tbody id="drink-rows"></tbody></table></div><div id="drink-empty" class="empty" hidden><h3>清单还是空的</h3><p>添加几项后，群友就能用“/今天喝什么”挑两款啦。</p></div><div class="panel-footer"><span id="drink-count" role="status"></span><button id="drink-save" class="primary">保存清单</button></div></section></section><section id="view-products" class="view" hidden><section class="panel"><div class="panel-heading"><div><h2>社团制品</h2><p>按系列与角色整理制品，各类型价格仅供参考，具体以平台为准。</p></div><button id="product-add" class="primary">＋ 新增制品</button></div><div class="toolbar"><label>所属知识库<select id="product-base"></select></label><label class="search-label"><input id="product-search" placeholder="搜索系列、角色、制品类型" aria-label="搜索制品"></label><button id="product-refresh">查询 / 刷新</button></div><div class="table-wrap"><table><thead><tr><th>图片</th><th>系列 / 角色</th><th>类型 / 参考价</th><th>平台链接</th><th>机器人检索</th><th>操作</th></tr></thead><tbody id="product-rows"></tbody></table></div><p id="product-empty" class="empty">暂无制品，点击右上角添加。</p></section></section>`);
document.querySelector('#view-drinks').insertAdjacentHTML('afterbegin',`<form id="drink-weather-form" class="panel form-panel drink-weather-form"><div class="section-kicker">HANGZHOU WEATHER</div><h2>杭州天气推荐</h2><p class="muted">配置和风天气 API Host 与 Key。服务端读取杭州每日最高温：高于27℃偏向冷饮，低于18℃偏向热饮；中间区间和前一天已保存的最高温预报比较，升降至少3℃时跟随变化，否则随机挑选。天气接口不含昨日实况；首次没有前一天记录、未配置或接口失败时会随机推荐。</p><div class="drink-weather-fields"><label>API Host<input id="drink-weather-host" maxlength="253" placeholder="例如：xxxx.xy.qweatherapi.com"><small>在和风天气开发者控制台的设置页查看。</small></label><label>API Key<input id="drink-weather-key" type="password" autocomplete="new-password" placeholder="留空则保留已保存的 Key"><small id="drink-weather-key-status">Key 只存放于服务端，不会返回浏览器。</small></label></div><label class="checkbox"><input id="drink-weather-clear-key" type="checkbox">清除已保存的 API Key</label><div class="actions"><button class="primary" type="submit">保存天气设置</button><button id="drink-weather-test" type="button">测试杭州天气</button></div><p id="drink-weather-status" class="hint" role="status"></p><p class="hint">天气服务由 <a href="https://www.qweather.com" target="_blank" rel="noopener noreferrer">和风天气</a> 驱动。API Key 保存在知识库服务端；后台会缓存天气15分钟。</p></form>`);
document.body.insertAdjacentHTML('beforeend',`<dialog id="product-dialog"><form id="product-form"><div class="dialog-heading"><h2 id="product-title">新增制品</h2><button type="button" id="product-close" aria-label="关闭">×</button></div><div class="product-fields"><label>制品系列名<input name="series" maxlength="150" placeholder="可留空"></label><label>角色列表<textarea name="character" rows="3" maxlength="2000" placeholder="每行一个角色，例如：爱丽丝、凯伊、日奈" required></textarea></label></div><label>图片地址<input name="image" maxlength="2000" placeholder="粘贴图片地址，或选择本地图片"></label><label>上传制品图片<input id="product-file" type="file" accept="image/png,image/jpeg,image/gif"></label><p class="hint">PNG / JPG / GIF，最大5 MB。不会加入表情包库。</p><img id="product-preview" class="sticker-preview" alt="制品图片预览" hidden><div class="panel-heading"><h3>类型与通用参考价</h3><button type="button" id="product-type-add">＋ 添加类型</button></div><p class="hint">可选多种类型，也可输入自定义类型。价格单位为元，未知可留空。</p><datalist id="product-types"><option value="徽章"><option value="亚克力立牌"><option value="挂件"><option value="色纸"><option value="明信片"><option value="毛绒娃娃"><option value="手偶"><option value="贴纸"><option value="套组"></datalist><div id="product-types-rows"></div><div class="panel-heading"><h3>平台链接</h3><button type="button" id="product-link-add">＋ 添加平台</button></div><div id="product-links-rows"></div><label>备注<textarea name="notes" rows="3" maxlength="4000"></textarea></label><label class="checkbox"><input name="searchable" type="checkbox">供机器人检索</label><p class="hint">开启后同步到知识库，回答会提示参考价格以平台为准。关闭或删除时移除对应文档。</p><div class="dialog-actions"><button type="button" id="product-cancel">取消</button><button type="submit" class="primary">保存制品</button></div></form></dialog>`);
let toastTimer;
$('product-types-rows').insertAdjacentHTML('afterend',`<div class="panel-heading"><h3>角色 × 类型：单独规格</h3><button type="button" id="product-variant-add">＋ 添加规格</button></div><p class="hint">价格或售卖情况不同时，单独维护对应组合。留空价格表示参考类型价格。未配置组合不默认有货，以平台为准。</p><div id="product-variants-rows"></div>`);
function productCharacters(){return [...new Set($('product-form').elements.character.value.split(/[\n,，、]+/).map(v=>v.trim()).filter(Boolean))];}
function productVariant(row={}){
  const characters=productCharacters(), types=[...$('product-types-rows').querySelectorAll('[data-key="name"]')].map(el=>el.value.trim()).filter(Boolean);
  if(!characters.length||!types.length){toast('先填写角色列表和制品类型');return;}
  const div=document.createElement('div');div.className='product-variant';
  const options=(values,selected)=>[...new Set([...values,...(selected?[selected]:[])])].map(v=>`<option ${v===selected?'selected':''}>${esc(v)}</option>`).join('');
  div.innerHTML=`<label>角色<select data-key="character">${options(characters,row.character)}</select></label><label>类型<select data-key="type">${options(types,row.type)}</select></label><label>单独参考价<input data-key="price" inputmode="decimal" maxlength="30" placeholder="参考类型价" value="${esc(row.price||'')}"></label><label>售卖情况<select data-key="status">${options(['待确认','在售','售罄','不售卖'],row.status||'待确认')}</select></label><button type="button">移除规格</button>`;
  div.querySelector('button').onclick=()=>div.remove();$('product-variants-rows').append(div);
}
$('product-variant-add').onclick=()=>productVariant();
let productItems=[], editingProduct=null, productRequest=0, productFile=null;
function productPreview(value){const img=$('product-preview');img.hidden=!value;img.src=value||'';}
function productRow(kind,row={}){
  const isType=kind==='types';const div=document.createElement('div');div.className='product-entry';
  div.innerHTML=`<input data-key="name" aria-label="${isType?'制品类型':'平台名称'}" placeholder="${isType?'选择或输入类型':'平台名称，如闲鱼'}" maxlength="80" ${isType?'list="product-types"':''} required value="${esc(row.name||'')}"><input data-key="${isType?'price':'url'}" aria-label="${isType?'参考价':'平台链接'}" placeholder="${isType?'参考价（元），可留空':'https://…'}" ${isType?'inputmode="decimal" maxlength="30"':'required type="url" maxlength="2000"'} value="${esc(row[isType?'price':'url']||'')}"><button type="button" aria-label="移除此行">移除</button>`;
  div.querySelector('button').onclick=()=>div.remove();$('product-'+kind+'-rows').append(div);
}
async function loadProducts(){
  const sequence=++productRequest,kb=$('product-base').value;
  if(!kb){productItems=[];$('product-rows').innerHTML='';$('product-empty').hidden=false;return;}
  const result=await api('products?kb_id='+encodeURIComponent(kb)+'&q='+encodeURIComponent($('product-search').value));if(sequence!==productRequest)return;
  productItems=result.items;$('product-empty').hidden=!!productItems.length;
  $('product-rows').innerHTML=productItems.map(r=>`<tr><td>${r.image?`<img class="sticker-preview" loading="lazy" src="${esc(r.image)}" alt="${esc(r.character)}">`:'暂无图片'}</td><td><strong>${esc(r.character)}</strong><br>${esc(r.series||'未分系列')}<br><small>${esc(new Date(r.updated_at).toLocaleString())}</small></td><td>${r.types.map(t=>`${esc(t.name)} · ${t.price!==''?'¥'+esc(t.price):'以平台为准'}`).join('<br>')}</td><td>${r.links.map(t=>`<a href="${esc(t.url)}" target="_blank" rel="noopener noreferrer">${esc(t.name)} ↗</a>`).join('<br>')||'未填写'}</td><td>${r.searchable?'已开启':'未开启'}</td><td><button data-product-edit="${r.id}">编辑</button> <button data-product-delete="${r.id}" class="text-btn danger">删除</button></td></tr>`).join('');
}
function editProduct(row=null){
  if(!$('product-base').value){toast('请先创建知识库');return;}
  editingProduct=row;productFile=null;$('product-form').reset();$('product-title').textContent=row?'编辑制品':'新增制品';
  if(row)for(const name of ['series','character','image','notes'])$('product-form').elements[name].value=row[name]||'';
  if(row)$('product-form').elements.character.value=(row.characters||[row.character]).join('\n');
  $('product-form').elements.searchable.checked=!!row?.searchable;
  $('product-types-rows').innerHTML='';$('product-links-rows').innerHTML='';
  (row?.types||[{}]).forEach(r=>productRow('types',r));(row?.links||[]).forEach(r=>productRow('links',r));
  $('product-variants-rows').innerHTML='';(row?.variants||[]).forEach(productVariant);
  productPreview(row?.image);$('product-dialog').showModal();
}
$('product-file').onchange=()=>{productFile=$('product-file').files[0]||null;if(productFile){if(productFile.size>5*1024*1024){toast('图片最大5 MB');productFile=null;$('product-file').value='';return;}const reader=new FileReader();reader.onload=()=>productPreview(reader.result);reader.readAsDataURL(productFile);}};
$('product-form').elements.image.onchange=e=>{productFile=null;$('product-file').value='';productPreview(e.target.value);};
$('product-type-add').onclick=()=>productRow('types');$('product-link-add').onclick=()=>productRow('links');
$('product-add').onclick=()=>editProduct();$('product-close').onclick=$('product-cancel').onclick=()=>$('product-dialog').close();
$('product-refresh').onclick=$('product-base').onchange=()=>loadProducts().catch(e=>toast(e.message));
$('product-search').onkeydown=e=>{if(e.key==='Enter')loadProducts().catch(e=>toast(e.message));};
$('product-rows').onclick=e=>{const b=e.target.closest('button');if(!b)return;const id=b.dataset.productEdit||b.dataset.productDelete,row=productItems.find(r=>r.id===id);if(!row)return;if(b.dataset.productEdit){editProduct(row);return;}if(confirm(`删除“${row.character}”的这条制品？已同步的检索文档也会移除。`))busy(b,async()=>{await api('products/'+id,'DELETE',{revision:row.revision});await loadProducts();toast('已删除制品');});};
$('product-form').onsubmit=e=>{
  e.preventDefault();const form=e.target;
  busy(e.submitter,async()=>{
    const data=Object.fromEntries(new FormData(form));data.searchable=form.elements.searchable.checked;data.kb_id=$('product-base').value;
    data.characters=productCharacters();
    data.variants=[...$('product-variants-rows').children].map(r=>Object.fromEntries([...r.querySelectorAll('[data-key]')].map(el=>[el.dataset.key,el.value.trim()])));
    for(const kind of ['types','links'])data[kind]=[...$('product-'+kind+'-rows').children].map(r=>Object.fromEntries([...r.querySelectorAll('[data-key]')].map(el=>[el.dataset.key,el.value.trim()])));
    if(!data.types.length)throw new Error('请至少添加一种制品类型');
    if(productFile){const response=await fetch('/knowledge/api/products/upload',{method:'POST',headers:{Authorization:'Bearer '+state.token,'Content-Type':productFile.type},body:productFile});const result=await response.json();if(!response.ok)throw new Error(result.error||'图片上传失败');data.image=result.path;form.elements.image.value=result.path;productFile=null;}
    if(editingProduct)data.revision=editingProduct.revision;
    await api('products'+(editingProduct?'/'+editingProduct.id:''),editingProduct?'PUT':'POST',data);
    $('product-dialog').close();await loadProducts();toast('制品已保存');
  });
};
function toast(message) { $('toast').textContent = message; $('toast').hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => $('toast').hidden = true, 5500); }
async function api(path, method = 'GET', body) {
  const response = await fetch('/knowledge/api/' + path, { method, headers: { Authorization: 'Bearer ' + state.token, ...(body ? { 'Content-Type': 'application/json' } : {}) }, body: body ? JSON.stringify(body) : undefined });
  let data;
  try { data = await response.json(); } catch { throw new Error('服务器响应异常，请稍后重试'); }
  if (!response.ok) { if (response.status === 401) logout(); throw new Error(data.error || '请求失败'); }
  return data;
}
async function busy(button, action) {
  if (button.disabled) return;
  const previous = button.textContent; button.disabled = true; button.textContent = '处理中…';
  try { await action(); } catch (error) { toast(error.message); }
  finally { button.disabled = false; button.textContent = previous; }
}
let drinkItems = [], drinkDefaults = [];
function renderDrinkMenu() {
  drinkItems = drinkItems.map(item=>({temperature:'both',...item}));
  $('drink-rows').innerHTML = drinkItems.map((item,index)=>`<tr data-drink-row="${index}"><td><input data-drink-brand aria-label="第 ${index+1} 项品牌" maxlength="40" placeholder="例如：古茗" value="${esc(item.brand)}"></td><td><input data-drink-product aria-label="第 ${index+1} 项饮品" maxlength="80" placeholder="例如：生椰抹茶麻薯" value="${esc(item.product)}"></td><td><select data-drink-temperature aria-label="第 ${index+1} 项适合温度"><option value="cold" ${item.temperature==='cold'?'selected':''}>冷饮</option><option value="hot" ${item.temperature==='hot'?'selected':''}>热饮</option><option value="both" ${item.temperature==='both'?'selected':''}>冷热都可</option></select></td><td><button type="button" data-drink-delete="${index}" class="row-button delete">删除</button></td></tr>`).join('');
  $('drink-empty').hidden = drinkItems.length > 0;
  $('drink-count').textContent = `共 ${drinkItems.length} 项${drinkItems.length > 300 ? ' · 最多300项' : ''}`;
}
function collectDrinkMenu() {
  return [...$('drink-rows').querySelectorAll('tr')].map(row=>({
    brand: row.querySelector('[data-drink-brand]').value.trim(),
    product: row.querySelector('[data-drink-product]').value.trim(),
    temperature: row.querySelector('[data-drink-temperature]').value
  }));
}
async function loadDrinkMenu() {
  const data = await api('drink-menu');
  drinkItems = Array.isArray(data.items) ? data.items.map(item=>({brand:item.brand,product:item.product})) : [];
  drinkDefaults = Array.isArray(data.defaults) ? data.defaults.map(item=>({brand:item.brand,product:item.product})) : [];
  renderDrinkMenu();
}
async function loadDrinkWeatherSettings() {
  const cfg=await api('drink-weather-settings');
  $('drink-weather-host').value=cfg.api_host||'';
  $('drink-weather-key').value='';
  $('drink-weather-clear-key').checked=false;
  $('drink-weather-key-status').textContent=cfg.has_key?'已保存 Key；留空可保留。':'尚未配置 Key。';
  $('drink-weather-status').textContent='';
}
$('drink-weather-form').onsubmit = event => { event.preventDefault(); busy(event.submitter, async () => {
  const cfg=await api('drink-weather-settings','PUT',{api_host:$('drink-weather-host').value.trim(),api_key:$('drink-weather-key').value.trim(),clear_key:$('drink-weather-clear-key').checked});
  $('drink-weather-key').value='';$('drink-weather-clear-key').checked=false;
  $('drink-weather-key-status').textContent=cfg.has_key?'已保存 Key；留空可保留。':'尚未配置 Key。';
  $('drink-weather-status').textContent=cfg.has_key?'设置已保存，可点击“测试杭州天气”确认。':'已保存 Host；尚未配置 Key，机器人会随机推荐。';
  toast('天气设置已保存');
}); };
$('drink-weather-test').onclick = () => busy($('drink-weather-test'), async () => {
  $('drink-weather-status').textContent='正在读取杭州天气…';
  const data=await api('drink-weather?refresh=1');
  if(!data.available){$('drink-weather-status').textContent=data.reason==='not_configured'?'请先填写 API Host 与 API Key。':'天气接口暂不可用，请检查 Host、Key 和订阅权限。';return;}
  const change=data.yesterday_max==null?'暂缺昨天的记录':`昨天预报 ${Number(data.yesterday_max).toFixed(1)}℃，变化 ${Number(data.today_max-data.yesterday_max)>0?'+':''}${Number(data.today_max-data.yesterday_max).toFixed(1)}℃`;
  $('drink-weather-status').textContent=`杭州今天最高 ${Number(data.today_max).toFixed(1)}℃；${change}。建议：${data.temperature_preference==='cold'?'冷饮':data.temperature_preference==='hot'?'热饮':'随机'}。`;
});
$('drink-refresh').onclick = () => loadDrinkMenu().catch(error=>toast(error.message));
$('drink-add').onclick = () => {
  if (drinkItems.length >= 300) { toast('最多维护300项'); return; }
  drinkItems.push({brand:'',product:''}); renderDrinkMenu();
  $('drink-rows').lastElementChild?.querySelector('[data-drink-brand]')?.focus();
};
$('drink-rows').onclick = event => {
  const button=event.target.closest('[data-drink-delete]'); if(!button)return;
  drinkItems.splice(Number(button.dataset.drinkDelete),1); renderDrinkMenu();
};
$('drink-restore').onclick = () => {
  if(!confirm('用初始推荐清单替换当前内容？还需要点击“保存清单”才会生效。'))return;
  drinkItems=drinkDefaults.map(item=>({...item})); renderDrinkMenu();
};
$('drink-save').onclick = () => busy($('drink-save'), async () => {
  const items=collectDrinkMenu();
  if(items.some(item=>!item.brand||!item.product))throw new Error('请补全每一项的品牌和饮品名称');
  const result=await api('drink-menu','PUT',{items});
  drinkItems=result.items;renderDrinkMenu();toast('饮品推荐清单已保存');
});
let groupMemoryGroups = [], groupMemoryItems = [], groupMemorySelected = null;
function setGroupMemoryBases() {
  const current = $('group-memory-base').value;
  $('group-memory-base').innerHTML = state.bases.map(b => `<option value="${esc(b.id)}">${esc(b.name)}</option>`).join('');
  $('group-memory-base').value = state.bases.some(b => b.id === current) ? current : state.selected;
}
function renderGroupMemoryGroups() {
  const current = $('group-memory-group').value;
  $('group-memory-group').innerHTML = '<option value="">请选择群聊</option>' + groupMemoryGroups.map(item =>
    `<option value="${esc(item.group_id)}">${esc(item.group_id)} · ${item.memory_count} 条记忆</option>`).join('');
  $('group-memory-group').value = groupMemoryGroups.some(item => item.group_id === current) ? current : '';
}
function renderGroupMemoryItems() {
  const group = groupMemoryGroups.find(item => item.group_id === groupMemorySelected);
  $('group-memory-rows').innerHTML = groupMemoryItems.map(item => {
    const source = item.subject === 'group' ? '群公共记忆' : `${item.first_nickname || '群成员'} · ${item.member_key}`;
    const isImpression = item.subject === 'member' && item.content.startsWith('群友印象：');
    const edit = isImpression ? `<button class="row-button" data-group-impression-edit="${esc(item.id)}">编辑印象</button>` : '';
    return `<tr data-group-memory-item="${esc(item.id)}"><td>${esc(item.content)}</td><td>${esc(source)}</td><td>${esc(new Date(item.updated * 1000).toLocaleString())}</td><td class="group-memory-actions">${edit}<button class="row-button delete" data-group-memory-delete="${esc(item.id)}">删除</button></td></tr>`;
  }).join('');
  $('group-memory-empty').hidden = groupMemoryItems.length > 0 || !groupMemorySelected;
  $('group-memory-count').textContent = groupMemorySelected ? `本群 ${groupMemoryItems.length} 条记忆` : '请选择群聊';
  $('group-memory-toggle').disabled = !groupMemorySelected;
  $('group-memory-toggle').textContent = group?.enabled === false ? '开启记忆' : '暂停记忆';
  $('group-memory-clear').disabled = !groupMemorySelected || !groupMemoryItems.length;
  $('group-memory-status').textContent = groupMemorySelected ? (group?.enabled === false ? '本群记忆已暂停，已有内容保留但不会读取或更新。' : '本群记忆已开启，群友的个人记忆与群公共记忆都在下面按群管理。') : '选择一个群聊后查看记忆。';
}
async function loadGroupMemoryGroups() {
  setGroupMemoryBases();
  const kb = $('group-memory-base').value;
  if (!kb) { groupMemoryGroups = []; groupMemorySelected = null; renderGroupMemoryGroups(); renderGroupMemoryItems(); return; }
  const result = await api('group-memories?kb_id=' + encodeURIComponent(kb));
  groupMemoryGroups = result.groups || [];
  renderGroupMemoryGroups();
  if (groupMemorySelected && groupMemoryGroups.some(item => item.group_id === groupMemorySelected)) await loadGroupMemoryItems();
  else { groupMemorySelected = ''; groupMemoryItems = []; renderGroupMemoryItems(); }
}
async function loadGroupMemoryItems() {
  const kb = $('group-memory-base').value, group = $('group-memory-group').value;
  groupMemorySelected = group;
  if (!kb || !group) { groupMemoryItems = []; renderGroupMemoryItems(); return; }
  const result = await api('group-memories?kb_id=' + encodeURIComponent(kb) + '&group_id=' + encodeURIComponent(group));
  groupMemoryItems = result.items || [];
  const summary = groupMemoryGroups.find(item => item.group_id === group);
  if (summary) summary.enabled = result.enabled;
  renderGroupMemoryItems();
}
$('group-memory-base').onchange = () => { groupMemorySelected = ''; groupMemoryItems = []; loadGroupMemoryGroups().catch(error => toast(error.message)); };
$('group-memory-group').onchange = () => loadGroupMemoryItems().catch(error => toast(error.message));
$('group-memory-refresh').onclick = () => loadGroupMemoryGroups().catch(error => toast(error.message));
let groupImpressionEditing = null;
$('group-impression-close').onclick = () => $('group-impression-dialog').close();
$('group-memory-rows').onclick = event => {
  const edit = event.target.closest('[data-group-impression-edit]');
  if (edit) {
    const item = groupMemoryItems.find(row => row.id === edit.dataset.groupImpressionEdit);
    if (!item) return;
    groupImpressionEditing = item;
    $('group-impression-text').value = item.content.replace(/^群友印象：/, '');
    $('group-impression-sentence').value = '';
    $('group-impression-dialog').showModal();
    return;
  }
  const button = event.target.closest('[data-group-memory-delete]');
  if (!button) return;
  const item = groupMemoryItems.find(row => row.id === button.dataset.groupMemoryDelete);
  if (!item || !confirm(`删除这条群聊记忆？\n${item.content}`)) return;
  busy(button, async () => {
    await api('group-memories', 'DELETE', {kb_id: $('group-memory-base').value, group_id: groupMemorySelected, item_id: item.id});
    await loadGroupMemoryGroups();
    toast('记忆已删除');
  });
};
async function saveGroupImpression(mode, button) {
  const item = groupImpressionEditing;
  const content = (mode === 'append' ? $('group-impression-sentence') : $('group-impression-text')).value.trim();
  if (!item || !content) { toast(mode === 'append' ? '请填写要追加的一句话' : '请填写完整印象'); return; }
  if (mode === 'append' && /[。！？!?；;]$/.test(content)) { toast('追加内容请填写一句话，不要加句末标点'); return; }
  if (mode === 'replace' && !await confirmDelete('用当前文本全量覆盖这位群友的印象？')) return;
  await api('group-memories', 'PUT', {kb_id: $('group-memory-base').value, group_id: groupMemorySelected,
    item_id: item.id, impression_mode: mode, content});
  $('group-impression-dialog').close(); groupImpressionEditing = null;
  await loadGroupMemoryGroups(); await loadGroupMemoryItems();
  toast(mode === 'append' ? '已追加一句印象' : '印象已全量覆盖');
}
$('group-impression-append').onclick = event => busy(event.currentTarget, () => saveGroupImpression('append', event.currentTarget));
$('group-impression-replace').onclick = event => busy(event.currentTarget, () => saveGroupImpression('replace', event.currentTarget));
$('group-memory-toggle').onclick = () => busy($('group-memory-toggle'), async () => {
  const group = groupMemoryGroups.find(item => item.group_id === groupMemorySelected);
  await api('group-memories', 'PUT', {kb_id: $('group-memory-base').value, group_id: groupMemorySelected, enabled: group?.enabled === false});
  await loadGroupMemoryItems();
  toast(group?.enabled === false ? '本群记忆已开启' : '本群记忆已暂停');
});
$('group-memory-clear').onclick = () => busy($('group-memory-clear'), async () => {
  if (!await confirmDelete('清空这个群的全部长期记忆？此操作不可恢复。')) return;
  await api('group-memories', 'DELETE', {kb_id: $('group-memory-base').value, group_id: groupMemorySelected});
  await loadGroupMemoryGroups();
  await loadGroupMemoryItems();
  toast('本群记忆已清空');
});
function logout() {
  governanceView.clear();
  reminderView.clear();
  $('sticker-add').reset();
  previewTurns.clear();
  state.token = ''; state.bases = []; state.selected = ''; state.context = '';
  $('workspace').hidden = true; $('login').hidden = false; $('token').value = '';
  document.querySelectorAll('dialog[open]').forEach(d => d.close());
  $('embedding-key').value = ''; $('answer-key').value = ''; $('doc-content').value = '';
}
$('login-form').addEventListener('submit', async event => {
  event.preventDefault(); $('login-error').textContent = '';
  await busy(event.submitter, async () => {
    state.token = $('token').value.trim();
    try { await refresh(); await loadSettings(); await loadAnswerSettings(); await loadModerationSettings(); $('login').hidden = true; $('workspace').hidden = false; $('token').value = '';
      if (location.hash === '#moderation') document.querySelector('[data-view="moderation"]').click();
    }
    catch (error) { $('login-error').textContent = error.message; state.token = ''; }
  });
});
$('logout').onclick = logout;
const views = { stickers:['表情包库','给客服回复，添一点可爱的表情。'], learning:['持续学习','将管理员确认的信息，沉淀为可持续更新的知识。'], qa: ['QA 知识库', '整理常见问题，让每次回答都有合适的参考。'], traces: ['对话 Trace', '从问题到回复，查看每次检索与模型调用的过程。'], 'group-memories':['群聊记忆','按群查看和维护共享长期记忆，群内个人记忆也在这里管理。'], aliases: ['实体别名', '统一名称，让不同称呼都能找到同一份知识。'], documents: ['知识库', '把分散的信息，变成有据可依的回答。'], retrieve: ['召回测试', '在连接大模型之前，先看看知识是否被准确找到。'], integration: ['API 接入', '把你的知识，接入任意大模型工作流。'], settings: ['模型设置', '为你的知识库，连接语义理解能力。'], moderation: ['敏感词', '查看群聊图片检测结果、敏感词命中历史和审核规则。'], drinks:['饮品推荐','维护群友“/今天喝什么”时会推荐的饮品清单。'] };
document.querySelectorAll('[data-view]').forEach(button => button.onclick = () => {
  views.reminders=['DDL 与提醒','管理机器人和成员的提醒，所有时间均为北京时间。'];
  views.govern=['商品档案与审核','核对商品事实、处理冲突和过期提醒。'];
  views.products=['社团制品','按系列与角色维护多类型制品、参考价格和平台链接。'];
  const view = button.dataset.view;
  document.querySelectorAll('.view').forEach(el => el.hidden = el.id !== 'view-' + view);
  document.querySelectorAll('[data-view]').forEach(el => el.classList.toggle('active', el === button));
  $('page-title').textContent = $('breadcrumb').textContent = views[view][0]; $('page-subtitle').textContent = views[view][1];
  $('create-base').hidden = view !== 'documents';
  if (view === 'stickers') loadStickers().catch(error=>toast(error.message));
  if (view === 'reminders') reminderView.open();
  if (view === 'govern') governanceView.open();
  if (view === 'products') {
    $('product-base').innerHTML=state.bases.map(b=>`<option value="${esc(b.id)}">${esc(b.name)}</option>`).join('');
    $('product-base').value=state.selected;loadProducts().catch(error=>toast(error.message));
  }
  if (view === 'learning') {loadLearning().catch(error=>toast(error.message));loadOwnerNotifications().catch(error=>toast(error.message));}
  if (view === 'traces') loadTraces(true).catch(error => toast(error.message));
  if (view === 'group-memories') loadGroupMemoryGroups().catch(error => toast(error.message));
  if (view === 'moderation') loadModerationStats().catch(error=>toast(error.message));
  if (view === 'drinks') {loadDrinkMenu().catch(error=>toast(error.message));loadDrinkWeatherSettings().catch(error=>toast(error.message));}
});
async function refresh() {
  const { items } = await api('bases'); state.bases = items;
  if (!items.some(b => b.id === state.selected)) state.selected = items[0]?.id || '';
  $('base-count').textContent = items.length;
  $('stats').innerHTML = [ ['知识库', items.length, '▤'], ['文档总数', items.reduce((s, b) => s + b.document_count, 0), '▧'], ['可检索分段', items.reduce((s, b) => s + b.chunk_count, 0), '⌘'] ].map(([title, count, icon]) => `<div class="stat"><div><small>${title}</small><strong>${count.toLocaleString()}</strong></div><div class="stat-icon">${icon}</div></div>`).join('');
  $('base-list').innerHTML = items.map(b => `<button class="base-card ${b.id === state.selected ? 'selected' : ''}" data-base="${b.id}"><div class="base-card-top"><span class="base-icon">▤</span><span class="badge ${b.vector_count < b.chunk_count ? 'pending' : ''}">${b.chunk_count && b.vector_count === b.chunk_count ? '向量已就绪' : '关键词检索'}</span></div><h3>${esc(b.name)}</h3><p>${esc(b.description || '为大模型准备有来源的知识')}</p><div class="base-card-bottom"><span>${b.document_count} 份文档</span><span>${b.chunk_count} 个分段</span><span>${b.vector_count} 个向量</span></div></button>`).join('');
  $('no-base').hidden = items.length > 0; $('document-panel').hidden = !state.selected;
  for (const id of ['retrieve-base', 'api-base', 'answer-base', 'aliases-base', 'qa-base', 'learning-base']) {
    const previous = $(id).value;
    $(id).innerHTML = items.map(b => `<option value="${b.id}">${esc(b.name)}</option>`).join('');
    $(id).value = items.some(b => b.id === previous) ? previous : state.selected;
  }
  setGroupMemoryBases();
  const traceBase = $('trace-base').value;
  $('trace-base').innerHTML = '<option value="">全部知识库</option>' + items.map(b => `<option value="${b.id}">${esc(b.name)}</option>`).join('');
  $('trace-base').value = items.some(b => b.id === traceBase) ? traceBase : '';
  updateExample();
  await loadAliases();
  await loadQAs(true);
  if (state.selected) {
    const selected = items.find(b => b.id === state.selected);
    $('selected-base-name').textContent = selected.name; $('selected-base-description').textContent = selected.description || '管理文档内容与召回索引';
    await loadDocuments();
  }
}
$('base-list').onclick = event => { const card = event.target.closest('[data-base]'); if (card) { state.selected = card.dataset.base; $('doc-search').value = ''; refresh().catch(e => toast(e.message)); } };
let docRequest = 0;
async function loadDocuments() {
  if (!state.selected) return;
  const requestId = ++docRequest;
  const { items } = await api(`bases/${state.selected}/documents?q=${encodeURIComponent($('doc-search').value)}`);
  if (requestId !== docRequest) return;
  $('document-list').innerHTML = items.map(d => `<tr><td title="${esc(d.title)}"><span class="doc-symbol">▧</span>${esc(d.title)}</td><td>${d.chunk_count}</td><td>${d.chars.toLocaleString()}</td><td>${esc(new Date(d.updated_at).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }))}</td><td><button class="row-button" data-edit="${d.id}">查看 / 编辑</button><button class="row-button delete" data-delete="${d.id}" data-title="${esc(d.title)}">删除</button></td></tr>`).join('');
  $('no-documents').hidden = items.length > 0; $('no-documents').querySelector('h3').textContent = $('doc-search').value ? '没有匹配的文档' : '准备好添加第一份文档了';
  $('document-total').textContent = `共 ${items.length} 份文档`;
}
let searchTimer;
$('doc-search').oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => loadDocuments().catch(e => toast(e.message)), 200); };
function openBase(edit) {
  const b = edit ? state.bases.find(b => b.id === state.selected) : null; state.editBase = b?.id || null;
  $('base-dialog-title').textContent = b ? '知识库设置' : '新建知识库'; $('base-name').value = b?.name || ''; $('base-description').value = b?.description || '';
  $('chunk-size').value = b?.chunk_size || 600; $('chunk-overlap').value = b?.overlap ?? 80; $('base-top-k').value = b?.top_k || 5;
  $('delete-base').hidden = !b; $('base-dialog').showModal();
}
$('create-base').onclick = $('first-base').onclick = () => openBase(false); $('edit-base').onclick = () => openBase(true);
document.querySelectorAll('.close-dialog').forEach(button => button.onclick = () => button.closest('dialog').close());
$('base-form').onsubmit = event => {
  event.preventDefault(); busy(event.submitter, async () => {
    const payload = { name: $('base-name').value, description: $('base-description').value, chunk_size: +$('chunk-size').value, overlap: +$('chunk-overlap').value, top_k: +$('base-top-k').value };
    const result = await api(state.editBase ? 'bases/' + state.editBase : 'bases', state.editBase ? 'PUT' : 'POST', payload);
    state.selected = result.id; $('base-dialog').close(); await refresh(); toast('知识库已保存');
  });
};
function confirmDelete(message) {
  return new Promise(resolve => { $('confirm-message').textContent = message; $('confirm-dialog').returnValue = 'cancel'; $('confirm-dialog').addEventListener('close', () => resolve($('confirm-dialog').returnValue === 'delete'), { once: true }); $('confirm-dialog').showModal(); });
}
$('delete-base').onclick = () => busy($('delete-base'), async () => {
  if (!await confirmDelete('将删除这个知识库及其全部文档、分段和向量，此操作不可撤销。')) return;
  await api('bases/' + state.editBase, 'DELETE'); $('base-dialog').close(); await refresh(); toast('知识库已删除');
});
function openDoc(document = {}) {
  state.editDoc = document.id || null; $('doc-dialog-title').textContent = document.id?.startsWith('qq-announcement-') ? '公告编号 '+document.id.replace('qq-announcement-','').slice(0,12) : document.id ? '查看 / 编辑文档' : '添加文档';
  $('doc-title').value = document.title || ''; $('doc-source').value = document.source || ''; $('doc-content').value = document.content || ''; $('doc-dialog').showModal();
}
$('create-doc').onclick = () => openDoc();
$('doc-form').onsubmit = event => { event.preventDefault(); busy(event.submitter, async () => {
  await api(state.editDoc ? 'documents/' + state.editDoc : `bases/${state.selected}/documents`, state.editDoc ? 'PUT' : 'POST', { title: $('doc-title').value, source: $('doc-source').value, content: $('doc-content').value });
  $('doc-dialog').close(); await refresh(); toast('文档已保存，关键词索引已更新');
}); };
$('document-list').onclick = async event => {
  const edit = event.target.closest('[data-edit]'), del = event.target.closest('[data-delete]');
  if (edit) await busy(edit, async () => openDoc(await api('documents/' + edit.dataset.edit)));
  if (del) await busy(del, async () => { if (await confirmDelete(`删除「${del.dataset.title}」？其分段和向量也会一起删除。`)) { await api('documents/' + del.dataset.delete, 'DELETE'); await refresh(); toast('文档已删除'); } });
};
$('import-doc').onclick = () => $('file-input').click();
$('file-input').onchange = async () => {
  const file = $('file-input').files[0]; $('file-input').value = ''; if (!file) return;
  try { if (!/\.(txt|md|markdown)$/i.test(file.name)) throw new Error('请选择 TXT 或 Markdown 文件'); if (file.size > 500000) throw new Error('文件过大，请控制在 500 KB 以内');
    const content = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
    if (content.length > 100000) throw new Error('正文超过 10 万字符，请拆分后导入');
    openDoc({ title: file.name.replace(/\.[^.]+$/, '').slice(0, 200), source: file.name, content });
  } catch (error) { toast(error instanceof TypeError ? '文件不是有效的 UTF-8 文本，请转换编码后导入' : error.message); }
};
$('embed-base').onclick = () => busy($('embed-base'), async () => {
  const kbId = state.selected;
  if (!state.settings.ready) throw new Error('请先在「模型设置」配置 Embedding 服务');
  if (!await confirmAction('生成向量将把当前知识库分段发送到你配置的 Embedding 服务，服务商可能按使用量收费。是否继续？')) return;
  let response;
  do { response = await api(`bases/${kbId}/embed`, 'POST', {}); $('embed-base').textContent = `生成中 · 剩余 ${response.remaining}`; } while (response.remaining > 0 && state.token);
  await refresh(); toast('向量生成完成');
});
function confirmAction(message) {
  $('confirm-title').textContent = '生成向量';
  const button = $('confirm-dialog').querySelector('[value="delete"]'); button.textContent = '开始生成';
  return confirmDelete(message).finally(() => { $('confirm-title').textContent = '确认删除'; button.textContent = '确认删除'; });
}
$('retrieve-base').onchange = () => { $('retrieve-top-k').value = state.bases.find(b => b.id === $('retrieve-base').value)?.top_k || 5; };
$('retrieve-form').onsubmit = event => { event.preventDefault(); busy(event.submitter, async () => {
  state.context = ''; $('context-actions').hidden = true; $('result-meta').textContent = '查询中'; $('results').innerHTML = '<div class="empty">正在检索知识库…</div>';
  try {
    const grouped = $('retrieve-groups').value.trim();
    let groups;
    if (grouped) {
      try { groups = JSON.parse(grouped); } catch { throw new Error('关键词组格式错误，例如 [["凯伊","价格"],["kei","定金"]]'); }
      if ($('retrieve-mode').value !== 'keyword') throw new Error('分组关键词请选择关键词检索模式');
    }
    const result = await api('retrieve', 'POST', { ...(grouped ? {query_groups: groups} : {}), kb_id: $('retrieve-base').value, query: $('retrieve-query').value, mode: $('retrieve-mode').value, top_k: +$('retrieve-top-k').value, max_context_chars: +$('context-budget').value });
    $('result-meta').textContent = `${result.results.length} 个片段 · ${result.elapsed_ms} ms`;
    $('results').innerHTML = result.results.length ? result.results.map(r => `<article class="result-card"><div class="result-title"><strong>[${r.citation}] ${r.source_type === 'qa' ? 'QA · ' : ''}${esc(r.title)}</strong><span class="badge">${esc(result.score_type.toUpperCase())} ${Number(r.score).toPrecision(4)}</span></div><p>${esc(r.content)}</p><small>来源：${esc(r.source || r.title)} · 分段 ${r.ordinal + 1}${r.truncated ? ' · 已按上下文预算截断' : ''}</small></article>`).join('') : '<div class="empty"><h3>没有找到相关片段</h3><p>试试不同关键词，或为知识库补充相关内容。</p></div>';
    state.context = result.context; $('context-actions').hidden = !result.context;
  } catch (error) { $('result-meta').textContent = '查询未完成'; $('results').innerHTML = `<div class="empty"><p class="error">${esc(error.message)}</p></div>`; throw error; }
}); };
async function copy(text) { try { await navigator.clipboard.writeText(text); toast('已复制'); } catch { toast('浏览器不允许自动复制，请手动选中内容复制'); } }
$('copy-context').onclick = () => copy(state.context);
function updateExample() {
  const body = JSON.stringify({ kb_id: $('api-base').value || '<知识库 ID>', query: '如何申请退款？', mode: 'keyword', top_k: 5, max_context_chars: 12000 }, null, 2);
  $('api-example').textContent = `curl '${location.origin}/knowledge/api/retrieve' \\\n  -H "Authorization: Bearer $KB_READ_TOKEN" \\\n  -H 'Content-Type: application/json' \\\n  -d '${body}'`;
}
$('api-base').onchange = updateExample; $('copy-api').onclick = () => copy($('api-example').textContent);
async function loadSettings() {
  const cfg = await api('settings'); state.settings = cfg;
  $('embedding-url').value = cfg.base_url; $('embedding-model').value = cfg.model; $('embedding-key').value = ''; $('clear-key').checked = false;
  $('key-status').textContent = cfg.has_key ? '已保存密钥。留空可保留；更换服务地址时请重新填写。' : '密钥仅存放于服务器，不会返回浏览器。';
}
$('settings-form').onsubmit = event => { event.preventDefault(); busy(event.submitter, async () => {
  await api('settings', 'PUT', { base_url: $('embedding-url').value, model: $('embedding-model').value, api_key: $('embedding-key').value, clear_key: $('clear-key').checked });
  await loadSettings(); await refresh(); $('model-test-result').textContent = ''; toast('模型配置已保存，请为知识库重新生成向量');
}); };
$('test-model').onclick = () => busy($('test-model'), async () => { const result = await api('settings/test', 'POST', {}); $('model-test-result').textContent = `连接成功 · ${result.dimensions} 维向量`; });

const answerReasons = {sensitive_word_triggered:'触发敏感词撤回',daily_quota_exhausted:"今日咨询额度已用完",ok:'模型工作正常',output_truncated:'模型输出被截断，已回退原文',missing_key:'尚未填写 API Key，将返回最相关文档',disabled:'模型已关闭，将返回最相关文档',invalid_key:'API Key 无效，将返回最相关文档',insufficient_balance:'余额不足，将返回最相关文档',access_denied:'模型无访问权限，将返回最相关文档',rate_limited:'模型限流，已回退原文',network_error:'模型网络异常，已回退原文',network_timeout:'模型请求超时，已回退原文',upstream_error:'模型服务异常，已回退原文',invalid_response:'模型响应异常，已回退原文',invalid_keywords:'检索词生成失败，已用原问题检索并回退原文',no_results:'没有检索命中，已转人工',insufficient_evidence:'资料不足以回答，已转人工',busy:'模型请求较多，已回退原文'};
let answerDefaults = '', keywordDefaults = '';
async function loadAnswerSettings() {
  const cfg = await api('answer-settings');
  const maintenance=await api('private-maintenance-settings');
  $('private-maintenance-openids').value=maintenance.openids.join('\n');
  answerDefaults = cfg.default_prompt;
  keywordDefaults = cfg.default_keyword_prompt;
  $('keyword-prompt').value = cfg.keyword_prompt;
  $('answer-enabled').checked = cfg.enabled;
  $('answer-model').value = cfg.model;
  $('admin-name').value = cfg.admin_name || '落落';
  $('admin-qq').value = cfg.admin_qq;
  $('answer-key').value = '';
  $('answer-clear-key').checked = false;
  $('answer-prompt').value = cfg.system_prompt;
  $('group-welcome').value = cfg.group_welcome || cfg.default_group_welcome;
  $('handoff-groups').value = Object.entries(cfg.handoff_groups).map(([group, ids]) => [group, ...ids].join(' ')).join('\n');
  $('answer-key-status').textContent = cfg.has_key ? '已保存密钥，留空保留原密钥。' : '尚未保存 DeepSeek 密钥。';
  $('answer-status').textContent = !cfg.enabled ? answerReasons.disabled : !cfg.has_key ? answerReasons.missing_key : cfg.last_status ? '最近状态：' + (answerReasons[cfg.last_status.reason] || cfg.last_status.reason) + ' · ' + new Date(cfg.last_status.at).toLocaleString('zh-CN') : '已配置，下一次提问将调用模型。';
}
let moderationRules = [];
let ruleSegments = [{type:'text', value:''}];
let editingRule = -1;
const ruleReserved = new Set(['\\', '(', ')', '/']);
function escapeRuleText(value) {
  return [...value].map(char => ruleReserved.has(char) ? '\\' + char : char).join('');
}
function parseRulePattern(pattern) {
  const segments = [];
  let literal = '';
  const flush = () => { if (literal) segments.push({type:'text', value:literal}); literal = ''; };
  for (let i = 0; i < pattern.length;) {
    const char = pattern[i];
    if (char === '\\' && i + 1 < pattern.length && ruleReserved.has(pattern[i + 1])) {
      literal += pattern[i + 1]; i += 2; continue;
    }
    if (char === ')') throw new Error('规则括号不完整');
    if (char === '/') throw new Error('规则分隔符位置不正确');
    if (char !== '(') { literal += char; i++; continue; }
    flush();
    let options = [], option = '', j = i + 1, closed = false;
    while (j < pattern.length) {
      const current = pattern[j];
      if (current === '\\' && j + 1 < pattern.length && ruleReserved.has(pattern[j + 1])) {
        option += pattern[j + 1]; j += 2; continue;
      }
      if (current === '(') throw new Error('不支持嵌套选项段');
      if (current === '/') { options.push(option.trim()); option = ''; j++; continue; }
      if (current === ')') { options.push(option.trim()); closed = true; break; }
      option += current; j++;
    }
    if (!closed || options.length < 2 || options.filter(value=>!value).length > 1 || !options.some(Boolean)) throw new Error('规则选项格式不完整');
    segments.push({type:'choice', choices:options.filter(Boolean), allowEmpty:options.includes('')});
    i = j + 1;
  }
  flush();
  return segments.length ? segments : [{type:'text', value:''}];
}
function ruleOptions(segment) {
  const choices = (segment.choices || []).map(value=>value.trim()).filter(Boolean);
  if (choices.length < (segment.allowEmpty ? 1 : 2)) throw new Error('一个选项段至少需要两个写法；允许为空时至少写一个');
  return [...choices, ...(segment.allowEmpty ? [''] : [])];
}
function serializeRuleSegments(segments) {
  const pattern = segments.map(segment => segment.type === 'text'
    ? escapeRuleText((segment.value || '').trim())
    : `(${ruleOptions(segment).map(escapeRuleText).join('/')})`).join('');
  if (!pattern) throw new Error('请至少填写一段实际内容');
  if ([...pattern].length > 80) throw new Error('一条规则最多80个字符');
  if (!expandRuleSegments(segments).length) throw new Error('规则不能只包含空项');
  return pattern;
}
function expandRuleSegments(segments, limit=256) {
  let variants = [''];
  for (const segment of segments) {
    if (segment.type === 'text') {
      const value = (segment.value || '').trim();
      variants = variants.map(prefix=>prefix + value);
      continue;
    }
    const options = ruleOptions(segment);
    if (variants.length * options.length > limit) throw new Error(`组合过多，单条规则最多${limit}种`);
    variants = variants.flatMap(prefix=>options.map(option=>prefix + option));
  }
  return [...new Set(variants.filter(Boolean))];
}
function ruleExpansionCount(pattern) {
  try { return expandRuleSegments(parseRulePattern(pattern)).length; } catch { return 1; }
}
function ruleVariants(pattern) {
  try { return expandRuleSegments(parseRulePattern(pattern)); } catch { return [pattern]; }
}
function createRuleSegment(type) {
  return type === 'choice'
    ? {type:'choice', choices:['',''], allowEmpty:false}
    : {type:'text', value:''};
}
function focusRuleSegment(index, type) {
  requestAnimationFrame(() => {
    const selector = type === 'choice'
      ? `[data-rule-choice="${index}"][data-choice-index="0"]`
      : `[data-rule-text="${index}"]`;
    $('moderation-rule-builder').querySelector(selector)?.focus();
  });
}
function insertRuleSegment(index, type) {
  const boundedIndex = Math.max(0, Math.min(index, ruleSegments.length));
  ruleSegments.splice(boundedIndex, 0, createRuleSegment(type));
  renderRuleBuilder();
  focusRuleSegment(boundedIndex, type);
}
function moveRuleSegment(from, to) {
  if (from < 0 || from >= ruleSegments.length || to < 0 || to >= ruleSegments.length || from === to) return;
  const [segment] = ruleSegments.splice(from, 1);
  ruleSegments.splice(to, 0, segment);
  renderRuleBuilder();
}
function renderRuleInsertSlot(index) {
  const label = index === 0 ? '在最前添加' : index === ruleSegments.length ? '在末尾添加' : '在此添加';
  return `<div class="rule-insert-slot" data-insert-index="${index}"><button type="button" class="insert-toggle" data-toggle-insert aria-expanded="false">＋ ${label}</button><div class="rule-insert-options" role="group" aria-label="选择要插入的段落" hidden><button type="button" data-insert-type="text" data-insert-index="${index}">固定文本</button><button type="button" data-insert-type="choice" data-insert-index="${index}">选项段</button></div></div>`;
}
function renderRuleSegment(segment, index) {
  const kind = segment.type === 'text' ? '固定文本' : '选项段';
  const toolbar = `<div class="segment-heading"><div class="segment-identity"><button type="button" class="drag-handle" draggable="true" data-drag-handle="${index}" aria-label="拖动第 ${index + 1} 段" title="按住拖动排序">⠿</button><strong>${kind} ${index + 1}</strong></div><div class="segment-controls"><button type="button" data-move-segment="-1" data-segment-index="${index}" aria-label="上移第 ${index + 1} 段" title="上移" ${index === 0 ? 'disabled' : ''}>↑</button><button type="button" data-move-segment="1" data-segment-index="${index}" aria-label="下移第 ${index + 1} 段" title="下移" ${index === ruleSegments.length - 1 ? 'disabled' : ''}>↓</button><button type="button" class="danger" data-remove-segment="${index}">移除</button></div></div>`;
  if (segment.type === 'text') {
    return `<div class="rule-segment fixed-segment" data-segment-index="${index}">${toolbar}<label>要匹配的固定文本<input data-rule-text="${index}" maxlength="80" value="${esc(segment.value)}" placeholder="例如：射"></label></div>`;
  }
  return `<div class="rule-segment choice-segment" data-segment-index="${index}">${toolbar}<div class="choice-inputs">${segment.choices.map((value,choiceIndex)=>`<label>写法 ${choiceIndex + 1}<input data-rule-choice="${index}" data-choice-index="${choiceIndex}" maxlength="80" value="${esc(value)}" placeholder="输入一种写法"></label>`).join('')}</div><div class="choice-footer"><button type="button" data-add-option="${index}" ${segment.choices.length>=16?'disabled':''}>＋ 添加写法</button><label class="checkbox"><input type="checkbox" data-rule-empty="${index}" ${segment.allowEmpty?'checked':''}>允许这一段为空</label></div></div>`;
}
function renderRuleBuilder() {
  $('moderation-rule-builder').innerHTML = ruleSegments.map((segment,index) =>
    `${renderRuleInsertSlot(index)}${renderRuleSegment(segment,index)}`).join('') + renderRuleInsertSlot(ruleSegments.length);
  updateRulePreview();
}
function updateRulePreview() {
  const preview = $('moderation-rule-preview');
  try {
    const variants = expandRuleSegments(ruleSegments);
    if (!variants.length) { preview.textContent = '填写内容后，这里会显示匹配组合。'; return; }
    const visible = variants.slice(0, 16).map(value=>`<span class="rule-chip">${esc(value)}</span>`).join('');
    preview.innerHTML = `<strong>${variants.length} 种匹配组合</strong><div class="rule-chip-list">${visible}${variants.length>16?`<span class="hint">另有 ${variants.length-16} 种</span>`:''}</div>`;
  } catch (error) { preview.textContent = error.message; }
}
function resetRuleBuilder() {
  ruleSegments = [{type:'text', value:''}]; editingRule = -1;
  $('moderation-builder-title').textContent = '添加规则';
  $('moderation-rule-submit').textContent = '加入列表';
  renderRuleBuilder();
}
function renderModerationRules() {
  $('moderation-rule-count').textContent = `${moderationRules.length} / 100`;
  const expansionCount = moderationRules.reduce((sum,pattern)=>sum + ruleExpansionCount(pattern),0);
  $('moderation-expansion-count').textContent = `${expansionCount.toLocaleString()} / 2000 组合`;
  $('moderation-rule-list').innerHTML = moderationRules.length ? moderationRules.map((pattern,index)=>{
    let summary;
    try { summary = parseRulePattern(pattern).map(segment=>segment.type==='text'
      ? (segment.value ? `<span class="rule-literal">${esc(segment.value)}</span>` : '')
      : `<span class="rule-choice">${segment.choices.map(choice=>`<i>${esc(choice)}</i>`).join('<b>或</b>')}${segment.allowEmpty?'<em>可为空</em>':''}</span>`).join(''); }
    catch { summary = `<span class="rule-literal">${esc(pattern)}</span>`; }
    return `<article class="moderation-rule"><div class="moderation-rule-summary">${summary}</div><div class="actions"><button type="button" data-edit-rule="${index}">编辑</button><button type="button" class="danger" data-delete-rule="${index}">删除</button></div></article>`;
  }).join('') : '<div class="empty"><h3>还没有敏感词规则</h3><p>从左侧添加一个普通词，或组合多个选项。</p></div>';
}
async function loadModerationSettings() {
  const cfg = await api('moderation-settings');
  moderationRules = Array.isArray(cfg.sensitive_words) ? cfg.sensitive_words : [];
  $('harassment-warning-enabled').checked = cfg.harassment_warning_enabled !== false;
  $('image-moderation-enabled').checked = cfg.image_moderation_enabled !== false;
  $('image-forward-enabled').checked = cfg.image_forward_enabled === true;
  $('impression-harassment-review-enabled').checked = cfg.impression_harassment_review_enabled !== false;
  $('impression-maintenance-enabled').checked = cfg.impression_maintenance_enabled !== false;
  $('impression-harassment-recall-enabled').checked = cfg.impression_harassment_recall_enabled === true;
  $('sensitive-split-seconds').value = cfg.sensitive_split_seconds ?? 120;
  $('harassment-mute-enabled').checked = cfg.harassment_mute_enabled === true;
  $('harassment-mute-threshold').value = cfg.harassment_mute_threshold ?? 3;
  $('harassment-mute-duration').value = cfg.harassment_mute_duration_minutes ?? 10;
  resetRuleBuilder(); renderModerationRules();
  await loadModerationStats();
}
function imageDelivery(value) {
  if (!value) return '—';
  const status = {sent:'已发送', failed:'失败', unknown:'结果未知', disabled:'转发关闭', no_admin:'未配置管理员', unavailable:'转发异常'};
  if (['disabled','no_admin','unavailable'].includes(value)) return status[value];
  return value.split(',').map((key,i) => `${i+1} · ${status[key] || '结果未知'}`).join(' / ');
}
function reviewPagination(id, total, page, load) {
  const el = $(id), pages = Math.max(1, Math.ceil(total / 50));
  el.hidden = pages === 1 && page === 1;
  el.innerHTML = `<button type="button" ${page===1?'disabled':''}>上一页</button><span>第 ${page} / ${pages} 页</span><button type="button" ${page>=pages?'disabled':''}>下一页</button>`;
  el.firstElementChild.onclick = () => load(page-1);
  el.lastElementChild.onclick = () => load(page+1);
}
let imageReviewRequest = 0, wordHistoryRequest = 0;
async function loadImageObservations(page, request) {
  const data = await api('image-review-events?page=' + page);
  if (request !== imageReviewRequest) return;
  const t = data.totals;
  $('image-review-totals').textContent = `近 30 天共 ${t.total} 张 · 命中 ${t.flagged}（色情 ${t.explicit}、软色情 ${t.soft_porn}、性暗示 ${t.sexual_hint}） · 正常 ${t.total-t.flagged-t.uncertain-t.errors} · 不确定 ${t.uncertain} · 失败 ${t.errors}`;
  $('image-review-sources').textContent = `模型返回 ${t.model} · 原图复用 ${t.exact} · 相似图复用 ${t.similar} · 并发合并 ${t.pending} · 表情和小图不计入`;
  const labels = {EXPLICIT:'色情', SOFT_PORN:'软色情', SEXUAL_HINT:'性暗示', SAFE:'正常', UNKNOWN:'不确定', ERROR:'失败'};
  const sources = {model:'模型', exact:'原图缓存', similar:'相似图缓存', pending:'并发合并', download_error:'下载失败', review_error:'审核失败'};
  const filter = $('image-review-flagged');
  function render() {
    const items = filter.checked ? data.flagged : data.recent;
    $('image-review-rows').innerHTML = items.map(row => `<tr>
      <td>${esc(traceTime(row.observed))}</td><td>${esc(row.group_key)}</td><td>${esc(row.slot + 1)}</td>
      <td><span class="badge${row.verdict === 'SAFE' ? '' : ' pending'}">${esc(labels[row.verdict])}</span></td>
      <td>${esc(sources[row.source])}</td><td>${row.score == null ? '—' : Number(row.score).toFixed(2)+'%'}</td>
      <td>${esc(imageDelivery(row.delivery))}</td>
    </tr>`).join('') || '<tr><td colspan="7">暂无符合条件的观察记录。机器人约每 30 秒同步一次新数据。</td></tr>';
    reviewPagination('image-review-pages', filter.checked ? t.flagged : t.total, page, refreshImageObservations);
  }
  filter.onchange = () => refreshImageObservations();
  render();
}
function refreshImageObservations(page = 1) {
  const request = ++imageReviewRequest;
  loadImageObservations(page, request).catch(() => {
    if (request !== imageReviewRequest) return;
    $('image-review-pages').hidden = true;
    $('image-review-totals').textContent = '读取图片审核数据失败，请稍后刷新。';
    $('image-review-sources').textContent = '';
    $('image-review-rows').replaceChildren();
    $('image-review-flagged').onchange = null;
  });
}
$('image-review-refresh').onclick = () => refreshImageObservations();

async function loadWordHistory(page = 1) {
  const request = ++wordHistoryRequest;
  const stats = await api('moderation-recalls?page=' + page);
  if (request !== wordHistoryRequest) return;
  $('word-history-count').textContent = stats.total + ' 次';
  $('word-history-rows').innerHTML = stats.history.map(item => `<tr>
    <td>${esc(new Date(item.at).toLocaleString('zh-CN'))}</td>
    <td>${esc(item.terms.join('、'))}</td>
    <td>${item.trace_id ? `<button type="button" data-trace="${esc(item.trace_id)}">查看详情</button>` : '无可用 Trace'}</td>
  </tr>`).join('') || '<tr><td colspan="3">暂时没有命中记录</td></tr>';
  reviewPagination('word-history-pages', stats.total, page, next => loadWordHistory(next).catch(error=>toast(error.message)));
  $('moderation-stats').textContent = `累计命中 ${Number(stats.total || 0).toLocaleString()} 次（按触发计，不受撤回结果影响） · 当前 ${moderationRules.length} 条规则`;
}
async function loadModerationStats() {
  refreshImageObservations();
  const [pending] = await Promise.all([api('moderation-candidates'), loadWordHistory()]);
  const items = pending.items || [];
  $('moderation-candidates').innerHTML = `<div class="candidate-heading"><strong>待审核词条</strong><span class="badge">${items.length}</span></div>${items.length ? items.map((item,index)=>`<div class="moderation-candidate"><span><b>${esc(item.term)}</b><small>命中 ${Number(item.hit_count).toLocaleString()} 次 · 最近 ${esc(new Date(item.last_seen).toLocaleString())}</small></span><div class="actions"><button type="button" data-moderation-review="approve" data-index="${index}">加入规则</button><button type="button" data-moderation-review="reject" data-index="${index}">忽略</button></div></div>`).join('') : '<p class="hint">当前没有待审核词条。</p>'}`;
  $('moderation-candidates').onclick = event => {
    const button = event.target.closest('[data-moderation-review]');
    if (!button) return;
    const item = items[Number(button.dataset.index)];
    if (!item) return;
    busy(button, async () => {
      const decision = button.dataset.moderationReview;
      const alreadyIncluded = moderationRules.some(rule=>ruleVariants(rule).some(value=>value.toLocaleLowerCase()===item.term.toLocaleLowerCase()));
      if (decision === 'approve' && !alreadyIncluded && moderationRules.length >= 100) throw new Error('规则已满，请先删除一条或保存已有改动');
      if (decision === 'approve' && !alreadyIncluded && moderationRules.reduce((sum,rule)=>sum + ruleExpansionCount(rule),0) >= 2000) throw new Error('组合数已满，请先整理规则');
      await api('moderation-candidates', 'POST', {term:item.term, decision});
      if (decision === 'approve' && !alreadyIncluded) {
        moderationRules.push(item.term); renderModerationRules();
      }
      await loadModerationStats();
      toast(decision === 'approve' ? `已加入规则：${item.term}` : `已忽略：${item.term}`);
    });
  };
}
$('moderation-rule-builder').addEventListener('input', event => {
  const textInput = event.target.closest('[data-rule-text]');
  const choiceInput = event.target.closest('[data-rule-choice]');
  if (textInput) ruleSegments[Number(textInput.dataset.ruleText)].value = textInput.value;
  if (choiceInput) ruleSegments[Number(choiceInput.dataset.ruleChoice)].choices[Number(choiceInput.dataset.choiceIndex)] = choiceInput.value;
  if (event.target.matches('[data-rule-empty]')) ruleSegments[Number(event.target.dataset.ruleEmpty)].allowEmpty = event.target.checked;
  updateRulePreview();
});
$('moderation-rule-builder').addEventListener('change', event => {
  if (event.target.matches('[data-rule-empty]')) {
    ruleSegments[Number(event.target.dataset.ruleEmpty)].allowEmpty = event.target.checked;
    updateRulePreview();
  }
});
$('moderation-rule-builder').addEventListener('click', event => {
  const toggle = event.target.closest('[data-toggle-insert]');
  const insert = event.target.closest('[data-insert-type]');
  const move = event.target.closest('[data-move-segment]');
  const remove = event.target.closest('[data-remove-segment]');
  const addOption = event.target.closest('[data-add-option]');
  if (toggle) {
    const options = toggle.parentElement.querySelector('.rule-insert-options');
    options.hidden = !options.hidden;
    toggle.setAttribute('aria-expanded', String(!options.hidden));
    return;
  }
  if (insert) {
    insertRuleSegment(Number(insert.dataset.insertIndex), insert.dataset.insertType);
    return;
  }
  if (move) {
    moveRuleSegment(Number(move.dataset.segmentIndex), Number(move.dataset.moveSegment) + Number(move.dataset.segmentIndex));
    return;
  }
  if (remove) ruleSegments.splice(Number(remove.dataset.removeSegment), 1);
  else if (addOption) ruleSegments[Number(addOption.dataset.addOption)].choices.push('');
  else return;
  if (!ruleSegments.length) ruleSegments = [{type:'text', value:''}];
  renderRuleBuilder();
});
let draggedSegmentIndex = null;
const ruleBuilder = $('moderation-rule-builder');
ruleBuilder.addEventListener('dragstart', event => {
  const handle = event.target.closest('[data-drag-handle]');
  if (!handle || !event.dataTransfer) return;
  draggedSegmentIndex = Number(handle.dataset.dragHandle);
  event.dataTransfer.effectAllowed = 'move';
  event.dataTransfer.setData('text/plain', String(draggedSegmentIndex));
  handle.closest('.rule-segment').classList.add('dragging');
});
ruleBuilder.addEventListener('dragover', event => {
  const slot = event.target.closest('.rule-insert-slot');
  if (!slot || draggedSegmentIndex === null) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = 'move';
  ruleBuilder.querySelectorAll('.rule-insert-slot.drag-over').forEach(item=>item.classList.remove('drag-over'));
  slot.classList.add('drag-over');
});
ruleBuilder.addEventListener('dragleave', event => {
  const slot = event.target.closest('.rule-insert-slot');
  if (slot && !slot.contains(event.relatedTarget)) slot.classList.remove('drag-over');
});
ruleBuilder.addEventListener('drop', event => {
  const slot = event.target.closest('.rule-insert-slot');
  if (!slot || !event.dataTransfer) return;
  event.preventDefault();
  const from = draggedSegmentIndex ?? Number(event.dataTransfer.getData('text/plain'));
  let to = Number(slot.dataset.insertIndex);
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || from >= ruleSegments.length) return;
  if (from < to) to--;
  moveRuleSegment(from, to);
  draggedSegmentIndex = null;
});
ruleBuilder.addEventListener('dragend', () => {
  draggedSegmentIndex = null;
  ruleBuilder.querySelectorAll('.dragging,.drag-over').forEach(item=>item.classList.remove('dragging','drag-over'));
});
$('add-rule-text').onclick = () => insertRuleSegment(ruleSegments.length, 'text');
$('add-rule-choice').onclick = () => insertRuleSegment(ruleSegments.length, 'choice');
$('reset-rule-builder').onclick = resetRuleBuilder;
$('moderation-rule-list').onclick = event => {
  const edit = event.target.closest('[data-edit-rule]'), remove = event.target.closest('[data-delete-rule]');
  if (edit) {
    editingRule = Number(edit.dataset.editRule);
    try { ruleSegments = parseRulePattern(moderationRules[editingRule]); }
    catch { ruleSegments = [{type:'text', value:moderationRules[editingRule]}]; }
    $('moderation-builder-title').textContent = '编辑规则'; $('moderation-rule-submit').textContent = '保存修改';
    renderRuleBuilder(); $('moderation-rule-form').scrollIntoView({behavior:'smooth',block:'center'});
  } else if (remove) {
    const index = Number(remove.dataset.deleteRule);
    moderationRules.splice(index, 1);
    if (editingRule === index) resetRuleBuilder(); else if (editingRule > index) editingRule--;
    renderModerationRules();
  }
};
$('moderation-rule-form').onsubmit = event => { event.preventDefault(); busy(event.submitter, async () => {
  const pattern = serializeRuleSegments(ruleSegments);
  const index = moderationRules.findIndex((rule,i)=>rule.toLocaleLowerCase()===pattern.toLocaleLowerCase() && i!==editingRule);
  if (index >= 0) throw new Error('这条规则已经在列表中');
  if (editingRule < 0 && moderationRules.length >= 100) throw new Error('规则已达到100条上限');
  const previousRule = editingRule >= 0 ? moderationRules[editingRule] : null;
  if (editingRule < 0) moderationRules.push(pattern); else moderationRules[editingRule] = pattern;
  const total = moderationRules.reduce((sum,rule)=>sum + ruleExpansionCount(rule),0);
  if (total > 2000) { if (editingRule < 0) moderationRules.pop(); else moderationRules[editingRule] = previousRule; throw new Error('规则组合总数不能超过2000种'); }
  renderModerationRules(); resetRuleBuilder();
}); };
$('moderation-bulk-submit').onclick = () => busy($('moderation-bulk-submit'), async () => {
  const seenTerms = new Set(), terms = [];
  for (const value of $('moderation-bulk-words').value.split(/\r?\n/).map(word=>word.trim()).filter(Boolean)) {
    const key = value.toLocaleLowerCase(); if (!seenTerms.has(key)) { seenTerms.add(key); terms.push(value); }
  }
  if (!terms.length) throw new Error('请先填写要添加的词语');
  if (terms.some(term=>[...term].length>80)) throw new Error('每条普通词最多80个字符');
  const known = new Set(moderationRules.flatMap(rule=>ruleVariants(rule).map(term=>term.toLocaleLowerCase())));
  const additions = terms.filter(term=>!known.has(term.toLocaleLowerCase())).map(escapeRuleText);
  if (!additions.length) throw new Error('这些词语都已在规则中');
  if (moderationRules.length + additions.length > 100) throw new Error('规则总数不能超过100条');
  const total = moderationRules.reduce((sum,rule)=>sum + ruleExpansionCount(rule),0) + additions.length;
  if (total > 2000) throw new Error('规则组合总数不能超过2000种');
  moderationRules.push(...additions); $('moderation-bulk-words').value = '';
  renderModerationRules(); toast(`已加入 ${additions.length} 条普通词，请保存规则`);
});
$('moderation-settings-form').onsubmit = event => { event.preventDefault(); busy(event.submitter, async () => {
  if (moderationRules.reduce((sum,rule)=>sum + ruleExpansionCount(rule),0) > 2000) throw new Error('规则组合总数不能超过2000种');
  const splitSeconds = $('sensitive-split-seconds').valueAsNumber;
  if (!Number.isInteger(splitSeconds) || splitSeconds < 0 || splitSeconds > 120) throw new Error('拆分消息检测时间应为 0 至 120 秒的整数');
  const muteThreshold = Number($('harassment-mute-threshold').value);
  const muteDuration = Number($('harassment-mute-duration').value);
  if (!Number.isInteger(muteThreshold) || muteThreshold < 1 || muteThreshold > 20) throw new Error('触发次数需为1至20之间的整数');
  if (!Number.isInteger(muteDuration) || muteDuration < 1 || muteDuration > 1440) throw new Error('禁言时长需为1至1440分钟');
  const result = await api('moderation-settings', 'PUT', {
    sensitive_words:moderationRules,
    sensitive_split_seconds:splitSeconds,
    harassment_warning_enabled:$('harassment-warning-enabled').checked,
    image_moderation_enabled:$('image-moderation-enabled').checked,
    image_forward_enabled:$('image-forward-enabled').checked,
    impression_harassment_review_enabled:$('impression-harassment-review-enabled').checked,
    impression_maintenance_enabled:$('impression-maintenance-enabled').checked,
    impression_harassment_recall_enabled:$('impression-harassment-recall-enabled').checked,
    harassment_mute_enabled:$('harassment-mute-enabled').checked,
    harassment_mute_threshold:muteThreshold,
    harassment_mute_duration_minutes:muteDuration,
  });
  moderationRules = result.sensitive_words || moderationRules;
  renderModerationRules(); await loadModerationStats();
  $('moderation-save-status').textContent = '已保存，机器人约15秒内同步生效。';
  toast('敏感词规则已保存');
}); };
$('moderation-refresh').onclick = () => loadModerationSettings().catch(error=>toast(error.message));
$('restore-keyword-prompt').onclick = () => { $('keyword-prompt').value = keywordDefaults; toast('已恢复，保存后生效'); };
$('restore-prompt').onclick = () => { $('answer-prompt').value = answerDefaults; toast('已恢复初版提示词，保存后生效'); };
$('answer-settings-form').onsubmit = event => { event.preventDefault(); busy(event.submitter, async () => {
  const groups = Object.create(null);
  for (const line of $('handoff-groups').value.split('\n').filter(line => line.trim())) {
    const [group, ...ids] = line.trim().split(/\s+/);
    if (Object.hasOwn(groups, group)) throw new Error('同一个群请写在同一行');
    groups[group] = ids;
  }
  await api('answer-settings', 'PUT', { enabled: $('answer-enabled').checked, model: $('answer-model').value, api_key: $('answer-key').value, clear_key: $('answer-clear-key').checked, system_prompt: $('answer-prompt').value, keyword_prompt: $('keyword-prompt').value, group_welcome: $('group-welcome').value, admin_qq: $('admin-qq').value, admin_name: $('admin-name').value, handoff_groups: groups });
  await loadAnswerSettings(); $('answer-test-status').textContent = ''; toast('客服配置已保存，下次提问立即生效');
}); };
$('test-answer-model').onclick = () => busy($('test-answer-model'), async () => {
  try { const result = await api('answer-settings/test', 'POST', {}); $('answer-test-status').textContent = `连接成功 · ${result.model}`; }
  catch (error) { $('answer-test-status').textContent = error.message.replace(/invalid_key|insufficient_balance|access_denied|rate_limited|network_error|network_timeout|upstream_error|invalid_response|invalid_keywords/g, key => answerReasons[key]); }
  const cfg = await api('answer-settings');
  if (cfg.last_status) $('answer-status').textContent = answerReasons[cfg.last_status.reason] || cfg.last_status.reason;
});
const previewTurns = new Map();
function previewHistory(kb) {
  const recent = (previewTurns.get(kb) || []).filter(turn => turn.at > Date.now() - 1800000).slice(-20);
  let size = 0;
  const selected = [];
  for (const turn of recent.reverse()) {
    if (size + turn.query.length + turn.reply.length > 24000) break;
    size += turn.query.length + turn.reply.length; selected.unshift(turn);
  }
  previewTurns.set(kb, selected);
  return selected.flatMap(turn => [{role:'user',content:turn.query},{role:'assistant',content:turn.reply}]);
}
$('clear-preview-history').onclick = () => { previewTurns.delete($('answer-base').value); $('answer-preview').textContent = '已清空当前知识库的预览对话。'; };
$('answer-preview-form').onsubmit = event => { event.preventDefault(); busy(event.submitter, async () => {
  $('answer-preview').textContent = '正在检索并生成回复…';
  try {
    const kb = $('answer-base').value, query = $('answer-query').value;
    const result = await api('answer', 'POST', {kb_id: kb, query, origin: 'preview', history: previewHistory(kb), previous_sticker_sent:!!previewTurns.get(kb)?.at(-1)?.sticker});
    if(result.mode!=='quota') previewTurns.set(kb, [...(previewTurns.get(kb) || []), {query, reply: result.answer+(result.sticker?'['+result.sticker.name+']':''), sticker:!!result.sticker, at: Date.now()}].slice(-20));
    $('answer-preview').textContent = (answerReasons[result.reason] || result.mode) + (result.trace_id ? '\nTrace ID：' + result.trace_id : '') + '\n携带历史：' + result.history_turns + ' 轮' + (result.alias_context ? '\n' + result.alias_context : '') + '\n检索词：' + (result.search_terms || []).map(group => Array.isArray(group) ? '[' + group.join(' + ') + ']' : group).join(' / ') + '\n\n' + result.answer + (result.handoff ? '\n\n实际群聊会按该群的人工联系人配置尝试艾特；这里仅预览文本。' : '');
    if(result.sticker){const img=document.createElement('img');img.src=result.sticker.url;img.alt=result.sticker.name;img.className='sticker-preview';img.referrerPolicy='no-referrer';$('answer-preview').append(img);}
  } catch (error) { $('answer-preview').textContent = error.message; throw error; }
}); };

let aliasesRequest = 0, aliasSequence = 0, aliasSaving = false, aliasRows = [], aliasesKb = '';
const aliasValue = row => ({name: row.name.trim(), aliases: row.aliases.split(/[,，;；|\n]+/).map(value => value.trim()).filter(Boolean)});
const aliasDirty = row => !row.original || JSON.stringify(aliasValue(row)) !== JSON.stringify(row.original);
function renderAliases() {
  $('alias-rows').innerHTML = aliasRows.map(row => `<tr data-alias-row="${row.id}"><td><input data-field="name" aria-label="实体标准名 ${row.id}" maxlength="80" placeholder="例如：凯伊" value="${esc(row.name)}"></td><td><textarea data-field="aliases" aria-label="别名 ${row.id}" rows="2" maxlength="2000" placeholder="例如：kei，小凯">${esc(row.aliases)}</textarea></td><td><span class="badge" data-row-status></span></td><td><div class="alias-row-actions"><button data-alias-action="save" class="row-button">保存</button><button data-alias-action="reset" class="row-button">撤销</button><button data-alias-action="delete" class="row-button delete">删除</button></div></td></tr>`).join('');
  updateAliasRows();
}
function updateAliasRows() {
  const filter = $('alias-search').value.trim().toLocaleLowerCase();
  for (const tr of $('alias-rows').children) {
    const row = aliasRows.find(item => item.id === tr.dataset.aliasRow), dirty = aliasDirty(row);
    tr.hidden = !!filter && ![row.name, row.aliases].join(' ').toLocaleLowerCase().includes(filter);
    tr.classList.toggle('alias-dirty', dirty);
    const status = tr.querySelector('[data-row-status]');
    status.textContent = !row.original ? '新增' : dirty ? '未保存' : '已保存';
    status.classList.toggle('pending', dirty);
    tr.querySelector('[data-alias-action="save"]').disabled = aliasSaving || !dirty;
    tr.querySelector('[data-alias-action="reset"]').disabled = aliasSaving || !dirty;
    tr.querySelector('[data-alias-action="delete"]').disabled = aliasSaving;
    tr.querySelectorAll('input,textarea').forEach(input => { input.disabled = aliasSaving; });
  }
  $('aliases-base').disabled = aliasSaving;
  $('add-alias').disabled = aliasSaving || !aliasesKb || aliasRows.length >= 200;
  $('aliases-empty').hidden = aliasRows.length > 0;
  const changed = aliasRows.filter(aliasDirty).length;
  $('aliases-status').textContent = `共 ${aliasRows.length} 个实体${changed ? ` · ${changed} 行未保存` : ' · 修改后逐行保存'}`;
}
async function loadAliases() {
  const kb = $('aliases-base').value, request = ++aliasesRequest;
  aliasesKb = ''; aliasRows = []; $('alias-search').value = ''; renderAliases();
  $('aliases-status').textContent = kb ? '正在读取…' : '请先创建知识库';
  if (!kb) return;
  try {
    const result = await api(`bases/${kb}/entities`);
    if (request !== aliasesRequest) return;
    aliasesKb = kb;
    aliasRows = result.items.map(item => ({id: String(++aliasSequence), original: item, name: item.name, aliases: item.aliases.join('，')}));
    renderAliases();
  } catch (error) { if (request === aliasesRequest) $('aliases-status').textContent = error.message; throw error; }
}
$('aliases-base').onchange = () => loadAliases().catch(error => toast(error.message));
$('alias-search').oninput = updateAliasRows;
$('add-alias').onclick = () => {
  $('alias-search').value = '';
  aliasRows.push({id: String(++aliasSequence), original: null, name: '', aliases: ''});
  renderAliases(); $('alias-rows').lastElementChild.querySelector('input').focus();
};
$('alias-rows').oninput = event => {
  const field = event.target.dataset.field, tr = event.target.closest('[data-alias-row]');
  if (!field || !tr) return;
  aliasRows.find(row => row.id === tr.dataset.aliasRow)[field] = event.target.value;
  updateAliasRows();
};
$('alias-rows').onclick = async event => {
  const button = event.target.closest('[data-alias-action]');
  if (!button || button.disabled || aliasSaving) return;
  const action = button.dataset.aliasAction, row = aliasRows.find(item => item.id === button.closest('tr').dataset.aliasRow);
  if (action === 'reset') {
    if (row.original) { row.name = row.original.name; row.aliases = row.original.aliases.join('，'); }
    else aliasRows = aliasRows.filter(item => item !== row);
    renderAliases(); return;
  }
  const kb = aliasesKb;
  if (action === 'delete' && row.original && !await confirmDelete(`删除实体「${row.original.name}」及其全部别名？`)) return;
  if (kb !== aliasesKb || !aliasRows.includes(row)) return;
  if (action === 'delete' && !row.original) { aliasRows = aliasRows.filter(item => item !== row); renderAliases(); return; }
  const value = aliasValue(row);
  if (action === 'save' && !value.name) { toast('请填写实体标准名'); return; }
  aliasSaving = true; updateAliasRows(); button.textContent = '处理中…';
  try {
    // Merge only this row with the latest catalog; other unsaved rows stay in the editor.
    const latest = await api(`bases/${kb}/entities`), items = [...latest.items];
    const index = row.original ? items.findIndex(item => item.name === row.original.name) : -1;
    if (row.original && (index < 0 || JSON.stringify(items[index]) !== JSON.stringify(row.original))) throw new Error('此实体已在其他页面修改，请重新选择知识库后再编辑');
    if (action === 'delete') items.splice(index, 1);
    else if (index >= 0) items[index] = value;
    else items.push(value);
    const result = await api(`bases/${kb}/entities`, 'PUT', {items, expected_items: latest.items});
    if (action === 'delete') aliasRows = aliasRows.filter(item => item !== row);
    else {
      row.original = result.items.find(item => item.name === value.name);
      row.name = row.original.name; row.aliases = row.original.aliases.join('，');
    }
    toast(action === 'delete' ? '实体已删除' : `「${value.name}」已保存，下次提问生效`);
  } catch (error) { toast(error.message); }
  finally { aliasSaving = false; renderAliases(); }
};

let traceOffset = 0, traceTotal = 0, traceRequest = 0;
const traceModes = {summary:'群聊总结',impressions:'维护群友印象',harassment_review:'性骚扰判断',busy:'模型繁忙',unavailable:'模型未启用',maintenance:'私聊维护',moderation:'敏感词触发撤回',quota:'今日额度用完',model:'模型回答',document:'原文回退',handoff:'转人工',error:'异常',running:'处理中 / 未完成'};
const traceOrigins = {qq_group:'QQ 群聊',qq_private:'QQ 私聊',preview:'后台预览',api:'API'};
const traceDelivery = {pending:'未收到发送回执',delivered:'已发送',failed:'发送失败',not_applicable:'无需发送 QQ'};
const traceTime = value => new Date(value * 1000).toLocaleString('zh-CN');
async function loadTraces(reset = false) {
  if (reset) traceOffset = 0;
  const request = ++traceRequest, params = new URLSearchParams({offset:String(traceOffset)});
  for (const [field,id] of Object.entries({kb_id:'trace-base',q:'trace-query',origin:'trace-origin',mode:'trace-mode',user_id:'trace-user',group_id:'trace-group'})) if ($(id).value.trim()) params.set(field,$(id).value.trim());
  if ($('trace-harassment-only').checked) params.set('harassment','1');
  for (const field of ['start','end']) if ($('trace-'+field).value) params.set(field,String(new Date($('trace-'+field).value).getTime()/1000));
  if (params.has('start') && params.has('end') && +params.get('start') > +params.get('end')) throw new Error('开始时间不能晚于结束时间');
  $('trace-count').textContent = '正在查询…'; $('trace-prev').disabled = $('trace-next').disabled = true;
  try {
    const data = await api('traces?' + params);
    if (request !== traceRequest) return;
    traceTotal = data.total;
    $('trace-list').innerHTML = data.items.length ? data.items.map(row => `<tr><td>${esc(traceTime(row.created))}<small>${esc(traceOrigins[row.origin] || row.origin)} · ${esc(row.kb_name)}</small></td><td>${esc(row.question.slice(0,100))}${row.question.length>100?'…':''}${row.mentioned_names?.length||row.quoted_names?.length?`<small>对象：${esc([...(row.mentioned_names||[]).map(name=>'@'+name),...(row.quoted_names||[]).map(name=>'引用 '+name)].join('、'))}</small>`:''}<small class="trace-terms">${esc((row.search_terms||[]).map(group=>Array.isArray(group)?'['+group.join(' + ')+']':group).join(' / '))} · ${row.retrieval_count} 次检索</small><small>${esc(row.user_id || '—')}</small></td><td>${esc(row.answer.slice(0,140) || (row.sticker_name?'仅表情包 · '+row.sticker_name:'尚无回复'))}${row.answer.length>140?'…':''}</td><td><span class="badge ${row.mode==='model'?'':'pending'}">${esc(traceModes[row.mode] || row.mode)}</span><small>${row.elapsed_ms} ms · ${esc(traceDelivery[row.delivery] || row.delivery)}</small></td><td><button class="row-button" data-trace="${row.id}">查看详情</button></td></tr>`).join('') : '<tr><td colspan="5" class="empty">没有符合条件的记录。新对话将自动记录，超过7天的记录会清理。</td></tr>';
    $('trace-count').textContent = `共 ${data.total} 条 · 第 ${Math.floor(data.offset/30)+1} 页 · 保留7天`;
    $('trace-prev').disabled = !traceOffset; $('trace-next').disabled = traceOffset + 30 >= traceTotal;
  } catch (error) { if (request === traceRequest) $('trace-count').textContent = error.message; throw error; }
}
$('trace-filter').onsubmit = event => { event.preventDefault(); busy(event.submitter, () => loadTraces(true)); };
$('trace-prev').onclick = () => { traceOffset = Math.max(0,traceOffset-30); loadTraces().catch(error=>toast(error.message)); };
$('trace-next').onclick = () => { traceOffset += 30; loadTraces().catch(error=>toast(error.message)); };
$('close-trace').onclick = () => $('trace-dialog').close();
const traceText = value => `<div class="trace-text">${esc(value || '无')}</div>`;
function renderTraceConversationContext(context, memory) {
  if (!context) {
    if (!memory || (!memory.mentioned_member_count && !memory.quoted_member_count)) return '';
    const legacy = `这是旧版 Trace：只记录到被艾特 ${memory.mentioned_member_count || 0} 人（其中 ${memory.mentioned_impression_count || 0} 份印象已注入）、引用 ${memory.quoted_member_count || 0} 人（其中 ${memory.quoted_impression_count || 0} 份印象已注入），当时未保存对象昵称和原问题文本。`;
    return `<h3>对象与印象注入</h3>${traceText(legacy)}`;
  }
  const lines = [];
  if (context.message_text) lines.push(`模型问题文本：${context.message_text}`);
  if (context.speaker) {
    const speaker = context.speaker;
    lines.push(`当前发言者：${speaker.name || '未识别'}；群友印象${speaker.impression_injected ? '已注入' : '未注入'}：${speaker.impression || '无'}`);
    if (speaker.current_member_text) lines.push(`用于更新当前发言者印象的原文：${speaker.current_member_text}`);
  }
  for (const member of context.mentioned_members || []) {
    lines.push(`被艾特对象：@${member.name || '未识别'}；印象${member.impression_injected ? '已注入' : '未注入'}：${member.impression || '无'}`);
  }
  for (const member of context.quoted_members || []) {
    lines.push(`引用对象：${member.name || '未识别'}；印象${member.impression_injected ? '已注入' : '未注入'}：${member.impression || '无'}`);
    if (member.reference) lines.push(`引用原文（${member.name || '引用对象'}）：${member.reference}`);
  }
  if (context.reply_reference && !context.quoted_members?.length) lines.push(`引用原文：${context.reply_reference}`);
  if (!context.memory_enabled) lines.push('记忆功能已关闭，本轮没有注入印象。');
  return `<h3>问题对象与印象注入</h3>${traceText(lines.join('\n'))}`;
}
function traceCacheUsage(call) {
  const u = call.usage || {}, input = u.input_tokens ?? u.prompt_tokens;
  const hit = u.input_token_details?.cache_read ?? u.prompt_cache_hit_tokens ?? u.prompt_tokens_details?.cached_tokens;
  if (!Number.isInteger(input) || !Number.isInteger(hit) || input < 0 || hit < 0 || hit > input) return null;
  return {input, hit, miss: input-hit};
}
function renderTraceCacheSummary(calls) {
  const measured = calls.map(traceCacheUsage).filter(Boolean);
  if (!measured.length) return '';
  const total = measured.reduce((a,b)=>({input:a.input+b.input,hit:a.hit+b.hit,miss:a.miss+b.miss}),{input:0,hit:0,miss:0});
  const ratio = total.input ? (100*total.hit/total.input).toFixed(1)+'%' : '—';
  return `<p class="info-box">KV 缓存命中率 ${ratio} · 命中 ${total.hit} / 输入 ${total.input} tokens · 未命中 ${total.miss} tokens${measured.length<calls.length?' · '+(calls.length-measured.length)+' 次调用缺少缓存统计':''}</p>`;
}
function renderTraceModelCall(call, index) {
  const label = {group_summary:'生成群聊总结',group_impressions:'维护群友印象',group_harassment_review:'判断性骚扰',keywords_retry:'空召回重试',keywords:'生成检索词',agent:'Agent 调用',agent_final:'工具关闭后的最终回答'}[call.stage] || '生成回答';
  const status = {ok:'成功',timeout:'超时',error:'失败',running:'处理中'}[call.status] || '';
  const usage = call.usage || {}, input = usage.input_tokens ?? usage.prompt_tokens;
  const output = usage.output_tokens ?? usage.completion_tokens;
  const cache = traceCacheUsage(call);
  const recordedContent = call.messages || Object.hasOwn(call, 'output');
  return `<details><summary>第 ${index+1} 次 · ${esc(label)} · ${call.elapsed_ms ?? '—'} ms${status?' · '+status:''}${call.error?' · '+esc(call.error):''}</summary>
    <p class="hint">输入 ${input ?? '—'} tokens · 输出 ${output ?? '—'} tokens · 缓存命中 ${cache?.hit ?? '—'} · 未命中 ${cache?.miss ?? '—'}${cache?.input?' · 命中率 '+(100*cache.hit/cache.input).toFixed(1)+'%':''}${call.tool_calls!=null?' · 请求工具 '+call.tool_calls+' 次':''}</p>
    ${call.timeout_seconds!=null?`<p class="hint">本次调用时间上限：${call.timeout_seconds} 秒</p>`:''}
    ${recordedContent?`<h4>实际输入消息</h4>${(call.messages||[]).map(message=>`<h5>${esc(message.role)}</h5>${traceText(message.content)}`).join('')}<h4>模型输出</h4>${traceText(typeof call.output==='object'?JSON.stringify(call.output,null,2):call.output)}`:'<p class="hint">此次仅记录调用统计，不保存模型推理、图片及完整工具结果。</p>'}
    ${call.truncated?'<p class="hint">输出已截断</p>':''}</details>`;
}
function traceReason(row, details) {
  const summaryReasons = {summary_generated:'总结生成成功',model_disabled:'总结模型尚未启用或配置',model_busy:'总结模型当前繁忙',network_timeout:'总结模型请求超时',network_error:'总结模型网络异常',invalid_key:'总结模型 API Key 无效',insufficient_balance:'总结模型余额不足',access_denied:'总结模型无访问权限',rate_limited:'总结模型请求被限流',upstream_error:'总结模型服务异常',invalid_response:'总结模型响应异常',output_truncated:'总结模型输出被截断',invalid_summary:'总结内容格式无效',empty_summary:'总结内容为空',internal_error:'总结服务内部异常'};
  const impressionReasons = {impressions_updated:'印象更新完成',impressions_disabled:'每100条的印象维护已关闭，跳过写入',memory_disabled:'群聊记忆已关闭，跳过本批',no_safe_messages:'没有未标记的发言，跳过印象更新',invalid_impressions:'印象输出格式无效',network_timeout:'印象模型请求超时',network_error:'印象模型网络异常',output_truncated:'印象模型输出被截断',model_disabled:'印象模型未启用或配置',model_busy:'印象模型当前繁忙',internal_error:'印象服务内部异常'};
  const harassmentReasons = {harassment_reviewed:'性骚扰判断完成',review_disabled:'性骚扰判断已关闭',no_recent_messages:'最近10分钟内没有待审核发言',invalid_harassment_review:'性骚扰判断输出格式无效',network_timeout:'判断模型请求超时',network_error:'判断模型网络异常',output_truncated:'判断模型输出被截断',model_disabled:'判断模型未启用或配置',model_busy:'判断模型当前繁忙',internal_error:'判断服务内部异常'};
  return (details.harassment_review ? harassmentReasons[row.reason] : details.impressions ? impressionReasons[row.reason] : details.summary ? summaryReasons[row.reason] : answerReasons[row.reason]) || row.reason || '未完成';
}
function renderTraceSummary(summary) {
  if (!summary) return '';
  return `<h3>总结范围</h3><p class="hint">${summary.transcript_chars} 字符${summary.member_count!=null?' · '+summary.member_count+' 名发言成员':''} · 模型等待上限 ${summary.model_timeout_seconds} 秒</p>`;
}
function renderTraceImpressions(impressions) {
  if (!impressions) return '';
  const legacyModeration = impressions.harassment_scan_window_seconds === undefined ? '' : `<p class="hint">旧版合并任务：审核本批最近 ${impressions.harassment_scan_window_seconds / 60} 分钟内 ${impressions.harassment_scan_count || 0} 条 · 命中 ${impressions.harassment_flagged || 0} 条${impressions.harassment_indices?.length ? '（消息序号：'+impressions.harassment_indices.join('、')+'）' : ''} · ${impressions.harassment_recall_enabled ? '撤回开关已开启' : '撤回开关关闭'}</p>`;
  const legacyRecall = Array.isArray(impressions.harassment_recall_results) ? `<ul>${impressions.harassment_recall_results.map(item => `<li>消息 ${esc(item.index)} · ${{recalled:'已撤回',failed:'撤回失败',expired:'超出窗口，未尝试'}[item.status] || '未知状态'}${item.status === 'failed' ? ` · ${esc(item.error_type || '未知错误')}${item.error_code ? ' · 错误码 '+esc(item.error_code) : ''}` : ''}</li>`).join('')}</ul>` : '';
  return `<h3>群友印象维护任务</h3><p class="hint">每群 100 条有效发言触发 · 本批 ${impressions.transcript_chars} 字符 · ${impressions.member_count} 名成员 · ${impressions.task_enabled === false ? '任务开关已关闭，跳过模型与写入' : '任务开关已开启'}</p><p class="hint">已更新 ${impressions.updated} / ${impressions.update_limit} 人 · 每条最多 ${impressions.max_chars} 字 · 已忽略 ${impressions.ignored} 项 · 输出上限 ${impressions.max_completion_tokens || '—'} tokens</p>${legacyModeration}${legacyRecall}`;
}
function renderTraceHarassmentReview(review) {
  if (!review) return '';
  const recallResults = Array.isArray(review.recall_results) ? review.recall_results.map(item => {
    const status = {recalled:'已撤回',failed:'撤回失败',expired:'超出窗口，未尝试'}[item.status] || '未知状态';
    const error = item.status === 'failed' ? ` · ${esc(item.error_type || '未知错误')}${item.error_code ? ' · 错误码 '+esc(item.error_code) : ''}` : '';
    return `<li>消息 ${esc(item.index)} · ${status}${error}</li>`;
  }).join('') : '';
  const recall = recallResults ? `<h4>命中消息处理结果</h4><ul>${recallResults}</ul>` : '';
  const reviewStatus = review.review_enabled === false
    ? `判断已关闭 · ${review.candidate_count || 0} 条近期候选未审核`
    : `最近 ${review.scan_window_seconds / 60} 分钟 · 扫描 ${review.scan_count || 0} 条 · 命中 ${review.flagged || 0} 条${review.indices?.length ? '（消息序号：'+review.indices.join('、')+'）' : ''}`;
  return `<h3>性骚扰判断任务</h3><p class="hint">${reviewStatus}</p><p class="hint">${review.recall_enabled ? '撤回开关已开启，机器人尝试撤回' : '撤回开关关闭，未调用撤回接口'}</p>${recall}`;
}
$('word-history-rows').onclick = $('trace-list').onclick = event => {
  const button = event.target.closest('[data-trace]');
  if (!button) return;
  busy(button, async () => {
    const row = await api('traces/'+button.dataset.trace), d = row.details;
    $('trace-detail').innerHTML = `<div class="trace-meta"><span>${esc(traceTime(row.created))}</span><span>${esc(traceOrigins[row.origin])} · ${esc(row.kb_name)}</span><span>${esc(traceModes[row.mode])} · ${row.elapsed_ms} ms</span><span>${esc(traceDelivery[row.delivery])}</span></div><small>Trace ID：${esc(row.id)}<br>用户：${esc(row.user_id || '—')}<br>群：${esc(row.group_id || '—')}<br>会话：${esc(row.session_id || '—')}</small>${d.quota?`<h3>今日额度</h3><p>${d.quota.used} / ${d.quota.limit} 次 · 剩余 ${d.quota.remaining} 次 · ${esc(d.quota.day)}（北京时间）</p>`:''}<h3>用户问题</h3>${traceText(row.question)}${renderTraceConversationContext(d.conversation_context,d.memory)}${renderTraceSummary(d.summary)}${renderTraceImpressions(d.impressions)}${renderTraceHarassmentReview(d.harassment_review)}<h3>生成的回复</h3>${traceText(row.answer || (d.sticker?'（仅表情包）':''))}<p class="hint">原因：${esc(traceReason(row,d))}</p>${d.delivery?`<h3>QQ 实际发送内容</h3>${traceText(d.delivery.content)}<p class="hint">${esc(d.delivery.error || '')}</p>`:''}${d.sticker_policy?.mode==='advisory'?'<p class="hint">频率建议：闲聊类可以较高频率使用表情包，也可以只回复表情包；店铺咨询类控制在50%的轮次以下。由模型自主选择，不强制拦截。</p>':d.sticker_policy?.allowed===false?'<p class="hint">历史规则：上一条已附图，本次只发文字。</p>':''}${d.sticker?`<h3>表情包</h3>${traceText(d.sticker.name)}<p>${esc(d.sticker_delivery?.status==='sent'?'已发送':d.sticker_delivery?.status==='failed'?'图片失败，回退文字':'已选择，尚无发送回执')} ${esc(d.sticker_delivery?.error||'')}</p>`:''}${d.retrieval_skipped?'<p class="hint">PE1 判断当前无需检索，已跳过召回。</p>':''}${d.maintenance?`<h3>私聊维护操作</h3>${traceText(JSON.stringify(d.maintenance,null,2))}`:''}${d.moderation?`<h3>敏感词撤回事件</h3>${traceText(JSON.stringify(d.moderation,null,2))}<p class="hint">此 Trace 记录的是触发事件；QQ 撤回是否成功请查看机器人服务日志。</p>`:''}<h3>最终检索词</h3>${traceText((d.search_terms||[]).map(group=>Array.isArray(group)?'['+group.join(' + ')+']':group).join(' / '))}<h3>别名说明</h3>${traceText(d.alias_context)}<h3>召回过程</h3>${(d.retrievals||[]).map((search,index)=>`<details open><summary>第 ${index+1} 次召回 · ${search.elapsed_ms} ms · ${(search.searches||[]).length} 组查询 · ${(search.results||[]).length} 个去重分段</summary>${(search.searches||[]).map(group=>`<p class="hint">${group.kind==='original'?'用户原文 · ':''}${esc(JSON.stringify(group.query))} · ${group.elapsed_ms} ms · ${group.hits.length} 个命中</p>${traceText(group.hits.map(hit=>(hit.source_type==='qa'?'QA · ':'文档 · ')+hit.title+' · ID '+hit.chunk_id+' · score '+hit.score).join('\n'))}`).join('')}${(search.results||[]).map(result=>`<details><summary>${result.source_type==='qa'?'QA · ':'文档 · '}${esc(result.title)} · ${result.source_type==='qa'?'参考答案':'分段 '+(result.ordinal+1)} · ${esc(result.document_id)}</summary>${traceText(result.content)}</details>`).join('')}</details>`).join('') || '<p class="hint">本次未执行检索。</p>'}${d.tool_calls?.length?`<h3>工具执行</h3>${d.tool_calls.map(call=>`<p class="hint">${esc(call.name)} · ${esc(call.status)} · ${call.elapsed_ms ?? '—'} ms${call.error?' · '+esc(call.error):''}</p>`).join('')}`:''}<h3>模型调用</h3>${renderTraceCacheSummary(d.model_calls||[])}${(d.model_calls||[]).map(renderTraceModelCall).join('') || '<p class="hint">本次未调用模型。</p>'}<details><summary>携带的历史问答 · ${(d.history||[]).length/2} 轮</summary>${(d.history||[]).map(message=>`<h4>${message.role==='user'?'用户':'机器人'}</h4>${traceText(message.content)}`).join('')}</details><details><summary>本次模型与提示词</summary><p>${esc(d.model || '')}</p><h4>回答 System Prompt</h4>${traceText(d.system_prompt)}<h4>检索词提示词</h4>${traceText(d.keyword_prompt)}</details>${d.error_type?`<p class="error">异常类型：${esc(d.error_type)}</p>`:''}`;
    $('trace-dialog').showModal();
  });
};

let qaRows = [], qaKb = '', qaOffset = 0, qaTotal = 0, qaRequest = 0, qaSequence = 0, qaSaving = false;
const qaValue = row => ({question:row.question.trim(),answer:row.answer.trim()});
const qaDirty = row => !row.original || row.question.trim() !== row.original.question || row.answer.trim() !== row.original.answer;
function renderQAs() {
  $('qa-rows').innerHTML = qaRows.map(row=>`<tr data-qa-row="${row.key}"><td><textarea data-field="question" aria-label="问题 Q ${row.key}" rows="4" maxlength="1000" placeholder="例如：凯伊的价格是多少？">${esc(row.question)}</textarea></td><td><textarea data-field="answer" aria-label="答案 A ${row.key}" rows="5" maxlength="10000" placeholder="填写已确认的参考答案">${esc(row.answer)}</textarea></td><td><span class="badge" data-qa-status></span>${row.original?.publication==='pending'?`<p class="hint">待确认 · 置信度 ${row.original.confidence}%</p><button data-qa-action="approve">确认生效</button><button data-qa-action="reject">拒绝</button>`:row.original?.publication==='rejected'?'<p class="hint">已拒绝 · 不参与检索</p>':row.original?.lifecycle==='expired'||row.original?.lifecycle==='archived'?`<p class="hint">${row.original.lifecycle==='expired'?'已过期':'已归档'} · 请在商品档案复核</p>`:row.original?.confidence!=null?`<p class="hint">置信度 ${row.original.confidence}% · 已发布</p>`:''}${row.original?`<p class="hint">${row.original.origin==='model'?'模型写入':'人工写入'}${row.original.origin==='model'&&row.original.updated_by==='manual'?' · 人工修改':''}${row.original.superseded_by?' · 已被 QA '+row.original.superseded_by+' 更新':''}</p>${row.original.source_context&&row.original.source_context!=='{}'?`<details><summary>来源原文 / Debug</summary>${traceText(JSON.stringify(JSON.parse(row.original.source_context),null,2))}</details>`:''}`:''}${row.original?.updated_at?`<p class="hint">更新于 ${esc(new Date(row.original.updated_at).toLocaleString())}</p>`:''}<div class="alias-row-actions"><button class="row-button" data-qa-action="save">保存</button><button class="row-button" data-qa-action="reset">撤销</button><button class="row-button delete" data-qa-action="delete">删除</button></div></td></tr>`).join('');
  updateQAs();
}
function updateQAs() {
  for (const tr of $('qa-rows').children) {
    const row = qaRows.find(item=>item.key===tr.dataset.qaRow), dirty = qaDirty(row), badge=tr.querySelector('[data-qa-status]');
    badge.textContent = !row.original?'新增':dirty?'未保存':'已保存'; badge.classList.toggle('pending',dirty);
    tr.classList.toggle('alias-dirty',dirty);
    tr.querySelectorAll('textarea').forEach(input=>{input.disabled=qaSaving;});
    tr.querySelector('[data-qa-action="save"]').disabled = qaSaving || !dirty;
    tr.querySelector('[data-qa-action="reset"]').disabled = qaSaving || !dirty;
    tr.querySelector('[data-qa-action="delete"]').disabled = qaSaving;
  }
  $('qa-base').disabled=$('qa-search').disabled=$('refresh-qa').disabled=qaSaving;
  $('add-qa').disabled=qaSaving || !qaKb;
  $('qa-prev').disabled=qaSaving || !qaOffset; $('qa-next').disabled=qaSaving || qaOffset+20>=qaTotal;
  $('qa-empty').hidden=qaRows.length>0;
  $('qa-status').textContent=`共 ${qaTotal} 条已保存 QA · 第 ${Math.floor(qaOffset/20)+1} 页 · ${qaRows.filter(qaDirty).length} 行未保存`;
}
async function loadQAs(reset=false) {
  if(reset) qaOffset=0;
  const kb=$('qa-base').value, request=++qaRequest;
  qaKb='';qaRows=[];qaTotal=0;renderQAs(); $('qa-status').textContent=kb?'正在读取…':'请先创建知识库';
  if(!kb) return;
  try {
    const result=await api(`bases/${kb}/qa?q=${encodeURIComponent($('qa-search').value)}&offset=${qaOffset}${$('qa-pending').checked?'&publication=pending':''}`);
    if(request!==qaRequest) return;
    qaKb=kb;qaTotal=result.total;
    qaRows=result.items.map(item=>({key:String(item.id),original:item,question:item.question,answer:item.answer}));renderQAs();
  } catch(error){if(request===qaRequest)$('qa-status').textContent=error.message;throw error;}
}
$('qa-pending').onchange=()=>loadQAs(true).catch(error=>toast(error.message));
$('qa-base').onchange=()=>{ $('qa-search').value='';loadQAs(true).catch(error=>toast(error.message)); };
$('refresh-qa').onclick=()=>loadQAs(true).catch(error=>toast(error.message));
$('qa-search').onkeydown=event=>{if(event.key==='Enter')loadQAs(true).catch(error=>toast(error.message));};
$('qa-prev').onclick=()=>{qaOffset=Math.max(0,qaOffset-20);loadQAs().catch(error=>toast(error.message));};
$('qa-next').onclick=()=>{qaOffset+=20;loadQAs().catch(error=>toast(error.message));};
$('add-qa').onclick=()=>{qaRows.unshift({key:'new-'+(++qaSequence),original:null,question:'',answer:''});renderQAs();$('qa-rows').firstElementChild.querySelector('textarea').focus();};
$('qa-rows').oninput=event=>{const field=event.target.dataset.field,tr=event.target.closest('[data-qa-row]');if(!field||!tr)return;qaRows.find(row=>row.key===tr.dataset.qaRow)[field]=event.target.value;updateQAs();};
$('qa-rows').onclick=async event=>{
  const button=event.target.closest('[data-qa-action]');if(!button||button.disabled||qaSaving)return;
  const action=button.dataset.qaAction,row=qaRows.find(item=>item.key===button.closest('tr').dataset.qaRow),kb=qaKb;
  if(action==='approve'||action==='reject'){
    if(qaDirty(row)){toast('请先保存或撤销本行修改，再确认');return;}
    qaSaving=true;updateQAs();
    try{await api(`learning/reviews/${row.original.id}/${action}`,'POST',{});await loadQAs();toast(action==='approve'?'已确认生效':'已拒绝');}catch(error){toast(error.message);}finally{qaSaving=false;updateQAs();}return;
  }
  if(action==='reset') {if(row.original){row.question=row.original.question;row.answer=row.original.answer;}else qaRows=qaRows.filter(item=>item!==row);renderQAs();return;}
  if(action==='delete'&&row.original&&!await confirmDelete(`删除这条 QA？\n${row.original.question.slice(0,100)}`))return;
  if(kb!==qaKb||!qaRows.includes(row))return;
  if(action==='delete'&&!row.original){qaRows=qaRows.filter(item=>item!==row);renderQAs();return;}
  const value=qaValue(row);
  if(action==='save'&&(!value.question||!value.answer)){toast('请填写问题 Q 和答案 A');return;}
  qaSaving=true;updateQAs();button.textContent='处理中…';
  try{
    if(action==='delete'){await api(`qa/${row.original.id}`,'DELETE',{revision:row.original.revision});qaRows=qaRows.filter(item=>item!==row);qaTotal--;toast('QA 已删除');}
    else {const saved=await api(row.original?`qa/${row.original.id}`:`bases/${kb}/qa`,row.original?'PUT':'POST',{...value,...(row.original?{revision:row.original.revision}:{})});if(!row.original)qaTotal++;row.original=saved;row.key=String(saved.id);row.question=saved.question;row.answer=saved.answer;toast('QA 已保存，下次提问生效');}
  }catch(error){toast(error.message);}finally{qaSaving=false;renderQAs();}
};

let learningRows=[], learningDefault='', learningRequest=0;
const learningTriggers={member_mention:'@ 成员 · 单条触发',quoted_reply:'引用回复 · 单条触发',message_count:'累计消息触发',idle_timeout:'静默10分钟触发'};
const learningStates={pending:'排队 / 等待重试',running:'学习中',completed:'已完成',error:'失败',cancelled:'已取消'};
function renderLearningBindings(){
  $('learning-bindings').innerHTML=learningRows.map((row,i)=>`<tr><td><select data-learning-field="qq" data-index="${i}" aria-label="管理员 QQ ${i+1}">${['1229837719','471718054'].map(qq=>`<option ${row.qq===qq?'selected':''}>${qq}</option>`).join('')}</select></td><td><input data-learning-field="member_id" data-index="${i}" aria-label="成员 OpenID ${i+1}" maxlength="128" value="${esc(row.member_id)}"></td><td><button type="button" data-remove-learning="${i}">删除行</button></td></tr>`).join('');
}
$('learning-bindings').oninput=event=>{const key=event.target.dataset.learningField;if(key)learningRows[Number(event.target.dataset.index)][key]=event.target.value;};
$('learning-bindings').onclick=event=>{const b=event.target.closest('[data-remove-learning]');if(b){learningRows.splice(Number(b.dataset.removeLearning),1);renderLearningBindings();}};
$('learning-add-binding').onclick=()=>{learningRows.push({qq:'1229837719',group_id:'',member_id:''});renderLearningBindings();};
async function loadLearning(){
  const kb=$('learning-base').value, generation=++learningRequest;
  if(!kb){$('learning-status').textContent='请先创建知识库';return;}
  const cfg=await api(`bases/${kb}/learning`);if(generation!==learningRequest)return;
  $('learning-enabled').checked=cfg.enabled;$('learning-threshold').value=cfg.threshold;$('learning-prompt').value=cfg.prompt;learningDefault=cfg.default_prompt;
  learningRows=cfg.bindings.length?cfg.bindings:['1229837719','471718054'].map(qq=>({qq,group_id:'',member_id:''}));renderLearningBindings();
  $('learning-status').textContent=!cfg.ingestion_ready?'服务器尚未配置学习事件密钥':cfg.enabled?'学习已启用：各群群主自动监听，绑定成员全群生效':'学习已关闭';
  await loadLearningJobs();
}
$('learning-base').onchange=()=>loadLearning().catch(error=>toast(error.message));
$('learning-restore').onclick=()=>{$('learning-prompt').value=learningDefault;};
$('learning-form').onsubmit=event=>{event.preventDefault();busy(event.submitter,async()=>{
  const kb=$('learning-base').value;
  await api(`bases/${kb}/learning`,'PUT',{enabled:$('learning-enabled').checked,threshold:Number($('learning-threshold').value),prompt:$('learning-prompt').value,bindings:learningRows.filter(r=>r.group_id.trim()||r.member_id.trim()).map(r=>({qq:r.qq,group_id:r.group_id.trim(),member_id:r.member_id.trim()}))});
  await loadLearning();toast('学习配置已保存');
});};
async function loadLearningJobs(){
  const kb=$('learning-base').value;if(!kb)return;
  const result=await api(`learning/jobs?kb_id=${encodeURIComponent(kb)}`);if(kb!==$('learning-base').value)return;
  $('learning-pending').textContent=`待累计管理员消息：${result.pending_messages} 条 · 最近7天，最多50个任务`;
  $('learning-jobs').innerHTML=result.items.map(j=>`<tr><td>${esc(new Date(j.created*1000).toLocaleString())}<p class="hint">${esc(learningTriggers[j.trigger]||'')}</p></td><td>${esc(j.group_id)}</td><td>${esc(learningStates[j.status]||j.status)}${j.error?`<p class="hint">${esc(j.error)}</p>`:''}</td><td><button data-learning-job="${j.id}">查看详情</button>${j.status==='error'?`<button data-learning-retry="${j.id}">重试</button>`:''}</td></tr>`).join('')||'<tr><td colspan="4">暂无任务，群主或绑定管理员触发学习后会显示在这里。</td></tr>';
}
$('learning-refresh').onclick=()=>loadLearningJobs().catch(error=>toast(error.message));
$('learning-close').onclick=()=>$('learning-dialog').close();
$('learning-jobs').onclick=async event=>{try{
 const retry=event.target.closest('[data-learning-retry]');if(retry){await api(`learning/jobs/${retry.dataset.learningRetry}/retry`,'POST',{});await loadLearningJobs();return;}
 const b=event.target.closest('[data-learning-job]');if(!b)return;
 const row=await api(`learning/jobs/${b.dataset.learningJob}`),d=row.details;
 $('learning-detail').innerHTML=`<p>${esc(learningStates[row.status])} · 尝试 ${row.attempts} 次 · ${esc(row.error)}</p><p>Trace ID：${esc(row.id)} · ${esc(learningTriggers[d.trigger]||'')} · ${d.elapsed_ms||0} ms</p><h3>相关性判断</h3>${traceText(d.classification?JSON.stringify(d.classification,null,2):'尚未完成判断')}<h3>人工确认记录</h3>${traceText(JSON.stringify(d.reviews||[],null,2))}<h3>知识变更</h3>${(d.changes||[]).map(c=>`<details open><summary>${esc(c.action)}${c.confidence!=null?' · '+c.confidence+'%':''} · QA ${c.qa_id} · ${esc(c.qq||'')}</summary>${c.before?`<h4>更新前</h4>${traceText(c.before.answer)}<p>原更新时间：${esc(c.before.updated_at)}</p>`:''}${c.after?`<h4>${esc(c.after.question)}</h4>${traceText(c.after.answer)}<p>更新时间：${esc(c.after.updated_at)}</p>`:''}${c.reason?traceText(c.reason):''}${c.change_reason?traceText(c.change_reason):''}${c.proposed?traceText(JSON.stringify(c.proposed,null,2)):''}<h4>来源原话</h4>${traceText(c.quote||'')}<p>消息 ID：${esc(c.source_id)}</p></details>`).join('')||'<p>没有知识变更（闲聊、未执行或执行失败）。</p>'}<h3>聊天上下文</h3>${(d.context||[]).map(m=>`<h4>${esc(m.qq||'普通成员')} · ${esc(new Date(m.at*1000).toLocaleString())}${(d.batch_source_ids||[]).includes(m.message_id)?' · 本批来源':''}</h4>${traceText(m.content)}${m.reference&&(m.reference.quotes||[]).length?`<details open><summary>引用内容（仅用于理解回复对象）</summary>${(m.reference.quotes||[]).map(q=>traceText(q.content)).join('')}</details>`:''}`).join('')}<details><summary>上文去重索引</summary>${traceText(JSON.stringify(d.context_by_source||{},null,2))}</details><details><summary>引用 / @ 双方最近1小时 · 每对10条上文</summary>${traceText(JSON.stringify(d.pair_context_by_source||d.mention_context_by_source||{},null,2))}</details><details><summary>更新前的知识检索</summary>${traceText(JSON.stringify(d.retrievals||[],null,2))}</details><details><summary>模型输入 / 输出</summary>${renderTraceCacheSummary(d.model_calls||[])}${traceText(JSON.stringify(d.model_calls||[],null,2))}</details>`;
 $('learning-dialog').showModal();
 }catch(error){toast(error.message);}};

async function loadStickers() {
 const {items}=await api('stickers');
 $('sticker-empty').hidden=items.length>0;
 $('sticker-rows').innerHTML=items.map(s=>`<tr data-sticker="${s.id}"><td><img class="sticker-preview" src="${esc(s.url)}" alt="${esc(s.name)}" loading="lazy" referrerpolicy="no-referrer"></td><td><input aria-label="表情包名字" data-field="name" value="${esc(s.name)}" maxlength="60"></td><td><input aria-label="图片路径" data-field="path" value="${esc(s.path)}" maxlength="2000"><small>${esc(new Date(s.updated_at).toLocaleString())}</small></td><td><input aria-label="启用表情包" data-field="enabled" type="checkbox" ${s.enabled?'checked':''}></td><td><button data-action="save">保存</button><button data-action="delete">删除</button></td></tr>`).join('');
 $('sticker-rows').querySelectorAll('tr').forEach(row=>{
   const original=items.find(s=>String(s.id)===row.dataset.sticker);
   row.querySelectorAll('button').forEach(button=>button.onclick=()=>busy(button,async()=>{
     if(button.dataset.action==='delete') {if(!confirm('删除这个表情包？'))return;await api('stickers/'+original.id,'DELETE');}
     else await api('stickers/'+original.id,'PUT',{name:row.querySelector('[data-field=name]').value,path:row.querySelector('[data-field=path]').value,enabled:row.querySelector('[data-field=enabled]').checked,revision:original.revision});
     await loadStickers();toast('已保存');
   }));
 });
}
$('sticker-add').onsubmit=event=>{event.preventDefault();busy(event.submitter,async()=>{
 const form=event.target;const file=selectedStickerFile;
 if(!form.elements.name.value.trim())event.submitter.textContent='正在看图命名并保存…';
 if(file){
   if(file.size>5*1024*1024)throw new Error('图片不能超过 5 MB');
   const response=await fetch('/knowledge/api/stickers/upload?name='+encodeURIComponent(form.elements.name.value),{method:'POST',headers:{Authorization:'Bearer '+state.token,'Content-Type':file.type||'application/octet-stream'},body:file});
   const result=await response.json();if(!response.ok)throw new Error(result.error||'上传失败');
 }else await api('stickers','POST',{name:form.elements.name.value,path:form.elements.path.value});form.reset();await loadStickers();toast('已添加表情包');
});};

let selectedStickerFile=null;
function clearStickerUpload(){
 selectedStickerFile=null;$('sticker-file').value='';$('sticker-file-info').textContent='PNG / JPG / GIF，每次一张，最大 5 MB';
 $('sticker-upload-preview').hidden=true;$('sticker-upload-preview').removeAttribute('src');$('sticker-file-clear').hidden=true;
}
function selectStickerFiles(files){
 if(!files.length)return;
 if(files.length!==1){toast('请每次拖入一张图片');return;}
 const file=files[0];
 if(!['image/png','image/jpeg','image/gif'].includes(file.type)&&!(/\.(png|jpe?g|gif)$/i).test(file.name)){toast('请选择 PNG、JPG 或 GIF 图片');return;}
 if(file.size>5*1024*1024){toast('图片不能超过 5 MB');return;}
 selectedStickerFile=file;
 $('sticker-file-info').textContent=file.name+' · '+(file.size/1024).toFixed(0)+' KB · 点击添加后上传';$('sticker-file-clear').hidden=false;
 $('sticker-upload-preview').hidden=true;
 const reader=new FileReader();reader.onload=()=>{if(selectedStickerFile===file){$('sticker-upload-preview').src=reader.result;$('sticker-upload-preview').hidden=false;}};reader.readAsDataURL(file);
}
$('sticker-file').onchange=event=>{selectStickerFiles(event.target.files);};
$('sticker-file-clear').onclick=clearStickerUpload;
$('sticker-add').addEventListener('reset',clearStickerUpload);
const stickerDrop=$('sticker-drop');
stickerDrop.ondragover=event=>{event.preventDefault();event.dataTransfer.dropEffect='copy';stickerDrop.classList.add('drag-over');};
stickerDrop.ondragleave=event=>{if(!stickerDrop.contains(event.relatedTarget))stickerDrop.classList.remove('drag-over');};
stickerDrop.ondrop=event=>{event.preventDefault();stickerDrop.classList.remove('drag-over');selectStickerFiles(event.dataTransfer.files);};
// Files dropped outside the target should not navigate away from the unsaved form.
for(const type of ['dragover','drop'])document.addEventListener(type,event=>{if(!$('view-stickers').hidden&&Array.from(event.dataTransfer?.types||[]).includes('Files'))event.preventDefault();});

async function loadOwnerNotifications(){
 const data=await api('owner-notifications');$('owner-notify-enabled').checked=data.config.enabled;$('owner-notify-openid').value=(data.config.openids||[data.config.openid].filter(Boolean)).join('\n');
 const labels={pending:'等待发送',sending:'发送中',delivered:'已发送',failed:'发送失败',uncertain:'发送结果未知'};
 $('owner-notify-list').innerHTML=data.items.length?data.items.map(row=>`<p>${esc(new Date(row.created*1000).toLocaleString())} · ${esc(row.title)} · 接收人 ${esc(row.recipient)} · ${esc(labels[row.status]||row.status)} ${esc(row.error)} ${['failed','uncertain'].includes(row.status)?`<button type="button" data-notify-retry="${row.id}">重试</button>`:''}</p>`).join(''):'<p class="hint">暂无通知。配置并启用后，新生效的知识变更会在这里显示。</p>';
}
$('owner-notify-form').onsubmit=event=>{event.preventDefault();busy(event.submitter,async()=>{await api('owner-notifications','PUT',{enabled:$('owner-notify-enabled').checked,openids:$('owner-notify-openid').value.split(/[\s,，;；]+/).filter(Boolean)});await loadOwnerNotifications();toast('通知配置已保存');});};
$('owner-notify-refresh').onclick=()=>loadOwnerNotifications().catch(error=>toast(error.message));
$('owner-notify-list').onclick=event=>{const button=event.target.closest('[data-notify-retry]');if(button)busy(button,async()=>{if(!confirm('重新发送这条更新通知？结果未知的通知可能已经送达。'))return;await api('owner-notifications/'+button.dataset.notifyRetry+'/retry','POST',{});await loadOwnerNotifications();});};
for(const id of ['admin-name','admin-qq','handoff-groups'])$(id).closest('label').hidden=true;

$('answer-settings-form').insertAdjacentHTML('afterend', `<form id="private-maintenance-form" class="panel form-panel"><h2>私聊维护权限</h2><p>授权账号可使用 /modify 知识库、/modify qa、/add 商品库，并通过连续对话维护；/退出 结束。与更新通知接收人分别配置。</p><label>允许维护的私聊 OpenID（可多个）<textarea id="private-maintenance-openids" rows="3" placeholder="每行一个，或用逗号分隔，最多20个"></textarea></label><button class="primary" type="submit">保存维护权限</button></form>`);
$('private-maintenance-form').onsubmit=event=>{event.preventDefault();busy(event.submitter,async()=>{await api('private-maintenance-settings','PUT',{openids:$('private-maintenance-openids').value.split(/[\s,，;；]+/).filter(Boolean)});toast('私聊维护权限已保存');});};
