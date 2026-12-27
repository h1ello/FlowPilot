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
const paths = [
  'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  'M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4zM15 8v2m0 4v2',
  'M3 12h4l3-8 4 16 3-8h4',
  'M9 3h6v4H9zM8 5H5v16h14V5h-3M8 14l3 3 5-6',
  'M4 20h16M6 16v-5m6 5V4m6 12V8'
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
const badge = s => `<span class="badge ${esc(s)}">${esc(statusNames[s] || s)}</span>`;
const stamp = s => new Date(s.replace(' ', 'T') + 'Z').toLocaleString('zh-CN', {
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit'
});
const pct = n => n == null ? '—' : (100 * n).toFixed(1) + '%';
const stat = (label, value, i) => `<div class="stat"><span class="metric-label">${label}${icon(i)}</span><strong>${esc(value??'—')}</strong></div>`;
const empty = (title, desc, button = '') => `<div class="empty"><div class="empty-icon" aria-hidden="true">${icon(1)}</div><h3>${title}</h3><p>${desc}</p>${button}</div>`;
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
  return list.map(t => `<a class="ticket" href="#runs/${t.id}"><span class="id">#${String(t.id).padStart(4,'0')}</span><div><strong>${esc(t.body)}</strong><time>${t.from_feishu?'飞书群 · ':''}${stamp(t.created)} · ${t.mode==='live'?'真实模型':t.mode?'离线演示':'待启动'}</time></div>${badge(t.status)}</a>`).join('') || empty('暂无匹配工单', '可新建工单，或调整筛选条件。', '<button data-new>新建工单</button>');
}

function titleBlock(title, description, action = '') {
  return `<div class="page-title"><div><h1>${esc(title)}</h1><p>${esc(description)}</p></div>${action}</div>`;
}

function workflow() {
  const groups = [
    ['未运行', rows.filter(t => t.status === 'new').length, ''],
    ['执行中', rows.filter(t => ['queued', 'running'].includes(t.status)).length, ''],
    ['待审批', rows.filter(t => t.status === 'pending').length, 'queue'],
    ['已结束', rows.filter(t => ['sent', 'rejected', 'escalated', 'failed', 'limit'].includes(t.status)).length, '']
  ];
  return `<section class="card workflow" aria-label="工单状态分布"><div class="row heading"><div><h2>工单状态</h2><p class="section-note">当前工作区的真实工单分布</p></div><a class="action-link" href="#tickets">工单中心 →</a></div>
    <div class="workflow-stages">${groups.map(([name, count, style]) => `<div class="stage ${style}"><span class="stage-name">${name}</span><strong class="stage-count">${count}</strong><progress class="stage-track" value="${count}" max="${Math.max(rows.length,1)}" aria-label="${name}占比">${count}/${rows.length}</progress></div>`).join('')}</div>
  </section>`;
}

function home(pending) {
  return `<div class="overview">
  ${titleBlock('工作概览', '查看工单状态、追踪 Agent 执行、审核回复。审批仅模拟发送，真实连接器另行确认。',
    '<div class="context">'+(document.body.dataset.team==='yes'?'团队工作区':'本地工作区')+'</div>')}
  <div class="stats" aria-label="工作区指标">${stat('工单总数',rows.length,1)}${stat('待审批',pending,3)}${stat('草稿生成率',pct(metrics.success),4)}${stat('平均耗时',metrics.avg_ms==null?'—':(metrics.avg_ms/1000).toFixed(2)+' s',2)}${stat('已记录 Token',metrics.tokens,0)}</div>
  ${workflow()}
  <div class="split"><section class="card recent"><div class="row heading"><div><h2>最近工单</h2><p class="section-note">查看诉求、执行状态及审批记录</p></div><a class="action-link" href="#tickets">查看全部 →</a></div>
  ${rows.length?tickets(rows.slice(0,7)):empty('从一条客户诉求开始','用虚构的登录故障体验知识检索、MCP 查询和人工审批，无需 API Key。','<button class="primary" data-sample="登录故障">创建登录故障示例</button>')}</section>
  <div><section class="card focus pad"><div class="row"><h2>审批队列</h2>${icon(3)}</div><strong>${pending}</strong><p>${pending?'份草稿等待核对引用和回复内容':'目前没有待审批的回复'}</p><a class="action-link" href="#review">进入人工审批 →</a></section>
  <section class="card pad"><h2>示例工单</h2><p>使用虚构业务数据试运行</p>${Object.keys(samples).map(k=>`<button class="quick" data-sample="${k}">${k}<span aria-hidden="true">＋</span></button>`).join('')}</section></div></div></div>`;
}

function list(key) {
  const source = rows.filter(t => key === 'review' ? t.status === 'pending' : key === 'runs' ? t.run_id : true);
  page.innerHTML = `${titleBlock(names[key],key==='review'?'核对草稿与依据后再决定是否模拟发送。':'选择工单查看执行轨迹、引用与审批记录。')}<section class="card"><div class="row heading"><input id="query" placeholder="搜索工单内容或编号" aria-label="搜索工单"><select aria-label="状态" id="filter" ${key==='review'?'hidden':''}><option value="">全部状态</option>${Object.entries(statusNames).map(([k,n])=>`<option value="${k}">${n}</option>`).join('')}</select></div><div id="records"></div></section>`;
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
  return `${titleBlock("工单 #"+String(t.id).padStart(4,'0'),"核对客户诉求、回复草稿及执行依据。",badge(t.status))}<div class="split"><div><section class="card pad"><h2>客户诉求</h2><div class="text">${esc(t.body)}</div><small>${t.from_feishu?'飞书群 · ':''}${stamp(t.created)} · ${t.mode==='live'?'真实模型':t.mode?'离线演示':'尚未执行'}</small></section>
  <section class="card pad">${!r?start:`<h2>回复草稿</h2>${r.draft?`<div class="draft text">${esc(r.draft)}</div>`:`<p>${esc(r.error||({queued:'已排队，稍后自动更新',running:'正在执行，稍后自动更新',limit:'已停止重复调用',escalated:'依据不足，需人工核实。未发送回复。'}[r.status]))}</p>`}
  ${r.status==='pending'?(document.body.dataset.role==='reviewer'?decision:'<p>等待审批员处理</p>'):''}
  ${r.attempts!=null?`<p>模拟接收端 · ${r.delivered?'已确认 '+stamp(r.delivered):'等待投递确认'} · 尝试 ${r.attempts} 次</p>`:''}
  ${r.action?`<p>审批记录 · ${esc(r.reviewer||'历史记录')} · ${stamp(r.decided)} · ${esc({approve:'已批准，加入模拟发件箱',reject:'已拒绝，未发送',escalate:'已创建模拟升级工单'}[r.action])}</p>`:''}`}</section>${enterprise(t,r,config)}</div>
  <section class="card pad"><div class="row"><h2>执行轨迹</h2><small>${r?.elapsed_ms!=null?r.elapsed_ms+' ms':'未完成'}</small></div>
  <div class="gap">${r?trace(r):'<p>启动后展示工具参数和引用原文。</p>'}</div></section></div>`;
}

function report(r) {
  const heading = titleBlock('评估中心','固定样例验证流程与检索表现，不调用真实模型。','<button class="primary" data-eval>运行离线评估</button>');
  if (!r) return heading + '<section class="card">' + empty('还没有评估记录', '运行一次评估，查看任务结果、工具选择和审批违规。') + '</section>';
  return heading + `<div class="stats">${stat('通过场景',r.passed+'/'+r.cases,3)}${stat('任务成功率',pct(r.task_success_rate),4)}${stat('工具选择错误',r.tool_selection_errors,2)}${stat('审批违规',r.approval_violations,1)}${stat('重复发送',r.duplicate_deliveries,0)}</div>
  ${r.retrieval?`<section class="card pad retrieval"><h2>检索质量 · ${r.retrieval.queries} 条样例</h2><dl class="retrieval-grid"><div><dt>Recall@3</dt><dd>${pct(r.retrieval.recall_at_3)}</dd></div><div><dt>MRR</dt><dd>${r.retrieval.mrr.toFixed(3)}</dd></div><div><dt>拒答率</dt><dd>${pct(r.retrieval.abstention_rate)}</dd></div></dl></section>`:''}
  <section class="card report" aria-label="评估结果"><table role="table"><thead><tr role="row"><th scope="col">场景</th><th scope="col">工具序列</th><th scope="col">终态</th><th scope="col">结果</th></tr></thead><tbody>${r.results.map(x=>`<tr role="row"><td role="cell" data-label="场景">${esc(x.case)}</td><td role="cell" data-label="工具序列">${esc(x.tools.join(' → '))}</td><td role="cell" data-label="终态">${badge(x.status)}</td><td role="cell" data-label="结果">${x.success?'通过':'失败 · '+esc(x.reason||'检查轨迹')}</td></tr>`).join('')}</tbody></table></section>`;
}
async function render() {
  const seq = ++version;
  const [route, id] = location.hash.slice(1).split('/'), key = Object.hasOwn(names, route) ? route : 'home';
  const data = await Promise.all([api('tickets'), api('metrics')]);
  if (seq !== version) return;
  [rows, metrics] = data;
  const pending = rows.filter(t => t.status === 'pending').length;
  $('#nav').innerHTML = Object.entries(names).map(([k, n], i) => `<a href="#${k}" class="${k===key?'active':''}" ${k===key?'aria-current="page"':''}>${icon(i)}<span>${n}</span>${k==='review'&&pending?`<b>${pending}</b>`:''}</a>`).join('');
  $('#crumb').textContent = '客服工作台 / ' + names[key];
  if (key === 'home') page.innerHTML = home(pending);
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
