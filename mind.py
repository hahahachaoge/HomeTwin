"""Transactional updates. Resident constraints, model suggestions and evidence are separate."""
import re,copy
NAMES={'living':'客厅','study':'书房'}
MODES={'study':(25,80,100,85),'normal':(26,60,100,60),'rest':(26,0,30,10),'unused':(26,0,0,0)}
def need(mode,temp=None):
    t,lo,hi,ideal=MODES[mode]
    return dict(mode=mode,temp=temp or t,min_light=lo,max_light=hi,preferred_light=ideal,must_ac=mode=='study',forbid_ac=False)
def initial():
    m=dict(budget=1.2,minutes=60,tariff=.6,energy_weight=.5,band=1,focus='study',
           needs=dict(living=need('unused'),study=need('study')),belief=dict(living=False,study=True),
           gaps=[],intentions={},feedback=[],pending={},confirmations={},locks={k:{} for k in NAMES})
    for k,n in m['needs'].items():
        m['intentions'][k]=dict(mode=n['mode'],start=0,end=60,status='active')
    return dict(mind=m,rooms={},minute=0,manual=False,profile={},future=[],revision=0,spent=0,playing=False,
                timeline=[],evidence={k:[] for k in NAMES},parser='本地规则',seen=[],notice='',log=[],receipts=[])
def record(s,msg):
    s['timeline']=(s['timeline']+[f"{s['minute']}′ {msg}"])[-24:]
def key_for(t,k):
    return next((r for r,n in NAMES.items() if n in t),k)
def intent(s,k,n,status='active'):
    m=s['mind']
    m['needs'][k]=n
    end=min([x['after'] for x in s['future'] if x['room']==k]+[m['minutes']])
    m['intentions'][k]=dict(mode=n['mode'],start=s['minute'],end=s['minute']+end,status=status)
def activity(t):
    if re.search('无人|没人|没有人|闲置|暂时不用|暂不使用|暂时不需要使用|空房',t):return 'unused'
    if re.search('小睡|午休|眯一会|休息|打盹|睡觉|小憩|午睡|睡一会',t):return 'rest'
    if re.search('学习|读书|写作业|看书|办公|复习',t):return 'study'
    if re.search('日常|看电视|会客|用餐|看电影|回来了',t):return 'normal'
def governed(s,k,mode):
    n=need(mode,s['profile'].get(k))
    n.update(s['mind'].get('locks',{}).get(k,{}))
    return n
def modify(n,t,locks=None):
    if locks is None:locks={}
    if re.search('取消.*(?:照明|亮度|灯光).*(?:限制|下限)|不再要求.*亮度',t):
        n['min_light']=0
        locks.pop('min_light',None)
    if re.search('取消.*(?:照明|亮度|灯光).*(?:限制|上限)',t):
        n['max_light']=MODES[n['mode']][2]
        locks.pop('max_light',None)
    for op,value in re.findall(r'(不超过|最多|至少|不低于|调到|设为)?(\d+)[%％]',t):
        v=int(value)
        if not 0<=v<=100:raise ValueError('亮度范围为0–100%')
        scoped=bool(re.search('始终|无论|一直|永久|任何时候|全程',t))
        for key in (['min_light'] if op not in ('最多','不超过') else [])+(['max_light'] if op in ('最多','不超过','调到','设为') else []):
            n[key]=v
            if scoped or key in locks:locks[key]=v
    negative=r'(?:不允许|不可以|不许|不准|不能|不得|不要|别|禁止|不想|无需|不用|不希望|不可|不让|不再|严禁|请勿|切勿|勿)'
    if re.fullmatch(r'(?:我|请|现在|客厅|书房|的|明确|决定|要|想|可以)*(?:不强制开空调|取消空调限制|取消禁止开空调|空调不限|解除空调限制|允许开空调|取消空调禁令|解除空调禁令)',t):
        n.update(must_ac=False,forbid_ac=False)
        locks.pop('must_ac',None)
        locks.pop('forbid_ac',None)
    elif re.search(negative+r'.{0,7}(?:开|启).{0,3}(?:空调|冷气|制冷)|(?:空调|冷气|制冷).{0,4}'+negative+r'.{0,4}(?:开|启)|'+negative+r'.{0,7}(?:空调|冷气|制冷).{0,3}(?:开|启)',t):
        n.update(must_ac=False,forbid_ac=True)
        locks.update(must_ac=False,forbid_ac=True)
    elif re.search(negative+r'.{0,6}(?:关|停).{0,3}(?:空调|冷气|制冷)|(?:空调|冷气|制冷).{0,4}'+negative+r'.{0,4}(?:关|停)',t):
        n.update(must_ac=True,forbid_ac=False)
        locks.update(must_ac=True,forbid_ac=False)
    elif re.search('(?:别|不要|不许|不能)关.{0,2}空调|空调.{0,3}(?:不要关|别关)',t):
        n.update(must_ac=True,forbid_ac=False)
        locks.update(must_ac=True,forbid_ac=False)
    elif re.search('(?:不要|别|禁止|不许|不用|不准|不能|关掉|关|关闭|不开).{0,3}空调|空调.{0,3}(?:不要开|禁止|关掉|关闭|不开|别开)',t):
        n.update(must_ac=False,forbid_ac=True)
        locks.update(must_ac=False,forbid_ac=True)
    elif re.search('开空调|空调.{0,4}开|保持空调',t):
        n.update(must_ac=True,forbid_ac=False)
        locks.update(must_ac=True,forbid_ac=False)
    temp=re.search(r'(\d{1,3})(?:度|℃)',t)
    if temp:
        if not 22<=int(temp[1])<=30:raise ValueError('温度范围为22–30℃')
        n['temp']=int(temp[1])
def parse(s,text,model=None):
    """Hypotheticals return a detached branch. Never persist branch or issue a ticket."""
    if model is not None and not isinstance(model,dict):raise ValueError('模型候选必须是对象')
    branch=copy.deepcopy(s)
    t=re.sub(r'\s','',text).strip('。！!')
    hypothetical=bool(re.search(r'如果|假如|假设|要是|倘若|模拟一下|试算|会怎样|怎么样|会怎么|会如何|会发生|会不会|的话|有何影响|行不行|够不够|[?？]|[吗呢]$|是否|能否|可不可以|能不能',t))
    if model and model.get('hypothetical') is True:hypothetical=True
    if re.search('恢复自动|退出手动|结束人工接管|暂停自动|我来接管|人工接管|手动模式',t):
        if hypothetical:
            s['notice']='仅询问，控制权保持不变。'
            return
        model=None
    if '确认' in t and not re.fullmatch(r'(?:我|现在|我现在)?确认(?:客厅|书房)(?:有人|无人|没人|没有人|日常|休息|学习|有人休息|有人学习)',t) and not re.fullmatch('确认(?:恢复自动(?:控制|调节)?|结束人工接管|退出手动模式)',t):
        s['notice']='未收到明确确认，保留原有观测和计划。请单独说“确认客厅有人”等完整指令。'
        return
    neg=r'(?:不允许|不可以|不许|不准|不能|不得|不要|别|禁止|不想|无需|不用|不希望|不可|不让|不再|严禁|请勿|切勿|勿|不打算|没说|没有要求|不愿|拒绝|不能再|不必|并不|不是|不想要|不(?=取消|解除|改|切换|学习|休息|睡觉|启用|恢复|接管))'
    # Reject a negated state transition before matching any positive verb or model hint.
    if re.search(neg+r'[^，,。；;]{0,14}(?:取消|解除|放开|撤销|移除|清除|忘记|放宽|解锁|切换|改成|改为|换成|转为|调到|变成|设成|设为|休息|学习|午休|小睡|睡觉|看电视|日常|闲置|接管|退出手动|暂停自动|恢复自动|手动模式|停用自动|停止自动)',t):
        s['notice']='已保留原有安排和限制。若需要变更，请单独说明新要求。'
        return
    _update(branch,t,model)
    if hypothetical:
        branch['notice']='仅做假设推演，不会更新真实需求或执行设备动作。'
        return branch
    s.update(branch)

def _candidate(s,present,model):
    """Accept only grounded, missing parameters. Disputed or inferred values block execution."""
    m=s['mind']
    changed=False
    if not isinstance(model.get('rooms',{}),dict):raise ValueError('模型房间格式错误')
    for k,val in model.get('rooms',{}).items():
        if k not in NAMES or not isinstance(val,dict):raise ValueError('模型房间格式错误')
        if NAMES[k] not in present:continue
        phrase=re.search(NAMES[k]+r'(?:(?!客厅|书房).)*',present)[0]
        n=m['needs'][k]
        locks=m['locks'][k]
        fields=[]
        for key,low,high in [('min_light',0,100),('max_light',0,100),('temp',22,30)]:
            if key not in val:continue
            v=val[key]
            if not isinstance(v,int) or isinstance(v,bool) or not low<=v<=high:raise ValueError('模型设备参数超界')
            if key in locks or n[key]==v or not re.search(r'(?<![\d.])'+str(v)+r'(?![\d.])',phrase):continue
            if key=='temp' and (re.search('度|℃',phrase) or not re.search('温度|空调|室温',phrase)):continue
            if key!='temp' and (re.search('[%％]',phrase) or not re.search('灯|光|亮度|照明',phrase)):continue
            n[key]=v
            fields.append({'min_light':'最低亮度','max_light':'最高亮度','temp':'目标温度'}[key]+str(v))
        ac=val.get('ac')
        if ac in ('on','off') and 'must_ac' not in locks and re.search('冷气|制冷|空调',phrase):
            n.update(must_ac=ac=='on',forbid_ac=ac=='off')
            fields.append('开空调' if ac=='on' else '禁开空调')
        if fields:
            changed=True
            m['pending'][k]='模型推断'+ '、'.join(fields)+'，请核对用途、占用和参数后确认。'
    for key,pattern,topic,low,high in [('budget','元','预算|电费|块钱',0,10000),('minutes','分钟|小时','时长|分(?!钟)',1,240)]:
        if key not in model or re.search(pattern,present) or not re.search(topic,present):continue
        v=model[key]
        if isinstance(v,bool) or not isinstance(v,(int,float) if key=='budget' else int) or not low<=v<=high:raise ValueError('模型时间或金额超界')
        if not re.search(r'(?<![\d.])'+re.escape(str(v))+r'(?![\d.])',present):continue
        m[key]=v
        m['pending'][m['focus']]='模型推断'+('预算' if key=='budget' else '规划分钟数')+str(v)+'，请核对后确认。'
        changed=True
    weight=model.get('energy_weight')
    if isinstance(weight,(float,int)) and not isinstance(weight,bool) and 0<=weight<=1 and re.search('偏向|优先考虑|优先保障',present) and not re.search('节能|省电|舒适优先|平衡',present):
        m['energy_weight']=weight
        m['pending'][m['focus']]='模型推断节能权重'+str(weight)+'，请核对后确认。'
        changed=True
    return changed

def _update(s,text,model=None):
    m=s['mind']
    locks=m.setdefault('locks',{k:{} for k in NAMES})
    t=re.sub(r'\s','',text).strip('。！!').replace('五毛','0.5元')
    for old,new in [('一个半小时','90分钟'),('两个小时','2小时'),('两小时','2小时'),('一个小时','1小时'),('一小时','1小时'),('半小时','30分钟'),('一个半小时','90分钟')]:
        t=t.replace(old,new)
    if re.fullmatch(r'(?:请|确认|现在|明确)*(?:恢复自动(?:控制|调节)?|结束人工接管|退出手动模式)',t):
        s['manual']=False
        s['notice']=''
        return
    if re.search('恢复自动|退出手动|结束人工接管',t):
        s['notice']='保持当前控制权。如需解除接管，请单独说“恢复自动控制”。'
        return
    if re.search('人工接管|我来接管|暂停自动|保持暂停|我自己控制|手动模式|停止自动',t):
        s['manual']=True
        s['playing']=False
        return
    s['notice']=''
    if model:
        if not isinstance(model.get('rooms',{}),dict) or any(not isinstance(v,dict) for v in model.get('rooms',{}).values()):raise ValueError('模型房间格式错误')
        if not isinstance(model.get('future',[]),list) or any(not isinstance(v,dict) for v in model.get('future',[])):raise ValueError('模型计划格式错误')
    known=False
    if '取消后续' in t or '取消未来' in t:
        s['future']=[]
        known=True
    for token,w in [('节能',.8),('省电',.8),('舒适优先',.2),('平衡',.5)]:
        if token in t:m['energy_weight']=w;known=True
    price=re.search(r'(-?\d+(?:\.\d+)?)元',t)
    if price:
        if not 0<=float(price[1])<=10000:raise ValueError('预算应为0至10000元')
        m['budget']=float(price[1]);known=True
    # Anchor each scheduled clause to its own room. Time offsets are not durations.
    parts=re.split(r'(?<![\d.])(?=\d+(?:分钟|小时)后)',t)
    present=parts[0]
    duration=re.search(r'(\d+)(小时|分钟)',present)
    if duration:
        v=int(duration[1])*(60 if duration[2]=='小时' else 1)
        if not 1<=v<=240:raise ValueError('规划窗口为1至240分钟')
        if m['minutes']==0:
            for target in NAMES:intent(s,target,m['needs'][target])
        m['minutes']=v;known=True
    k=m['focus']
    for piece in re.split(r'[，,。；;、]',present):
        if not piece:continue
        chunks=re.split(r'(?<=.)(?=客厅|书房)',piece) if all(x in piece for x in NAMES.values()) else [piece]
        for phrase in chunks:
            k=key_for(phrase,k)
            r=s['rooms'][k]
            old=m['needs'][k]
            n=copy.deepcopy(old)
            if re.search('离开|走出|离开了|学习结束|不学了|结束学习',phrase):
                intent(s,k,governed(s,k,'unused'),'cancelled')
                m['belief'][k]=None
                m['pending'][k]='任务已结束，请确认是否还有其他人在场。'
                m['confirmations'].pop(k,None)
                known=True
                continue
            cancel=bool(re.search('取消.*(?:学习|照明|亮度|灯光)|不再要求',phrase))
            mode=None if cancel else activity(phrase)
            if '有人' in phrase and not mode:mode='normal' if old['mode']=='unused' else old['mode']
            if not mode and model and NAMES[k] in phrase and not cancel:
                hint=model.get('rooms',{}).get(k,{}).get('mode')
                if hint in ('normal','study','rest'):
                    mode=hint
                    m['pending'][k]='模型建议用途变更，请确认房间是否有人及用途。'
            if mode:
                known=True
                if mode!=old['mode']:
                    n=governed(s,k,mode)
                    if re.search('其他.{0,4}(不变|保持)|沿用.{0,5}限制',t):
                        for key in ('min_light','max_light','temp'):
                            if old[key]!=need(old['mode'])[key]:n[key]=old[key]
                m['belief'][k]=mode!='unused'
                if '确认' in phrase and re.search('有人|没人|无人|没有人|日常|休息|学习',phrase):
                    occ=mode!='unused'
                    m['confirmations'][k]=dict(minute=s['minute'],occupied=occ,sample=r.get('sample_id'))
                    m['pending'].pop(k,None)
                    s['evidence'][k].append(dict(source='user_confirmation',minute=s['minute'],occupied=occ,activity=mode,sample_id=None,confidence=None))
                intent(s,k,n)
            old_lock=locks[k].get('forbid_ac')
            modify(n,phrase,locks[k])
            if old_lock is True and n['must_ac']:
                raise ValueError(NAMES[k]+'有禁开空调限制，请先明确说“'+NAMES[k]+'取消空调限制”。')
            if '有点冷' in phrase or '太冷' in phrase or '有点热' in phrase or '太热' in phrase:
                sign=1 if '冷' in phrase else -1
                prior=n['temp']
                # Direction comes from the resident. Deviation and repeated evidence
                # only scale the adjustment; they never alter a device prohibition.
                previous=next((x for x in reversed(m['feedback']) if x['room']==k),None)
                repeat=bool(previous and previous.get('direction')==sign and 0<s['minute']-previous['minute']<=30)
                exposure=max(0.,sign*(prior-r['temp']))
                delta=min(1.5,.5+.2*exposure+.25*repeat)
                n['temp']=round(max(22,min(30,prior+sign*delta)),1)
                m['feedback']=(m['feedback']+[dict(room=k,minute=s['minute'],prior=prior,ambient=r['temp'],target=n['temp'],direction=sign,repeat=repeat,source='resident')])[-12:]
                record(s,f"{NAMES[k]}体感反馈，目标由{prior}℃调为{n['temp']}℃")
                known=True
            if '记住' in t and re.search(r'\d+(度|℃)',phrase) and not re.search('不要记住|别记住',t):
                s['profile'][k]=n['temp'];known=True
            if '忘记' in phrase:
                s['profile'].pop(k,None);n['temp']=MODES[n['mode']][0];known=True
            if n!=old or cancel or re.search('空调|[%％]',phrase):known=True
            m['needs'][k]=n
    m['focus']=k
    for piece in parts[1:]:
        match=re.match(r'(\d+)(分钟|小时)后(.*)',piece)
        after=int(match[1])*(60 if match[2]=='小时' else 1)
        phrases=re.findall(r'(?:客厅|书房)(?:(?!客厅|书房).)*',match[3])
        if not phrases or not 0<after<m['minutes']:raise ValueError('未来安排需明确时间、房间和用途，且在规划时段内。')
        for phrase in phrases:
            room=key_for(phrase,None)
            mode=activity(phrase) or ('normal' if '有人' in phrase else None)
            if not mode and model:
                candidate=next((x for x in model.get('future',[]) if x.get('room')==room and x.get('after')==after),{})
                mode=candidate.get('mode')
                if mode in ('study','rest','normal'):m['pending'][room]='模型补充了未来活动，请核对后确认用途。'
                else:mode=None
            if not mode:raise ValueError('请明确未来每个房间的用途。')
            n=governed(s,room,mode)
            modify(n,phrase)
            if any(n[key]!=v for key,v in locks[room].items()):raise ValueError('未来要求与已保存的设备限制冲突，请先明确解除限制。')
            s['future']=[x for x in s['future'] if (x['room'],x['after'])!=(room,after)]
            s['future'].append(dict(after=after,room=room,need=n,occupied=mode!='unused'))
            known=True
    if model and '确认' not in t:
        known=_candidate(s,present,model) or known
    for event in s['future']:
        event['need'].update(locks[event['room']])
    s['future'].sort(key=lambda x:x['after'])
    if len(set(x['after'] for x in s['future']))>4:raise ValueError('最多四个未来变更时刻。')
    for k,i in m['intentions'].items():
        i['end']=s['minute']+min([x['after'] for x in s['future'] if x['room']==k]+[m['minutes']])
    if not known and not re.search('方案|建议|重新规划|状态|为什么',t):s['notice']='无法可靠理解，请说明房间、用途和设备要求。'
def elapsed(s,dt,delta):
    m=s['mind']
    m['minutes']=max(0,m['minutes']-dt)
    m['budget']=round(m['budget']-delta,8)
    for x in s['future']:x['after']-=dt
    due=[x for x in s['future'] if x['after']<=0]
    s['future']=[x for x in s['future'] if x['after']>0]
    for event in due:
        k=event['room']
        intent(s,k,event['need'])
        m['belief'][k]=event['occupied']
        m['pending'][k]='计划切换时间已到，请确认当前人员情况。'
        m['confirmations'].pop(k,None)
    if m['minutes']==0:
        for i in m['intentions'].values():i['status']='expired'
def align(s):
    m=s['mind']
    preview=copy.deepcopy(s)
    gaps=[]
    for k,r in s['rooms'].items():
        name=NAMES[k]
        q=m['confirmations'].get(k)
        valid=q and q['sample']==r.get('sample_id') and s['minute']-q['minute']<=10
        evidence=q['occupied'] if valid else (None if r['stale'] else r['occupied'])
        p=preview['rooms'][k]
        p['occupied']=evidence
        if k in m['pending']:
            gaps.append(name+m['pending'][k])
            if m['intentions'][k]['status']=='cancelled':p['occupied']=None
        elif evidence is None:gaps.append(name+'观测未知或已过期，请确认'+name+'有人或无人。')
        elif evidence!=m['belief'][k] or evidence==(m['needs'][k]['mode']=='unused'):
            gaps.append(name+'检测到活动，原定闲置，暂按日常使用预览，等待确认。' if evidence else name+'暂时无人，保留原任务，等待确认。')
            if evidence:preview['mind']['needs'][k]=governed(s,k,'normal')
            else:p['occupied']=None
        r['effective']=evidence
    if not m['minutes']:gaps.append('本轮已结束，请重新指定时长。')
    if s['notice']:gaps.append(s['notice'])
    m['gaps']=gaps
    return preview
