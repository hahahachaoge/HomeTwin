// Only read recorded responses here. Playback never posts a household event.
const demo={index:-1,rate:1,running:false,clock:null,frames:null,saved:null};
const chapters=[['book','书房学习'],['moon','短暂休息'],['hand','人工接管'],['pause','保持暂停'],['sync','明确恢复']];
function story(s){
 const label=demo.running?'暂停演示':demo.index===4?'重播演示':demo.index<0?'播放演示':'继续演示';
 const steps=chapters.map(([icon,name],i)=>`<button class="step ${i===demo.index?'here':i<demo.index?'past':''}" data-act="scene:${i}" aria-pressed="${i===demo.index}"><span>${ico(icon,18)}</span><b>${name}</b></button>`).join('<i class="connector"></i>');
 return `<button class="play" data-act="demo" aria-label="${label}">${ico(demo.running?'pause':'play',16)}<span>${label}</span></button>
 <div class="steps">${steps}</div><div class="pace"><button data-act="rate" title="演示倍速">${demo.rate}×</button>${iconBtn('rewind','restart','从头演示')}${demo.saved?'<button data-act="leave">退出</button>':''}</div>`;
}
function scheduleDemo(){
 clearTimeout(demo.clock);
 if(demo.running)demo.clock=setTimeout(()=>showScene(demo.index+1,true),5500/demo.rate);
}
function pauseDemo(){
 demo.running=false;clearTimeout(demo.clock);
 $('#story').innerHTML=story(data.state);
}
async function showScene(i,run){
 if(data.state.playing)return toast('请先暂停场景时间，再播放演示。');
 if(!demo.frames){
  busy=true;
  try{
   const res=await fetch('replay.json');
   if(!res.ok)throw Error();
   demo.frames=await res.json();
  }catch{toast('未能加载演示数据');return}finally{busy=false}
 }
 if(!demo.saved){
  clearTimeout(timer);reader?.abort();
  demo.saved={data,ui:{...ui},scroll:$('.messages').scrollTop,right:$('.right-body').scrollTop};
  ui.draft='';ui.focus=false;ui.llm=false;
 }
 demo.index=i;demo.running=run&&i<4;
 data=demo.frames[i].result;ui.choice=0;
 ui.entries=demo.frames.slice(0,i+1).map(({msg,result},j)=>{
  const r=result.state.rooms.study;
  const report=j<2?'已调整书房，灯光 '+r.light+'%，空调 '+r.ac+'℃。':[
   '已交给你控制，自动调节暂停。','收到，继续保持暂停，设备设置不变。','已恢复自动控制。新方案等待确认，尚未执行。'][j-2];
  return {msg,report,time:'演示 '+(j+1)+'/5'};
 });
 draw(true);scheduleDemo();
}
function leaveDemo(){
 if(!demo.saved)return;
 pauseDemo();
 const saved=demo.saved;
 data=saved.data;Object.assign(ui,saved.ui);demo.saved=null;demo.index=-1;
 draw();$('.messages').scrollTop=saved.scroll;$('.right-body').scrollTop=saved.right;
 if(stale)send();
}
