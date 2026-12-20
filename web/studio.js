function experiments(){
 const group=ui.group||'动态',g=metrics.filter(x=>x.group===group),old=g[2],now=g[3];
 const diff=(key)=>nf(100*(now[key]/old[key]-1),1)+'%';
 return `<div class="switch32">${['动态','固定'].map(k=>`<button class="${group===k?'on':''}" data-act="group:${k}">${k}场景 · 72 组</button>`).join('')}</div>
 <section class="hero32"><div><strong>${now.passed} / 72</strong>全程合规</div><div><strong>${diff('loss')}</strong>舒适损失变化</div><div><strong>${diff('energy')}</strong>预计用电变化</div></section>
 <h3>同一小时内的方案比较</h3>
 <div class="grid32"><span>方法</span><span>全程合规</span><span>度电</span><span>费用 / 元</span><span>舒适损失</span></div>
 ${g.map(x=>`<div class="grid32 ${x===now?'ours32':''}"><b>${x.name}</b><span><b>${x.passed}</b><i><u style="width:${100*x.passed/72}%"></u></i></span><span>${nf(x.energy,3)}</span><span>${nf(x.cost,3)}</span><span>${nf(x.loss,3)}</span></div>`).join('')}
 <p>变化量以 V2.1 为基准。V3.2 采用 V3.1 分段规划器。${group==='动态'?'日程在第 17、36、49 分钟变化。V2.1 逐段重算，V3.2 预先读取完整日程。':'房间用途保持不变，V3.2 允许自主调整一次。'}</p>
 <details><summary>实验条件与统计范围</summary><p>两种初温、三档预算、三组设备初态、四组活动。日常亮度至少 60%，无人关灯。有人时按 15 分钟与最早可达时间较晚者检查目标 ±1°C。全程符合设备、温度和预算要求才算合规。无解时沿用原状。舒适损失越低越好。用电量由设备功率模型估算。</p></details>
 <a class="csv32" href="paired.csv" download="HomeTwin-V32.csv">下载 576 条实验明细 ↓</a>`;
}
function route32(s){
 return `<section class="route32"><b>AgentArts V31_Full · 本地运行</b>
 <p>${s.workflow_status?'最近一次正式需求 · '+esc(text(s.workflow_status)):'等待正式需求'}${s.full_commit==='committed'?' · 最近执行回执已核验':''}</p>
 ${data.integration.nodes.map((n,i)=>`<div><span>0${i+1}</span>${esc(n)}</div>`).join('')}
 <p>计划由本地规划器复算，人工确认后执行首段。MCP 通过本机 Streamable HTTP 连接数字孪生环境。</p></section>`;
}
