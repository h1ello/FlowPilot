const $ = s => document.querySelector(s);
const page = $('#page'),
  modal = $('#modal');
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;'
} [c]));
const names = {
  home: '工作概览',
  tickets: '工单中心',
  runs: '执行详情',
  review: '人工审批',
  eval: '评估中心'
};
if (document.body.dataset.team==='yes' && document.body.dataset.role==='reviewer') {
  names.apps='应用接入';
}
const paths = [
  'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  'M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4zM15 8v2m0 4v2',
  'M3 12h4l3-8 4 16 3-8h4',
  'M9 3h6v4H9zM8 5H5v16h14V5h-3M8 14l3 3 5-6',
  'M4 20h16M6 16v-5m6 5V4m6 12V8',
  'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 17h7m-3.5-3.5v7'
];
const icon = i => `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[i]}"/></svg>`;
const statusNames = {
  new: '未运行',
  queued: '排队中',
  running: '运行中',
  pending: '待审批',
  sent: '已模拟发送',
  rejected: '已拒绝',
  failed: '执行失败',
  limit: '达到上限',
  escalated: '转人工'
};
const samples = {
  '登录故障': '30 名员工无法登录系统，已影响正常办公。',
  '订单进度': '帮我查询订单 ORD-1001 的交付进度。',
  '账号状态': '请核实账号状态 ACC-101。',
  '发票申请': '如何申请企业发票并更正抬头？',
  '无匹配依据': '请帮我采购办公室桌椅。'
};
const badge = s => `<span class="badge ${esc(s)}">${esc(statusNames[s])}</span>`;
const stamp = s => new Date(s.replace(' ', 'T') + 'Z').toLocaleString('zh-CN', {
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit'
});
const pct = n => n == null ? '—' : (100 * n).toFixed(1) + '%';
const stat = (label, value, i) => `<div class="stat"><label>${label}${icon(i)}</label><strong>${esc(value??'—')}</strong></div>`;
const empty = (title, desc, button = '') => `<div class="empty"><h3>${title}</h3><p>${desc}</p>${button}</div>`;
let rows = [],
  metrics = {},
  busy = false,
  version = 0,
  timer;
async function api(path, body) {
  const response = await fetch('/api/' + path, body === undefined ? {} : {
    method: 'POST',
    headers: {
      ...(path.endsWith('/run') ? {Prefer:'respond-async'} : {}),
      'Content-Type': 'application/json',
      'X-CSRF-Token': $('meta[name=csrf]').content
    },
    body: JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : '操作失败，请检查输入或刷新页面');
  return data;
}

function notify(msg, sticky = false) {
  clearTimeout(timer);
  $('#notice').textContent = msg;
  $('#notice').hidden = false;
  if (!sticky) timer = setTimeout(() => $('#notice').hidden = true, 3600);
}

function tickets(list) {
  return list.map(t => `<a class="ticket" href="#runs/${t.id}"><span class="id">#${String(t.id).padStart(4,'0')}</span><div><strong>${esc(t.body)}</strong><time>${stamp(t.created)} · ${t.mode==='live'?'真实模型':t.mode?'离线演示':'待启动'}</time></div>${badge(t.status)}</a>`).join('') || empty('暂无匹配工单', '可新建工单，或调整筛选条件。', '<button data-new>新建工单</button>');
}

function home(pending) {
  return `<h1>工作概览</h1><p>查看工单与 Agent 运行情况。审批只写入模拟发件箱，飞书发送需另行确认。</p>
  <div class="stats">${stat('工单总数',rows.length,1)}${stat('待审批',pending,3)}${stat('草稿生成率',pct(metrics.success),4)}${stat('平均耗时',metrics.avg_ms==null?'—':(metrics.avg_ms/1000).toFixed(2)+' s',2)}${stat('已记录 Token',metrics.tokens,0)}</div>
  <div class="split"><section class="card"><div class="row heading"><h2>最近工单</h2><a href="#tickets">查看全部 →</a></div>
  ${rows.length?tickets(rows.slice(0,7)):empty('从一条客户诉求开始','用虚构的登录故障体验知识检索、MCP 查询和人工审批，无需 API Key。','<button class="primary" data-sample="登录故障">创建登录故障示例</button>')}</section>
  <div><section class="card focus pad"><div class="row"><h2>审批队列</h2>${icon(3)}</div><strong>${pending}</strong><p>${pending?'份草稿等待你核对引用和回复内容':'目前没有待审批的回复'}</p><a href="#review">进入人工审批 →</a></section>
  <section class="card pad"><h2>示例工单</h2><p>点击填入虚构业务数据</p>${Object.keys(samples).map(k=>`<button class="quick" data-sample="${k}">${k}<span>＋</span></button>`).join('')}</section></div></div>`;
}

function list(key) {
  const source = rows.filter(t => key === 'review' ? t.status === 'pending' : key === 'runs' ? t.run_id : true);
  page.innerHTML = `<h1>${names[key]}</h1><p>${key==='review'?'核对草稿与依据后再决定是否模拟发送。':'选择工单查看执行轨迹、引用与审批记录。'}</p><section class="card"><div class="row heading"><input id="query" placeholder="搜索工单内容或编号" aria-label="搜索工单"><select aria-label="状态" id="filter" ${key==='review'?'hidden':''}><option value="">全部状态</option>${Object.entries(statusNames).map(([k,n])=>`<option value="${k}">${n}</option>`).join('')}</select></div><div id="records"></div></section>`;
  const filter = () => $('#records').innerHTML = tickets(source.filter(t => (!$('#filter').value || t.status === $('#filter').value) && (t.body + ' #' + t.id).toLowerCase().includes($('#query').value.toLowerCase())));
  $('#query').oninput = $('#filter').onchange = filter;
  filter();
}

function argumentsText(text) {
  try {
    return JSON.stringify(JSON.parse(text))
  } catch {
    return text
  }
}

function trace(run) {
  let i = 0;
  return run.trace.slice(1).map(m => {
    if (m.role === 'tool') {
      const observation = JSON.parse(m.content);
      return `<div class="event"><b>${observation.error?'工具失败':'返回依据'}</b><p>${esc(observation.result||observation.error||'未检索到相关资料')}</p></div>`;
    }
    const metric = run.usage[i++];
    return `<div class="event"><b>第 ${i} 轮 · ${m.tool_calls?'调用工具':'生成回复'}</b>
    ${(m.tool_calls||[]).map(c=>`<p>${esc(c.function.name)} · ${esc(argumentsText(c.function.arguments))}</p>`).join('')}
    ${metric?`<small>${esc(metric.model)} · ${metric.elapsed_ms} ms · ${metric.usage?.total_tokens??'—'} Token · ${esc(metric.finish_reason)}</small>`:''}</div>`;
  }).join('');
}

function enterprise(t,r,config){
  const refs=config.odoo?[...new Set(t.body.match(/(?<![A-Za-z0-9_-])(?:SO|CRM)-[1-9][0-9]{0,8}(?![A-Za-z0-9_-])/g)||[])]:[];
  const lookup=refs.map(ref=>`<button data-odoo="${ref}" data-ticket="${t.id}">查询 ${ref}</button>`).join('');
  const chat=config.feishu;
  const notify=r?.notice?`<p>飞书 · ${esc(r.destination)} · ${esc(r.notice)} · ${esc(r.notified_by)}</p>`:
      chat && r?.action==='approve'?`<button data-notify="${r.id}" data-chat="${esc(chat.chat_id)}" data-label="${esc(chat.label)}">发送已审批回复到飞书 · ${esc(chat.label)}</button>`:'';
  if(!lookup&&!notify)return '';
  return `<section class="card pad"><h2>企业连接器 · 真实环境</h2><div class="items gap">${lookup}${notify}</div><div class="text" id="external-result"></div></section>`;
}

function detail(t, r, config) {
  const start = `<h2>启动 Agent</h2><p>离线模式不会向模型服务发送内容。真实模式会发送工单与检索结果，可能产生费用。</p><div class="items"><select id="mode" aria-label="模型模式"><option value="offline">离线演示</option><option value="live">真实模型 · 计费</option></select><button class="primary" data-run="${t.id}">开始执行</button></div>`;
  const decision = `<div class="items" data-review="${esc(r?.id)}"><button class="primary" data-action="approve">批准并模拟发送</button><button data-action="reject">拒绝</button><button data-action="escalate">转人工</button></div>`;
  return `<div class="row"><h1>工单 #${String(t.id).padStart(4,'0')}</h1>${badge(t.status)}</div><div class="split"><div><section class="card pad"><h2>客户诉求</h2><div class="text">${esc(t.body)}</div><small>${stamp(t.created)} · ${t.mode==='live'?'真实模型':t.mode?'离线演示':'尚未执行'}</small></section>
  <section class="card pad">${!r?start:`<h2>回复草稿</h2>${r.draft?`<div class="draft text">${esc(r.draft)}</div>`:`<p>${esc(r.error||({queued:'已排队，稍后自动更新',running:'正在执行，稍后自动更新',limit:'已停止重复调用',escalated:'依据不足，需人工核实。未发送回复。'}[r.status]))}</p>`}
  ${r.status==='pending'?(document.body.dataset.role==='reviewer'?decision:'<p>等待审批员处理</p>'):''}
  ${r.attempts!=null?`<p>模拟接收端 · ${r.delivered?'已确认 '+stamp(r.delivered):'等待投递确认'} · 尝试 ${r.attempts} 次</p>`:''}
  ${r.action?`<p>审批记录 · ${esc(r.reviewer||'历史记录')} · ${stamp(r.decided)} · ${esc({approve:'已批准，加入模拟发件箱',reject:'已拒绝，未发送',escalate:'已创建模拟升级工单'}[r.action])}</p>`:''}`}</section>${enterprise(t,r,config)}</div>
  <section class="card pad"><div class="row"><h2>执行轨迹</h2><small>${r?.elapsed_ms!=null?r.elapsed_ms+' ms':'未完成'}</small></div>
  <div class="gap">${r?trace(r):'<p>启动后展示工具参数和引用原文。</p>'}</div></section></div>`;
}

function report(r) {
  const heading = '<div class="row"><h1>评估中心</h1><button class="primary" data-eval>运行离线评估</button></div><p>固定样例验证流程与检索表现，不调用真实模型。</p>';
  if (!r) return heading + '<section class="card">' + empty('还没有评估记录', '运行一次评估，查看任务结果、工具选择和审批违规。') + '</section>';
  return heading + `<div class="stats">${stat('通过场景',r.passed+'/'+r.cases,3)}${stat('任务成功率',pct(r.task_success_rate),4)}${stat('工具选择错误',r.tool_selection_errors,2)}${stat('审批违规',r.approval_violations,1)}${stat('重复发送',r.duplicate_deliveries,0)}</div>
  ${r.retrieval?`<section class="card pad"><h2>检索质量 · ${r.retrieval.queries} 条样例</h2><div class="text">Recall@3　${pct(r.retrieval.recall_at_3)}　　MRR　${r.retrieval.mrr.toFixed(3)}　　拒答率　${pct(r.retrieval.abstention_rate)}</div></section>`:''}
  <section class="card report"><table><thead><tr><th>场景</th><th>工具序列</th><th>终态</th><th>结果</th></tr></thead><tbody>${r.results.map(x=>`<tr><td>${esc(x.case)}</td><td>${esc(x.tools.join(' → '))}</td><td>${badge(x.status)}</td><td>${x.success?'通过':'失败 · '+esc(x.reason||'检查轨迹')}</td></tr>`).join('')}</tbody></table></section>`;
}
const serviceNames = {github:'GitHub',odoo:'Odoo ERP / CRM',feishu:'飞书'};
const operationNames = {check:'连接检查',import:'导入工单',lookup:'查询记录',send:'发送群消息'};
let preview = null;
function integrations(config) {
  const descriptions = {
    github: config.github ? config.github+' · 读取最近更新的 15 条 Issue 和 PR，仅导入标题与编号。' : '由管理员指定一个公开仓库，导入 Issue 与 PR。',
    odoo: '只读检查销售订单和 CRM 商机权限。工单中使用 SO-15 或 CRM-15 查询内部编号。',
    feishu: config.feishu ? '目标群 · '+config.feishu.label+'。验证仅获取应用令牌，发送前需单独确认。' : '审批后可将回复发送至指定飞书群。需要企业自建应用。'
  };
  const cards = Object.entries(serviceNames).map(([key,name]) => {
    const event = config.events.find(e => e.service===key && e.operation==='check');
    const check = event && config[key] ? '上次检查 '+stamp(event.created)+' · '+({ok:'通过',error:'失败',started:'尚无结果'}[event.outcome]) : '';
    return `<section class="card pad"><div class="row"><h2>${name}</h2><span class="badge ${config[key]?'sent':''}">${config[key]?'已配置':'未配置'}</span></div>
      <p>${esc(descriptions[key])}</p><div class="items">${config[key]?`<button data-check="${key}" class="${key==='github'?'primary':''}">${key==='github'?'读取仓库动态':'验证连接'}</button>`:'<small>等待管理员配置</small>'}
      <time>${esc(check)}</time></div></section>`;
  }).join('');
  const items = preview?.repository===config.github ? preview.items : null;
  const feed = items ? `<section class="card pad"><h2>仓库动态</h2><p>导入前请核对标题。不会写回 GitHub，也不会自动调用模型。</p>${items.map((item,i)=>`
    <div class="row source-item"><div><a target="_blank" rel="noopener noreferrer" href="https://github.com/${config.github}/issues/${item.number}">${item.kind} #${item.number} ↗</a> · ${item.state==='open'?'开放':'已关闭'}
      <div class="text">${esc(item.title)}</div></div><button data-import="${i}">导入或打开工单</button></div>`).join('')||'<p>仓库中暂无 Issue 或 PR。</p>'}</section>` : '';
  const history = config.events.map(e=>`<tr><td>${stamp(e.created)}</td><td>${esc(e.actor)}</td><td>${esc(serviceNames[e.service])}</td><td>${esc(operationNames[e.operation])}</td><td>${({ok:'成功',error:'失败',started:'尚无结果'})[e.outcome]}</td></tr>`).join('');
  return `<h1>应用接入</h1><p>手动检查连接或导入工单。配置与操作记录仅对当前团队审批员可见。</p>
    <div class="split connections"><div>${cards}</div><div>${feed}<section class="card pad"><h2>最近操作</h2>
    ${history?`<div class="integration-log"><table><thead><tr><th>时间</th><th>操作人</th><th>应用</th><th>操作</th><th>结果</th></tr></thead><tbody>${history}</tbody></table></div>`:'<p>首次检查后，结果会显示在这里。</p>'}</section></div></div>`;
}

async function render() {
  const seq = ++version;
  const [route, id] = location.hash.slice(1).split('/'), key = Object.hasOwn(names, route) ? route : 'home';
  const data = await Promise.all([api('tickets'), api('metrics')]);
  if (seq !== version) return;
  [rows, metrics] = data;
  const pending = rows.filter(t => t.status === 'pending').length;
  $('#nav').innerHTML = Object.entries(names).map(([k, n], i) => `<a href="#${k}" class="${k===key?'active':''}">${icon(i)}${n}${k==='review'&&pending?`<b>${pending}</b>`:''}</a>`).join('');
  $('#crumb').textContent = '客服工作台　/　' + names[key];
  if (key === 'home') page.innerHTML = home(pending);
  else if (key === 'apps') {
    const config=await api('connectors');
    if (seq===version) page.innerHTML=integrations(config);
  }
  else if (key === 'eval') {
    const r = metrics.last_eval ? await api('evaluations/' + metrics.last_eval) : null;
    if (seq === version) page.innerHTML = report(r);
  } else if (key === 'runs' && id) {
    const t = rows.find(t => t.id === Number(id));
    if (!t) {
      location.hash = 'tickets';
      return;
    }
    const r = t.run_id ? await api('runs/' + t.run_id) : null;
    const config = document.body.dataset.team==='yes' && document.body.dataset.role==='reviewer'
      ? await api('connectors').catch(e=>{notify(e.message);return {}}):{};
    if (seq === version) page.innerHTML = detail(t, r, config);
    if (['queued','running'].includes(r?.status)) {
      setTimeout(() => {
        if (seq === version) render().catch(e => notify(e.message));
      }, 1500);
    }
  } else list(key);
}
async function work(fn) {
  if (busy) return;
  busy = true;
  notify('正在处理，请稍候…', true);
  try {
    await fn();
    await render();
    $('#notice').hidden = true
  } catch (e) {
    notify(e.message);
    await render().catch(() => {});
  } finally {
    busy = false
  }
}
$('#examples').innerHTML = Object.keys(samples).map(k => `<button type="button" data-sample="${k}">${k}</button>`).join('');
$('#form').onsubmit = e => {
  e.preventDefault();
  const body = $('#body').value.trim();
  if (!body) return;
  modal.close();
  work(async () => {
    const t = await api('tickets', {
      body
    });
    location.hash = 'runs/' + t.id
  });
};
document.addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b || busy) return;
  const d = b.dataset;
  if (b.id === 'close') modal.close();
  if (b.id === 'new' || 'new' in d || d.sample) {
    $('#body').value = samples[d.sample] || '';
    if (!modal.open) modal.showModal();
    $('#body').focus()
  }
  if (d.run) {
    const mode = $('#mode').value;
    if (mode === 'live' && !confirm('将发送此工单和工具结果给已配置的模型服务，最多 5 轮，可能产生费用。确认继续？')) return;
    work(() => api('tickets/' + d.run + '/run', {
      mode,
      confirm_cost: mode === 'live'
    }));
  }
  if(d.check){
    work(async()=>{
      if(d.check==='github') preview=null;
      const result=await api('connectors/'+d.check+'/check',{});
      if(d.check==='github') preview=result;
    });
  }
  if(d.import!==undefined && preview){
    const item=preview.items[Number(d.import)];
    if(item && confirm('确认将 '+preview.repository+' #'+item.number+' 导入当前团队？重复导入会打开已有工单。')){
      work(async()=>{
        const result=await api('connectors/github/import',{repository:preview.repository,number:item.number,title:item.title});
        location.hash='runs/'+result.ticket;
      });
    }
  }
  if(d.odoo){
    const box=$('#external-result');
    box.textContent='正在查询…';
    api('tickets/'+d.ticket+'/odoo/'+d.odoo,{}).then(data=>{
      box.textContent=data.reference+' · '+data.status;
    }).catch(e=>box.textContent=e.message);
  }
  if(d.notify && confirm('将已审批的回复真实发送到飞书群 '+d.label+' ('+d.chat+')。确认发送？')){
    work(()=>api('runs/'+d.notify+'/feishu',{confirm:true,chat_id:d.chat}));
  }
  if (d.action) {
    const id = b.closest('[data-review]').dataset.review;
    if (id) work(() => api('runs/' + id + '/decision', {
      action: d.action
    }));
  }
  if ('eval' in d) work(() => api('evaluations', {}));
});
window.onhashchange = () => {
  window.scrollTo(0, 0);
  render().catch(e => notify(e.message))
};
window.onhashchange();
