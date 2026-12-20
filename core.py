"""Agent side of ENV-6. No direct actuator or simulated environment code here."""
import copy, json, hashlib, uuid, time
from mind import initial, parse, elapsed, align, record, NAMES
from planner import plan, observe_strain

def snapshot(s,call,init=False):
    h=call('get_home_state',init=init)
    r=h['revision']
    s['env_revision']=r
    s['minute']=h['minute']
    s['spent']=h['data']['total']['cost_yuan']
    s['mind']['tariff']=h['data']['tariff_yuan_per_kwh']
    for k in NAMES:
        d=h['data']['rooms'][k]
        obs=call('get_radar_observation',room=k,expected_revision=r)
        if obs['revision']!=r:raise ValueError('快照已变化，请刷新。')
        o=obs['data']
        if o.get('room')!=k or obs.get('minute')!=h['minute'] or (o.get('observed_minute') is not None and not 0<=o['observed_minute']<=h['minute']):
            raise ValueError('观测时间或房间与家庭快照不符。')
        s['rooms'][k]=dict(o,temp=d['temperature'],light=d['brightness'],ac=d['setpoint'],outdoor=h['data']['outdoor_c'])
        evidence=s['evidence'][k]
        if not evidence or not any(x['source']==o['source'] and x.get('sample_id')==o['sample_id'] and x['minute']==o['observed_minute'] for x in evidence):
            evidence.append(dict(o,minute=o['observed_minute']))
            if o['sample_id']:record(s,NAMES[k]+'样本 '+o['sample_id']+' · '+o['transition'])
        s['evidence'][k]=evidence[-30:]

def suggest(s):
    preview=align(s)
    m=s['mind']
    p=None
    if m['minutes'] and all(r['occupied'] is not None for r in preview['rooms'].values()):
        p=plan(preview)
        if p.get('best'):
            sig=[s['home_id'],s['revision'],s['env_revision'],p['best']['segments'],m['needs'],m['gaps']]
            p['id']=hashlib.sha256(json.dumps(sig,sort_keys=True).encode()).hexdigest()[:28]
    status='manual_override' if s['manual'] else 'needs_confirmation' if m['gaps'] else p['status'] if p else 'needs_confirmation'
    return status,p

def render(s,applied=False):
    status,p=suggest(s)
    m=s['mind']
    lines=[]
    if applied:
        status='applied'
        lines.append('首段已执行，已按指令编号核对设备反馈。')
    if s['manual']:lines.append('人工接管中，仅预览。请明确说“恢复自动控制”才能解除。')
    lines.extend(m['gaps'])
    if p and p['best']:
        b=p['best']
        lines.append(('仅供预览 · ' if status in ['manual_override','needs_confirmation'] else '')+
                     f"未来{m['minutes']}分钟分{p['stages']}段，预计{b['cost']:.4f}元，预算{m['budget']:.4f}元。")
        for k,a in b['actions'].items():
            lines.append(NAMES[k]+'首段灯光%d%%，'%a['light']+('空调关闭' if a['ac'] is None else '空调%d℃'%a['ac']))
        alt=p['alternatives'][0]
        lines.append('相较节能方案，费用差 %+.4f 元，瞬时舒适损失差 %+.4f。'%(b['cost']-alt['cost'],b['loss']-alt['loss']))
        if 'joint_loss' in b:
            lines.append(f"考虑累积不适后的联合损失 {b['joint_loss']:.4f}，属于模型预测。")
        lines.append(p['reason'])
    elif p:lines.append(p['reason'])
    if s.get('remaining'):lines.append('还有%d分钟未推进，请先核实本轮变化。'%s['remaining'])
    if not applied and status=='ok':lines.append('这是预测，确认后只执行首段。')
    return dict(status=status,can_confirm=bool(s.get('_pending')) and s['_pending'].get('r')==s['env_revision'] and s['_pending'].get('revision')==s['revision'],plan=p,state={k:v for k,v in s.items() if k not in ('seen','home_id','_pending')},report='\n'.join(lines))

def execute(s,p,call):
    from workflow32 import execute as full
    pending=s.pop('_pending',{})
    if not pending or pending['actions']!=p['best']['actions']:
        raise ValueError('请重新发送需求并确认 Full 方案。')
    pid=pending['plan_id']
    snap=call('get_home_state',init=False)
    obs={k:call('get_radar_observation',room=k,expected_revision=snap['revision']) for k in NAMES}
    step=full(dict(phase='confirm',state=s,pending=pending,plan_id=pid,
                   utterance='确认执行推荐方案',home_id=s['home_id'],snapshot=snap,**obs))
    count=0
    for k in NAMES:
        a=p['best']['actions'][k]
        for dev in ('light','ac'):
            args=dict(plan_id=pid,command_id=pid+'_'+k+'_'+dev,room=k,expected_revision=s['env_revision'])
            if dev=='light':args['brightness']=a['light']
            else:
                args['power']=a['ac'] is not None
                if args['power']:args['setpoint']=a['ac']
            if (step.get('status')!='awaiting_receipt' or step['tool']!='control_'+dev
                or step['arguments']!=dict(args,home_id=s['home_id'])):
                raise ValueError('Full 串行指令核验失败 '+step['status'])
            response=call(step['tool'],**args)
            rec=response['data']
            expected=a[dev]
            field='brightness' if dev=='light' else 'setpoint'
            if rec.get('device')!=dev or any(rec.get(x)!=args[x] for x in ('room','command_id','plan_id')) or response['revision']!=s['env_revision']+1 or rec['after'][field]!=expected or rec['real_device_calls']!=0:
                raise ValueError('写入回执与计划不符，已停止。')
            s['env_revision']=response['revision']
            verify=call('get_execution_feedback',command_id=args['command_id'])
            if verify['data']['receipt']!=rec or verify['revision']!=s['env_revision'] or verify['data']['current']['device']!=rec['after']:
                raise ValueError('设备反馈不一致，已停止。')
            step=full(dict(phase='receipt',context=step['context'],write=response,feedback=verify))
            count+=1
            if step.get('verified_count')!=count:raise ValueError('Full 回执未通过')
            s['receipts']=(s['receipts']+[rec])[-12:]
    if step['status']!='committed' or step['env_revision']!=s['env_revision']:
        raise ValueError('Full 提交未通过')
    for field in ('deadline','switch_remaining'):
        s[field]=step['state'][field]
    s['full_commit']='committed'
    record(s,'已核对两房间灯光与空调的4条执行回执。')

def handle(s,e,call):
    if not s.get('home_id'):raise ValueError('家庭缺失')
    if not s['rooms']:snapshot(s,call,True)
    if not e:return render(s)
    if set(e)-{'text','advance','toggle','apply','plan_id','revision','event_id','play','llm'}:raise ValueError('不支持的事件字段')
    if sum(k in e for k in ['text','advance','toggle','apply','play'])!=1:raise ValueError('每次只能提交一类操作')
    if 'revision' in e and e['revision']!=s['revision']:raise ValueError('家庭版本已更新，请刷新确认。')
    applied=False
    if 'text' in e:
        t=e['text']
        if not isinstance(t,str) or not 0<len(t)<=500:raise ValueError('请输入1至500字')
        original=copy.deepcopy(s)
        before=copy.deepcopy(s['mind']['needs'])
        model=None
        s['parser']='本地规则'
        if e.get('llm') is True:
            from llm.adapter import extract
            model=extract(t)
            s['parser']='本地 Qwen2.5 语义候选＋约束校验'
        from workflow32 import preview
        s.pop("_pending",None)
        check=preview(s,call,t,model)
        s['workflow_status']=check['status']
        branch=parse(s,t,model)
        if branch is not None:
            if check['status']!='hypothetical' or check.get('pending'):raise ValueError('假设分支校验异常')
            s.update(original)
            for k,n in branch['mind']['needs'].items():
                if any(n[x]!=before[k][x] for x in ['mode','temp']):branch.get('deadline',{}).pop(k,None)
            out=render(branch)
            if out['plan']:out['plan'].pop('id',None)
            out.update(status='hypothetical',state={k:v for k,v in s.items() if k not in ('seen','home_id','_pending')},
                       report='假设推演 · 未修改家庭状态，不能执行。\n'+out['report'].replace('这是预测，确认后只执行首段。',''))
            return out
        for k,n in s['mind']['needs'].items():
            if any(n[x]!=before[k][x] for x in ['mode','temp']):s.get('deadline',{}).pop(k,None)
        record(s,t)
    elif 'toggle' in e:
        key=e['toggle']
        if key not in [k+':'+d for k in NAMES for d in ('light','ac')] or e.get('revision')!=s['revision']:
            raise ValueError('请刷新房间状态')
        k,d=key.split(':')
        old=s['rooms'][k][d]
        memory=s.setdefault('last_on',{})
        if old:memory[key]=old
        value=(0 if d=='light' else None) if old else memory.get(key,80 if d=='light' else 25)
        args={'brightness':value} if d=='light' else ({'power':True,'setpoint':value} if value else {'power':False})
        cid='manual_'+str(s['revision'])
        rec=call('control_'+d,room=k,expected_revision=s['env_revision'],command_id=cid,plan_id=cid,**args)['data']
        fb=call('get_execution_feedback',command_id=cid)['data']
        snapshot(s,call)
        if fb['receipt']!=rec or rec['command_id']!=cid or rec['room']!=k or rec['device']!=d or s['rooms'][k][d]!=value:
            raise ValueError('设备反馈不一致')
        s.pop('_pending',None)
        s.pop('full_commit',None)
        s.update(manual=True,playing=False,notice='',receipts=[rec],feedback=fb,switch_remaining=0)
        message=NAMES[k]+('灯光' if d=='light' else '空调')+('已开启' if value else '已关闭')
        record(s,message)
    elif 'play' in e:
        if type(e['play']) is not bool:raise ValueError('播放标识无效')
        s['playing']=e['play']
    elif 'apply' in e:
        status,p=suggest(s)
        if e['apply'] is not True or e.get('revision')!=s['revision'] or status!='ok' or not p or p.get('id')!=e.get('plan_id'):
            raise ValueError('计划已变化、未确认或暂停中，未执行。')
        if time.time()-s.get('updated',0)>300:raise ValueError('方案超过5分钟，请重新规划。')
        snapshot(s,call)
        status,current=suggest(s)
        if status!='ok' or p['id']!=current['id']:raise ValueError('感知或设备已变化，需重新确认。')
        execute(s,current,call)
        snapshot(s,call)
        applied=True
    else:
        dt=e['advance']
        if type(dt)!=int or not 1<=dt<=240:raise ValueError('推进时长为1至240分钟')
        if not s['mind']['minutes']:raise ValueError('请指定新的规划时长')
        limits=[dt,s['mind']['minutes']]+[x['after'] for x in s['future']]
        for k,r in s['rooms'].items():
            obs=s['mind']['confirmations'].get(k,{}).get('minute',r['observed_minute'])
            if obs is not None and obs+11>s['minute']:limits.append(obs+11-s['minute'])
        if s.get('switch_remaining'):limits.append(s['switch_remaining'])
        projection=align(s)
        old_rooms=projection['rooms']
        old=s['spent']
        response=call('advance_environment',minutes=min(limits),expected_revision=s['env_revision'],command_id='tick_'+str(s['revision']))
        data=response['data']
        snapshot(s,call)
        if response['revision']!=s['env_revision']:raise ValueError('环境已更新，请重新读取。')
        spent=s['spent']-old
        if data['command_id']!='tick_'+str(s['revision']) or not 0<data['elapsed']<=min(limits) or s['minute']!=projection['minute']+data['elapsed']:
            raise ValueError('时间回执错误，停止推进。')
        s['remaining']=dt-data['elapsed']
        s['deadline']={k:max(0,v-data['elapsed']) for k,v in s.get('deadline',{}).items() if v is not None}
        for ev in s['future']:
            if ev['after']<=data['elapsed']:s['deadline'].pop(ev['room'],None)
        s['mind']['strain']=observe_strain(projection['mind'],old_rooms,data['elapsed'])
        if s.get('switch_remaining'):
            s['switch_remaining']=max(0,s['switch_remaining']-data['elapsed'])
            if not s['switch_remaining']:
                s['playing']=False
                record(s,'首段结束，已暂停，请核对新方案。')
        elapsed(s,data['elapsed'],spent)
        record(s,'推进%d分钟，本段估算费用%.4f元。'%(data['elapsed'],spent))
        if s['receipts']:
            s['feedback']=call('get_execution_feedback',command_id=s['receipts'][-1]['command_id'])['data']
    s['revision']+=1
    s['updated']=time.time()
    result=render(s,applied)
    if 'toggle' in e:result['report']=message+'，已切换为手动控制。'
    if 'text' in e:
        if result['status']!=check['status']:
            raise ValueError('V31_Full 与本地状态不一致，已回滚')
        if result['status']=='ok':
            pending=check['pending']
            s['_pending']=pending
            if pending['home_id']!=s['home_id'] or pending['r']!=s['env_revision'] or pending['actions']!=result['plan']['best']['actions'] or check['plan']['best']['segments']!=result['plan']['best']['segments']:
                raise ValueError('V31_Full 方案与本地复算不一致，已回滚')
            result['plan']['best'].update(check['plan']['best'])
            result['can_confirm']=True
    if result['status'] not in ('ok','applied'):
        s['playing']=False
        result['state']['playing']=False
    return result
