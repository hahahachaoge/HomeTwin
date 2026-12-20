'use strict';
if(new URLSearchParams(location.search).has('record'))document.body.classList.add('still');
const $=q=>document.querySelector(q);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const nf=(n,d=2)=>Number(n).toFixed(d);
const fmt=(n,d=2)=>String(Number(nf(n,d)));
const modes={study:'学习',normal:'日常',rest:'休息',unused:'闲置'};
const iconBtn=(act,icon,title,cls='')=>`<button class="iconbtn ${cls}" data-act="${act}" title="${title}" aria-label="${title}">${ico(icon)}</button>`;
function flatPlan(r){
  const a=r.rooms;
  return `<svg class="blueprint" viewBox="0 0 600 400" aria-label="客厅和书房平面图">
    <defs><pattern id="parquet" patternUnits="userSpaceOnUse" width="55" height="25"><path d="M0 0h55M0 12.5h55M12 0v12.5M40 12.5V25" stroke="#9c8459" stroke-width=".7" opacity=".25"/></pattern></defs>
    <path fill="${a.living.light?'#f9e7c7':'#e8eceb'}" d="M24 49h302v300H24z"/><path fill="${a.study.light?'#ffe4b6':'#e1e8e8'}" d="M326 49h250v300H326z"/><path fill="url(#parquet)" d="M24 49h552v300H24z"/>
    <g fill="none" stroke="#455c61" stroke-width="8" stroke-linecap="square"><path d="M24 49h552v300H24zM326 49v185m0 65v50"/></g>
    <path d="M326 299h-65a65 65 0 0 1 65-65" fill="none" stroke="#728381" stroke-dasharray="4 2"/>
    <g fill="#fff" stroke="#829894" stroke-width="2">
    <path d="M20 110h8v155h-8zM80 52v-7h165v7z"/>
    <rect x="84" y="127" width="180" height="152" rx="9" fill="#f4f8f6"/><rect x="68" y="80" width="220" height="70" rx="12"/><rect x="68" y="92" width="70" height="136" rx="9"/>
    <rect x="142" y="92" width="67" height="53" rx="8"/><rect x="214" y="92" width="67" height="53" rx="8"/><circle cx="200" cy="209" r="34" fill="#d8baa1"/><rect x="96" y="306" width="144" height="26" rx="5"/>
    <rect x="355" y="66" width="194" height="27" rx="4" fill="#c5a486"/><rect x="366" y="125" width="170" height="74" rx="5" fill="#cfac8b"/><rect x="402" y="135" width="97" height="9" rx="4" fill="#3a5456"/>
    <rect x="425" y="172" width="52" height="15" rx="2"/><rect x="420" y="207" width="63" height="55" rx="18" fill="#9ac4af"/>
    <g fill="#94c6ac"><circle cx="60" cy="303" r="22"/><circle cx="536" cy="306" r="25"/><circle cx="551" cy="287" r="14"/></g></g>
    </svg>`;
}
function roomImage(r){
  const v=r.rooms;
  const pins=Twin.rooms.map(k=>`<button class="pin ${k} ${effective(v[k])?'active':''}" data-act="room:${k}" aria-label="查看${Twin.names[k]}"><span>${effective(v[k])?ico(r.mind.needs[k].mode==='rest'?'moon':'person',16):'<i></i>'}${Twin.names[k]}<em></em>${roomStatus(r,k)}</span><u></u></button>`).join('');
  const air=Twin.rooms.map(k=>v[k].ac!=null?`<div class="air ${k}"><i></i><i></i><i></i></div>`:'').join('');
  return `<div class="model ${ui.flat?'flat':''}" style="--zoom:${ui.zoom};--lx:${v.living.light?0.44+v.living.light*.0056:.46};--sx:${v.study.light?0.52+v.study.light*.0048:0}">
    ${ui.flat?flatPlan(r):`<div class="render"><img src="dim.webp" alt="两室家庭立体模型" draggable="false"><img class="lit living" src="light.webp" alt="" draggable="false"><img class="lit study" src="light.webp" alt="" draggable="false"></div>${air}`}${ui.labels?pins:''}</div>`;
}
function homeMap(r){
  return `<section class="panel middle ${ui.focus?'focus':''}" aria-label="家庭数字孪生">
  <div class="sect-title"><h2>${ico('box',23)}家庭数字孪生 <small class="version">仿真环境</small></h2><div class="row"><div class="segmented">
  <button class="${ui.flat?'':'active'}" data-act="3d">3D</button><button class="${ui.flat?'active':''}" data-act="2d">2D</button></div>
  ${iconBtn('focus',ui.focus?'shrink':'expand',ui.focus?'退出大图':'放大户型')}</div></div>
  <div class="viewport"><div class="model-wrap">${roomImage(r)}</div>
  <div class="map-tools"><div>${iconBtn('labels','tag',ui.labels?'隐藏房间标签':'显示房间标签',ui.labels?'tinted':'')}</div><button class="demo-pair" data-act="evidence">感知证据</button>
  <div>${iconBtn('zoomout','minus','缩小')}${iconBtn('resetzoom','target','还原视图')}${iconBtn('zoomin','plus','放大')}</div></div></div>
  <div class="room-grid">${Twin.rooms.map(k=>roomCard(r,k)).join('')}</div></section>`;
}

const Twin={rooms:['living','study'],names:{living:'客厅',study:'书房'}};
const ui={zoom:1,flat:false,focus:false,labels:true,tab:'assistant',draft:'',entries:[],llm:false,choice:0};
const labels={hypothetical:'假设推演 · 不执行',none:'暂无样本',...modes,ok:'推荐已生成',manual_override:'人工接管中',needs_confirmation:'需要确认',applied:'已执行',infeasible:'无可行方案',no_feasible_plan:'无可行方案',expired:'已过期',cancelled:'已取消',pending:'待确认',scheduled:'计划中',paused:'暂停',completed:'已完成',active:'进行中',unknown:'未知',empty:'无人',simulation:'场景推演',user:'住户说明',confirmation:'住户确认',user_confirmation:'住户确认',present:'有人'};
const text=x=>esc(Object.hasOwn(labels,x)?labels[x]:x);
const occ=x=>x==null?'待确认':x?'有人':'无人';
const rooms=Twin.rooms,names=Twin.names;
const effective=r=>Object.hasOwn(r,'effective')?r.effective:r.occupied;
const roomStatus=(s,k)=>effective(s.rooms[k])?({study:'学习中',rest:'休息中'})[s.mind.needs[k].mode]||'有人':occ(effective(s.rooms[k]));
const device=a=>'灯光 '+fmt(a.light)+'% · 空调'+(a.ac==null?'关闭':' '+fmt(a.ac)+'°C');
const spread=(v)=>v?.length?v.map(x=>esc(x)).join('<br>'):'';
const row=(k,v)=>`<div class="pair"><span>${esc(k)}</span><b>${esc(v)}</b></div>`;
const chip=(act,name,icoName='')=>`<button data-act="${esc(act)}">${icoName?ico(icoName,15):''}${esc(name)}</button>`;
const promptBtn=(s,label=s)=>chip('say:'+s,label);
const confirmRoom=k=>promptBtn('确认'+names[k]+'无人')+promptBtn('确认'+names[k]+'有人');
const longer='书房学习两小时，30分钟后客厅有人休息，60分钟后书房无人';
let data,busy=false,timer,reader,notice,stale=false;
function roomCard(s,k,expanded=false){
 const r=s.rooms[k],title=names[k];
 const line=(i,name,val,on)=>`<button class="device ${on?'on':''}" role="switch" aria-label="${title}${name}" aria-checked="${!!on}" data-act="toggle:${k}:${i}">
  <span class="deviceIcon ${i}">${ico(i,17)}</span><span>${name}</span><b>${val}</b><span class="powerSwitch"></span></button>`;
 const head=expanded?'div':'button';
 return `<div class="room-card"><${head} class="room-title" ${expanded?'':'data-act="room:'+k+'"'}>${ico(k==='living'?'sofa':'book',21)}<b>${title}</b><span class="badge ${effective(r)?'occupied':''}">${roomStatus(s,k)}</span><span class="room-temp">${ico('temp',16)}${fmt(r.temp,1)}°C</span></${head}>
 ${line('light','灯光',r.light?fmt(r.light)+'%':'关闭',r.light)}${line('ac','空调',r.ac!=null?fmt(r.ac)+'°C':'关闭',r.ac!=null)}</div>`;
}
function header(s){
 return `<div class="brand"><img src="brand.svg" alt="" width="37" height="37"><span>HomeTwin <small class="version">V3.2 Full</small></span></div>
 <nav><button data-act="home" class="selected" aria-current="page">${ico('grid',19)}孪生总览</button>${chip('bench','实验对比','chart')}${chip('logs','执行记录','logs')}</nav>
 <div class="top-right"><button class="running ${s.manual?'manual':''}" data-act="${demo.saved?'leave':'clock'}"><i></i>${demo.saved?'退出演示':s.playing?'暂停时间流':s.manual?'人工接管中':'场景时间'}${demo.saved?' · '+(demo.index+1)+'/5':s.minute?' · '+s.minute+' 分':''}</button>${iconBtn('fullscreen','expand','全屏切换','fs')}${iconBtn('reset','restart','新家庭重置')}</div>`;
}
function unresolved(s){
 if(data.status!=='needs_confirmation'&&!s.mind.gaps?.length)return [];
 const gaps=(s.mind.gaps||[]).join(' ');
 const list=rooms.filter(k=>effective(s.rooms[k])==null||gaps.includes(names[k])||gaps.includes(k));
 return list.length?list:rooms.filter(k=>String(data.report).includes(names[k]));
}
function replyText(report){
 const lines=report.split('\n');
 const start=lines.findIndex(l=>l.startsWith('相较')||l.startsWith('考虑累积'));
 if(start<0)return esc(report);
 return esc(lines.slice(0,start).join('\n'))+'<details><summary>计算依据</summary>'+esc(lines.slice(start).join('\n'))+'</details>';
}
function assistant(s){
 const entries=ui.entries.map(({msg,report,time})=>`${msg?`<div class="msg user">${esc(msg)}</div>`:''}<div class="agentName">${orb}HomeTwin <time>${typeof time==='number'?'':time}</time></div><div class="msg ai">${replyText(report)}</div>`).join('');
 const requests=unresolved(s);
 const hints=requests.length?requests.map(confirmRoom).join(''):promptBtn(longer,'两小时分段计划')+promptBtn('书房有点冷');
 return `<section class="panel assistant" aria-label="家庭助手">
 <div class="sect-title"><h2>${ico('spark',23)}家庭助手</h2><button class="agent-mode" data-act="parser" title="当前解析方式 · ${esc(s.parser)}">${ui.llm?'辅助解析':'规则解析'}${ico('right',13)}</button>${iconBtn('logs','history','历史事件')}</div>
 <div class="messages" role="log">${entries}</div>
 ${demo.saved?'<div class="replay-note">五步场景回放<button data-act="leave">返回我的家庭</button></div>':`<div class="assistant-tail"><div class="suggestions">${hints}</div>
 <form id="chat"><textarea aria-label="输入家庭需求" maxlength="500" placeholder="告诉我你的家庭需求…" rows="2">${esc(ui.draft)}</textarea>
 <div class="composer"><button type="button" data-act="prefs">${ico('sliders',16)}住户目标</button><button type="button" data-act="examples">更多示例</button><button type="submit" class="send" title="发送" aria-label="发送">${ico('send',18)}</button></div></form>
 <button class="takeover ${s.manual?'restore':''}" data-act="manual">${ico(s.manual?'sync':'hand',18)}${s.manual?'恢复自动':'我来接管'}</button></div>`}</section>`;
}
const choices=p=>[p?.best,...(p?.alternatives||[]),p?.baseline].filter(x=>x&&Number.isFinite(x.energy));
const title=(p,b)=>b===p.baseline?'保持现状':esc(b.label||'综合推荐');
function chart(b,p){
 const lines=[b,...(p.baseline&&p.baseline!==b?[p.baseline]:[])].filter(x=>x?.curve?.length);
 if(!lines.length)return '';
 const ymax=Math.max(.01,...lines.map(x=>x.energy)),end=Math.max(1,...lines.map(x=>x.curve.at(-1).minute));
 const x=t=>300*t/end;
 const path=o=>'M0 98 '+o.curve.map(r=>'L'+x(r.minute)+' '+(98-95*r.energy/ymax)).join(' ');
 return `<svg viewBox="0 0 300 120" role="img" aria-label="预测累计能耗，单位千瓦时" width="100%">
 <defs><linearGradient id="area" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#08a48c" stop-opacity=".22"/><stop offset="1" stop-color="#08a48c" stop-opacity="0"/></linearGradient></defs>
 ${[3,35,67,98].map(t=>`<path d="M0 ${t}h300" stroke="#dce5e7" stroke-dasharray="4 4"/>`).join('')}
 <path d="${path(lines[0])}V98H0Z" fill="url(#area)"/>
 ${(b.segments||[]).slice(1).map(seg=>`<path d="M${x(seg.start)} 2v96" stroke="#94b7b5" stroke-dasharray="4 4"/>`).join('')}
 ${lines.map((a,i)=>`<path d="${path(a)}" fill="none" stroke="${i?'#d69138':'#009882'}" stroke-width="2.4" ${i?'stroke-dasharray="5 3"':''}/>`).join('')}
 <g font-size="11" fill="#657881"><text y="116">现在</text><text x="150" y="116" text-anchor="middle">${fmt(end/2)} 分</text><text x="300" y="116" text-anchor="end">${fmt(end)} 分</text></g></svg>`;
}
function strainView(b){
 const curve=(b?.curve||[]).filter(z=>z.strain);
 if(!curve.length)return '';
 const marks=curve.filter((z,i)=>!i||i===curve.length-1||i===Math.floor(curve.length/2));
 return `<details><summary>累积不适推演 · 联合损失 ${fmt(b.joint_loss,4)}</summary>
 <p>按各时刻温度和灯光偏差递推，0 至 1 表示预测负荷。数值来自模型，不能代表住户自述。</p>
 ${marks.map(z=>`<div class="segment"><b>+${fmt(z.minute)} 分钟</b>${rooms.map(k=>`<div>${names[k]} · ${fmt(z.temps[k],1)}°C　温度负荷 ${fmt(z.strain[k].thermal,2)}　灯光负荷 ${fmt(z.strain[k].light,2)}</div>`).join('')}</div>`).join('')}</details>`;
}
function schedule(b){
 return (b?.segments||[]).map(z=>`<div class="segment"><b>+${fmt(z.start)}–${fmt(z.end)} 分钟 · ¥${fmt(z.cost,5)}</b>${rooms.map(k=>`<div>${names[k]}${text(z.modes?.[k])}　${device(z.actions[k])}</div>`).join('')}</div>`).join('');
}
const executable=()=>!demo.saved&&!stale&&!busy&&data?.status==='ok'&&data.can_confirm&&!data.state.manual&&!!data.plan?.best&&!!data.plan.id&&data.state.revision!=null;
function insight(s,p){
 const gaps=s.mind.gaps||[],options=choices(p),b=options[ui.choice]||options[0],mx=Math.max(.0001,...options.map(a=>a.energy));
 const bars=options.map((a,i)=>`<button data-act="choice:${i}" aria-pressed="${b===a}" class="bar ${b===a?'chosen':''}"><span>${title(p,a)}</span><i><u style="width:${a.energy/mx*100}%"></u></i><b>${nf(a.energy,3)}</b></button>`).join('');
 const summary=s.manual?'人工接管中':gaps.length?'需要确认当前情况':text(data.status);
 const detail=demo.index===3?"已拒绝恢复，设备设置不变。":esc(gaps[0])||(s.manual?'仅供预览，设备保持手动设置。':data.status==='ok'?'确认后执行首段计划。':data.status==='applied'?'已核对设备回执，点击查看记录。':esc(data.report.split('\n')[0]));
 const delta=p?.baseline&&b&&p.baseline!==b?p.baseline.energy-b.energy:null;
 return `<section class="panel insight" aria-label="决策过程"><div class="sect-title"><h2>${ico('decision',22)}决策过程</h2><button class="more" data-act="plan">查看详情${ico('right',15)}</button></div>
 <div class="right-body"><section class="compare"><h3>心智与环境</h3>
 <button class="mismatch ${!gaps.length&&['ok','applied'].includes(data.status)?'match':''}" data-act="${data.status==='applied'?'logs':'evidence'}">${ico('radar',23)}<span><b>${summary}</b><small>${detail}</small></span>${ico('right',17)}</button></section>
 <section class="strategies"><h3>方案对比<small>未来 ${fmt(s.mind.minutes)} 分 · kWh</small></h3>
 ${bars||`<p class="subtle">${esc(p?.reason||'确认房间状态后，比较能耗与舒适损失。')}</p>`}</section>
 <section class="trajectory"><h3>${b?title(p,b)+' · 累计用电':'住户目标'}<small>余 ¥${fmt(s.mind.budget,4)}</small></h3>
 ${b?`<div class="legend"><span class="energy-key">预测 ¥${fmt(b.cost,4)}</span>${delta!=null?'<span class="comfort-key">保持现状</span>':''}</div>${chart(b,p)}
 <p class="subtle">${delta!=null?'较原状'+(delta>=0?'少用 ':'多用 ')+fmt(Math.abs(delta),4)+' 度 · ':''}${b.loss!=null?'舒适损失 '+fmt(b.loss,4):'仅作参照'}</p>
 ${b.violations?.length?`<div class="delayed">${spread(b.violations)}</div>`:""}${schedule(b)}`:goals(s)}
 </section></div><div class="execute">${demo.saved?'<button data-act="logs">查看演示回执</button>':`<button id="apply" data-act="apply" ${executable()?'':'disabled'}>${ico('check',18)}${data.status==='applied'?'已执行':data.status==='ok'&&!data.can_confirm?'请重新发送需求后确认':'执行推荐首段'}</button>`}</div></section>`;
}


function goals(s){
 const m=s.mind;
 return rooms.map(k=>{
  const n=m.needs[k],i=m.intentions?.[k];
  return `<div class="segment"><b>${names[k]} · ${text(n.mode)} · 住户判断${occ(m.belief?.[k])}</b>
  ${i?`<div>${text(i.status)} · ${(i.start??s.minute)?stamp(i.start??s.minute)+'起':'从开始时'}${i.end==null?'':'，第 '+fmt(i.end)+' 分止'}</div>`:''}
  <div>亮度 ${fmt(n.min_light)}–${fmt(n.max_light)}% · 偏好 ${fmt(n.temp)}°C${n.forbid_ac?' · 不开空调':n.must_ac?' · 必须开空调':''}</div>
  ${s.profile?.[k]!=null?'已记住 '+fmt(s.profile[k])+'°C':''}</div>`;
 }).join('')+future(s);
}
function future(s){
 return (s.future||[]).map(f=>`<div class="segment"><b>+${fmt(f.after)} 分钟 · ${esc(names[f.room])}</b> ${text(f.need?.mode||f.mode)} · ${occ(f.occupied)}</div>`).join('');
}
function sampleImage(v){
 if(!['A171','D186','B176'].includes(v.sample_id))return '';
 return '<img decoding="async" style="height:165px;width:100%;object-fit:contain;display:block;margin:10px auto" src="'+v.sample_id+'.png" alt="RADHOME '+v.sample_id+' 时频图"><small>原图来自 <a href="https://data.mendeley.com/datasets/8dgmsnp9ph/2" target="_blank" rel="noopener">RADHOME v2</a>，Jinjun Liu 等（2025）· <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a></small>';
}
function evidence(s,k){
 const v=s.rooms[k], history=(s.evidence?.[k]||[]).filter(x=>x.minute!=null).slice(-8).reverse();
 const radar=v.source==='none'?'暂无样本':occ(v.occupied)+(v.stale?'（已过期）':'');
 const records=history.map(x=>`<li><b>${stamp(x.minute)} · ${occ(x.occupied)} · ${x.activity==='active'?'活动':text(x.activity)}</b>
   <span>${text(x.source)} ${esc(x.sample_id)} ${esc(x.transition)} ${Number.isFinite(x.confidence)?' · '+fmt(x.confidence*100,1)+'%':''}</span></li>`).join('');
 return `<section class="senseCard">
   <div class="senseHead">${ico(k==='living'?'sofa':'book',20)}${names[k]}<span class="badge ${effective(v)?'occupied':''}">${occ(effective(v))}</span></div>
   <dl><dt>住户判断</dt><dd>${occ(s.mind.belief?.[k])}</dd>
   <dt>雷达观测</dt><dd>${radar}</dd>
   <dt>样本来源</dt><dd>${v.source==='none'?'—':text(v.source||'未知')} ${esc(v.sample_id)}</dd></dl>
   <div class="suggestions">${confirmRoom(k)}</div>
   ${records?`<details><summary>近期记录 · ${history.length} 条</summary><ul>${records}</ul></details>`:''}
 </section>`;
}
function spectra(s,keys){
 return keys.map(k=>{
   const image=sampleImage(s.rooms[k]);
   return image?`<figure class="sensePlot"><figcaption>${names[k]} · 雷达时频图</figcaption>${image}</figure>`:'';
 }).join('');
}
function toolLog(s){
 const receipts=(s.receipts||[]).slice().reverse().map(r=>row(names[r.room]+(r.device==='ac'?'空调':'灯光')+' · '+stamp(r.applied_minute),r.changed?'已调整':'保持不变')).join('');
 const calls=(s.log||[]).slice().reverse().map(r=>row(r.tool,stamp(r.minute)+' · v'+r.revision)).join('');
 return '<details><summary>执行回执 · 最近 '+(s.receipts||[]).length+' 条</summary>'+receipts+'</details><details><summary>MCP 调用记录</summary>'+calls+'</details>';
}
function modal(act){
 const s=data.state,p=data.plan,m=s.mind;
 const views={
  clock:['场景时间',()=>`<p>${stamp(s.minute)} · 每次推进 5 分钟，遇到观测冲突自动暂停。</p><div class="suggestions">${chip('play',s.playing?'暂停时间流':'播放时间流',s.playing?'pause':'play')}${chip('advance','+5 分钟','clock')}</div>`],
  bench:['实验对比',experiments],
  parser:['需求解析',()=>`<p>本轮来源　${esc(s.parser||'尚未发送需求')}</p>
   ${route32(s)}<label class="formrow">Qwen 1.5B 本地辅助理解<input type="checkbox" id="llm" ${data.integration.qwen?'':'disabled'} ${ui.llm?'checked':''}></label><p>${data.integration.qwen?'开启后由本地 Qwen 提取活动候选，约束和执行权限仍由程序检查。':'本机没有安装可选的 Qwen 权重，使用规则解析。'}</p>`],
  logs:['事件记录',()=>route32(s)+`<p>${stamp(s.minute)} · ${esc(s.parser||'尚未解析')}</p>${toolLog(s)}${(s.timeline||[]).slice().reverse().map(v=>`<div class="segment">${esc(String(v).replace(/^0[′’']\s*/,''))}</div>`).join('')||'尚无历史事件。'}`],
  prefs:['住户目标',()=>row('剩余预算','¥'+fmt(m.budget,5))+row('已花费','¥'+fmt(s.spent,5))+row('规划时长',m.minutes+' 分钟')+row('电价',m.tariff+' 元/度')+row('节能权重',fmt(m.energy_weight*100)+'%')+goals(s)+'<div class="suggestions">'+promptBtn('预算改成五毛')+promptBtn('预算改成1.2元')+promptBtn('记住书房温度26度')+'</div>'],
  examples:['点击发送需求',()=>'<div class="suggestions">'+[longer,'书房学习，灯光至少90%，不要开空调','我离开书房了','书房有点冷','记住书房温度26度','预算改成五毛','预算改成1.2元','客厅有人休息，灯光不超过30%','不要恢复自动'].map(t=>promptBtn(t)).join('')+'</div>'],
  evidence:['心智与感知证据',()=>`${m.gaps?.length?'<p class="note">'+spread(m.gaps)+'</p>':''}<div class="senseGrid">${rooms.map(k=>evidence(s,k)).join('')}${spectra(s,rooms)}</div><div class="senseHint">样本按场景时间分配。分类比例不代表有人概率，活动意图由住户确认。</div>`],
  plan:['分段能耗推演',()=>`${data.status==="hypothetical"?"<b>假设分支 · 未保存，禁止执行</b>":""}<p>${esc(p?.reason||data.report)}</p>${future(s)}
   ${choices(p).map(b=>`<div class="block"><h3>${title(p,b)} · ¥${fmt(b.cost,5)}</h3><p>${fmt(b.energy,5)} kWh · 舒适损失 ${fmt(b.loss,5)}</p>${b.violations?.length?`<div class="delayed">${spread(b.violations)}</div>`:''}
    ${schedule(b)}${strainView(b)}</div>`).join('')}<p>预测从当前时刻起算，仅执行综合推荐的首段。保持现状用于比较，可能违反使用要求。</p>`],
  room:['房间控制',()=>roomCard(s,act.split(':')[1],true)+'<details><summary>人员确认与感知记录</summary>'+evidence(s,act.split(':')[1])+spectra(s,[act.split(':')[1]])+'</details>']
 };
 const [headline,body]=views[act.split(':')[0]],dialog=$('#panel');
 dialog.classList.toggle('senseDialog',act==='evidence');
 dialog.classList.toggle('wide32',act==='bench');
 dialog.innerHTML=`<div class="dialog-head"><h2>${headline}</h2>${iconBtn('close','close','关闭')}</div><div class="inner">${body()}</div>`;
 const report=['bench','logs','evidence'].includes(act);
 dialog.classList.toggle('reportPage',report);
 if(report){
  document.querySelectorAll('#top nav button').forEach(b=>{
   b.classList.toggle('selected',b.dataset.act===act);
   if(b.dataset.act===act)b.setAttribute('aria-current','page');
   else b.removeAttribute('aria-current');
  });
  if(!dialog.open)dialog.show();
 }else dialog.showModal();
}
// Keep the dashboard still behind the comparison while state continues updating.
let deferredDraw=false;
$('#panel').addEventListener('close',()=>{
 if($('#panel').open)return;
 if(deferredDraw)draw();
 else if($('#panel').classList.contains('reportPage'))$('#top').innerHTML=header(data.state);
});
function draw(follow=false){
 deferredDraw=$('#panel').matches('.reportPage[open]');
 if(deferredDraw)return;
 const prev=$('.messages'),right=$('.right-body')?.scrollTop||0;
 const atEnd=!prev||prev.scrollHeight-prev.scrollTop-prev.clientHeight<12;
 const s=data.state;
 const focused=document.activeElement?.matches('#chat textarea'),old=$('#chat textarea'),caret=old?.selectionStart;
 $('#top').innerHTML=header(s);
 const v=$('#view');v.dataset.tab=ui.tab;
 v.innerHTML=`<div class="mobile-tabs">${[['assistant','家庭助手'],['middle','孪生户型'],['insight','决策过程']].map(([tab,label])=>`<button class="${ui.tab===tab?'active':''}" data-act="tab:${tab}">${label}</button>`).join('')}</div>`+assistant(s)+homeMap(s)+insight(s,data.plan);
 $('#story').innerHTML=story(s);
 const msgs=$('.messages');msgs.scrollTop=follow||atEnd?msgs.scrollHeight:prev.scrollTop;
 $('.right-body').scrollTop=right;
 if(focused){const ta=$('#chat textarea');ta.focus({preventScroll:true});ta.setSelectionRange(caret,caret)}
}
function toast(msg){const el=$('#toast');el.textContent=msg;el.classList.add('show');clearTimeout(notice);notice=setTimeout(()=>el.classList.remove('show'),4500)}
async function send(event,msg){
 if(busy||demo.saved)return;
 if(event&&!event.reset)event={...event,event_id:crypto.randomUUID()};
 clearTimeout(timer);
 reader?.abort();
 const controller=new AbortController();reader=controller;
 busy=!!event;
 if(busy){document.body.classList.add('busy');}
 try{
  const res=await fetch(event?'/event':'/state',{signal:controller.signal,cache:'no-store',...(event?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(event)}:{})});
  const next=await res.json();if(controller.signal.aborted)return;
  if(!res.ok||!next.state)throw Error(next.error||next.report||'无法获取家庭状态');
  if(!event&&!stale&&data&&next.state.revision===data.state.revision&&!!next.state.playing===!!data.state.playing)return;
  if(!next.integration&&data)next.integration=data.integration;
  data=next;stale=false;busy=false;
  if(event?.reset){ui.entries=[];ui.draft='';ui.tab='assistant';ui.llm=false}
  if(event?.text===ui.draft.trim())ui.draft='';
  if(event)ui.choice=0;
  const report=data.report||labels[data.status];
  if(event?.toggle){
   const item={report:report.split('，')[0]+' · 手动控制',time:'',device:true};
   if(ui.entries.at(-1)?.device)ui.entries.pop();
   ui.entries.push(item);
  }else if(event||!ui.entries.length||data.status==='needs_confirmation'){
   ui.entries.push({msg,report,time:data.state.minute});
  }
  ui.entries=ui.entries.slice(-24);
  if(event&&$('#panel').open&&!$('#panel').classList.contains('reportPage')){
   if(event.toggle)modal('room:'+event.toggle.split(':')[0]);
   else $('#panel').close();
  }
  draw(!!event);
  if(data.status==='needs_confirmation'&&ui.tab!=='assistant')toast('需要住户确认，请打开家庭助手或感知证据。');
 }catch(e){
  if(controller.signal.aborted)return;
  stale=true;toast('更新失败，执行已锁定。'+e.message);
  if(!data)$('#view').innerHTML='<div class="panel inner">未能连接家庭服务。<button class="wide-btn" data-act="retry">重新连接</button></div>';
 }finally{
  if(!controller.signal.aborted){
   reader=null;busy=false;document.body.classList.remove('busy');
   
   if($('#apply'))$('#apply').disabled=!executable();
   if(data?.state.playing||stale)timer=setTimeout(()=>send(),stale?4000:1300);
  }
 }
}
function ask(t){if(t)send({text:t,...(ui.llm?{llm:true}:{})},t)}
document.addEventListener('input',e=>{if(e.target.matches('#chat textarea'))ui.draft=e.target.value;if(e.target.id==='llm'){ui.llm=e.target.checked;$('.agent-mode').innerHTML=(ui.llm?'辅助解析':'规则解析')+ico('right',13)}});
document.addEventListener('submit',e=>{if(e.target.id==='chat'){e.preventDefault();ask(ui.draft.trim())}});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&$('#panel').matches('.reportPage[open]'))return $('#panel').close();
 if(e.key==='Escape'&&ui.focus&&!$('#panel').open){ui.focus=false;draw()}
 if(e.target.matches('#chat textarea')&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();ask(ui.draft.trim())}
});
document.addEventListener('click',e=>{
 const btn=e.target.closest('button[data-act]');if(!btn||busy)return;
 const act=btn.dataset.act,[k,arg]=act.split(':'),s=data?.state;
 if($('#panel').matches('.reportPage[open]')&&!['bench','logs','group','close','fullscreen','say'].includes(k)){
  $('#panel').close();
  if(k==='home')return;
 }
 if(demo.saved&&['parser','reset','say','manual','play','advance','apply'].includes(k))return toast('请先退出演示，再操作当前家庭。');
 if(demo.running&&!['tab','rate','demo','scene','rewind','leave','fullscreen'].includes(k))pauseDemo();
 switch(k){
  case 'toggle':{
   const d=act.split(':')[2],r=s.rooms[arg],label=(r[d]?'关闭':'打开')+names[arg]+(d==='light'?'灯光':'空调');
   if(demo.saved){
    data=structuredClone(data);
    const room=data.state.rooms[arg];
    room[d]=r[d]?(d==='light'?0:null):(d==='light'?80:25);
    data.state.manual=true;
    if($('#panel').open)modal('room:'+arg);
    draw();toast(label+' · 仅预览当前画面');return;
   }
   return send({toggle:arg+':'+d,revision:s.revision},label);
  }
  case 'demo':return demo.running?pauseDemo():showScene(demo.index<0||demo.index===4?0:demo.index,true);
  case 'scene':return showScene(+arg,false);
  case 'leave':return leaveDemo();
  case 'rewind':return showScene(0,true);
  case 'rate':demo.rate=demo.rate===1?2:demo.rate===2?0.5:1;scheduleDemo();$('#story').innerHTML=story(s);return;
  case 'group':{
   if(btn.classList.contains('on'))return;
   const pane=$('#panel .inner'),expanded=pane.querySelector('details').open,scroll=pane.scrollTop;
   ui.group=arg;
   pane.innerHTML=experiments();
   pane.querySelector('details').open=expanded;
   pane.scrollTop=scroll;
   return;
  }
  case 'retry':return send();
  case 'close':$('#panel').close();if($('#panel').classList.contains('reportPage'))return;break;
  case 'fullscreen':(document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()).catch(()=>toast('当前窗口不支持全屏'));return;
  case 'home':ui.tab='middle';ui.focus=false;break;
  case 'tab':ui.tab=arg;break;
  case 'labels':case 'focus':ui[k]=!ui[k];break;
  case '2d':case '3d':ui.flat=k==='2d';break;
  case 'resetzoom':ui.zoom=1;break;
  case 'zoomin':case 'zoomout':ui.zoom=Math.max(.65,Math.min(1.65,ui.zoom+(k==='zoomin' ? .12 : -.12)));break;
  case 'choice':{
   const top=$('.right-body').scrollTop;ui.choice=Number(arg);$('.insight').outerHTML=insight(s,data.plan);$('.right-body').scrollTop=top;return;
  }
  case 'say':$('#panel').close();return ask(act.slice(4));
  case 'manual':return ask(s.manual?'恢复自动':'我来接管');
  case 'play':return send({play:!s.playing},s.playing?'暂停时间流':'播放时间流');
  case 'advance':return send({advance:5},'推进 5 分钟');
  case 'reset':if(confirm('确定重置当前家庭、偏好与对话？'))send({reset:true});return;
  case 'apply':if(executable())send({apply:true,revision:s.revision,plan_id:data.plan.id},'确认执行综合推荐首段');return;
  default:return modal(act);
 }
 draw();
});
send();



function stamp(m){return m?'+'+m+' 分钟':'初始状态'}
