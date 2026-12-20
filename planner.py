"""双房间分段规划。在无日程变化时额外允许各房间自主选取一次调节时刻，每次从实得状态重新规划。
在离散网格上分房间按相同末温及截止点保留不适负荷、能耗与舒适损失非支配轨迹。
电价恒定，设备间不共享热量，参数未作真实住宅标定。
"""
import math
from bisect import bisect_right
from heapq import merge

GRACE = 15
EPS = 1e-10

KEYS = ("living", "study")
ROOM = {"living": "客厅", "study": "书房"}


def _thermal(room, ac, minutes):
    temp, outside = float(room["temp"]), float(room.get("outdoor", 32))
    energy = loss = elapsed = 0.0
    points = []
    while elapsed < minutes:
        dt = min(1.0, minutes - elapsed)
        temp += (0.012 * (outside - temp) + 0.004 * bool(room["occupied"])) * dt
        if ac is not None:
            cooling = min(0.17 * dt, max(0.0, temp - ac))
            energy += (0.045 * dt + 0.955 * cooling / 0.17) / 60
            temp -= cooling
        elapsed += dt
        loss += abs(temp - room.get("_target", temp)) * dt
        points.append((elapsed, temp, energy))
    return temp, energy, loss, points


def step(room, action, minutes):
    if not math.isfinite(minutes) or minutes < 0:
        raise ValueError("经过时间必须为非负有限值")
    temp, energy, _, _ = _thermal(room, action["ac"], minutes)
    return temp, energy + 0.02 * action["light"] / 100 * minutes / 60


def _front(rows):
    # 无后续代价时，仅需按能耗、损失作二维支配。
    best = math.inf
    out = []
    for row in sorted(rows, key=lambda x: x[:3]):
        if row[1] < best-EPS:
            best = row[1]
            out.append(row)
    return out


def _timeline(state):
    rooms, m = state["rooms"], state["mind"]
    horizon = m["minutes"]
    frames = {0: [], horizon: []}
    for event in state.get("future", []):
        t = event["after"]
        if not isinstance(t,int) or isinstance(t,bool) or t < 0 or event["room"] not in KEYS:
            raise ValueError("计划中的房间或时间无效。")
        if t < horizon:
            frames.setdefault(t, []).append(event)
    if len(frames) > 6:
        raise ValueError("当前窗口最多支持四个未来变更时刻，请拆分计划。")
    labels = {k: (rooms[k]["occupied"], m["needs"][k]) for k in KEYS}
    timeline = []
    times = sorted(frames)
    for start, end in zip(times, times[1:]):
        for change in frames[start]:
            labels[change["room"]] = (change["occupied"], change["need"])
        for k, (occ, n) in labels.items():
            name = f"第{start}分钟{ROOM[k]}"
            if not isinstance(occ,bool):
                raise ValueError(name + "占用状态未知，请先确认。")
            if n.get("must_ac") and n.get("forbid_ac"):
                raise ValueError(name + "同时要求开、关空调，请先确认。")
            if not 0 <= n["min_light"] <= n["max_light"] <= 100:
                raise ValueError(name + "灯光上下限冲突，请先确认。")
        timeline.append((start, end, labels.copy()))
    return timeline


def _ideal(n):
    preferred=n.get("preferred_light",{"study":85,"rest":10,"normal":60,"unused":0}[n["mode"]])
    return min(n["max_light"],max(n["min_light"],preferred))


def _windows(timeline, key, carry=None):
    """相邻分段只要占用连续且目标温度相同，共用同一截止时刻。"""
    windows = []
    for start,end,frame in timeline:
        occ,n = frame[key]
        if not occ:
            windows.append(None)
        elif windows and windows[-1] and windows[-1]["target"] == n["temp"]:
            windows[-1]["end"] = end
            windows.append(windows[-1])
        else:
            windows.append(dict(start=start,end=end,target=n["temp"],carry=carry if start==0 else None))
    return windows


def _grace(window,room,key,band):
    """按最大制冷或自然回温估计最早可达时间，与具体分支的空调动作分离。"""
    start,end,target = window["start"],window["end"],window["target"]
    horizon = end-start
    earliest = 0
    if abs(room["temp"]-target)>band+EPS:
        ac = 22 if room["temp"]>target+band else None
        trace = _thermal(dict(room,occupied=True),ac,horizon)[3]
        earliest = next((int(t) for t,temp,_ in trace if abs(temp-target)<=band+EPS),None)
    carry=window["carry"]
    # 已经承诺的截止点不能因剩余窗口缩短或重复调用而后移。
    minutes = max(min(horizon,GRACE),earliest or 0) if carry is None else min(horizon,carry)
    return dict(room=key,start=start,end=end,target=target,band=band,minutes=minutes,
                deadline=start+minutes,carried=carry is not None,earliest=None if earliest is None else start+earliest)


def _miss(start,deadline,room,target,band,trace):
    if start>=deadline and abs(room["temp"]-target)>band+EPS:
        return True
    return any(start+t>=deadline and abs(T-target)>band+EPS for t,T,_ in trace)


def _advance(old, deviation, scale, joint=True):
    """显式假设的体感负荷代理，非真实意图或干预概率。
    分支内 M_t 越高，继续偏离偏好的边际代价越大。无偏差时每分钟消退10%。
    设 joint=False 切断对后续动作代价的影响，同时保留轨迹以供同口径评估。
    """
    return .9*old+.1*min(1.,deviation/scale), deviation*(1+2*old if joint else 1)


def _seed(mind,key):
    d=mind.get("strain",{}).get(key,{})
    return {k:min(1.,max(0.,float(d.get(k,0)))) for k in ("thermal","light")}


def observe_strain(mind, rooms, minutes):
    """据实际经历的时间和设备动作估算，禁止直接复制未执行的反事实分支。"""
    result={}
    for key,r in rooms.items():
        n=mind["needs"][key]
        occ=r.get("effective",r["occupied"])
        q=_seed(mind,key)
        if occ is not None:
            for _,temp,_ in _thermal(dict(r,occupied=occ),r["ac"],minutes)[3]:
                q["thermal"]=_advance(q["thermal"],abs(temp-n["temp"]) if occ else 0,2)[0]
                q["light"]=_advance(q["light"],abs(r["light"]-_ideal(n)) if occ else 0,40)[0]
        result[key]=q
    return result


def _keep(rows):
    # 末温相同但体感不同，未来代价依赖 M。按能量排序后维护损失和负荷的下包络。
    from bisect import bisect_left
    out,loads,costs=[],[],[]
    for row in sorted(rows,key=lambda x:(x[0],x[1],x[4],x[2])):
        d,q=row[1],row[4]
        j=bisect_right(loads,q+EPS)
        if j and costs[j-1]<=d+EPS:continue
        i=bisect_left(loads,q)
        while j<len(costs) and costs[j]>=d:j+=1
        loads[i:j]=[q]
        costs[i:j]=[d]
        out.append(row)
    return out


def _response(values,scale,joint):
    # 对固定的物理轨迹，末负荷和总损失均为初负荷的仿射函数。一次逐分钟积分复用于不同历史。
    base=offset=gain=0.
    decay=1.
    for deviation in values:
        offset,delta=_advance(offset,deviation,scale,joint)
        base+=delta
        if joint:gain+=2*decay*deviation
        decay*=.9
    return base,gain,offset if joint else 0.,decay if joint else 0.


def _extend(previous,action,initial,energy,weight,response):
    base,gain,offset,decay=response
    for e,d,s,h,q in previous:
        yield (e+energy,d+weight*(base+q*gain),s+(action!=(h[-1] if h else initial)),
               h+(action,),offset+q*decay)


def _paths(room, key, timeline, windows, band, mind):
    seed=_seed(mind,key)
    joint=mind.get("joint",True)
    thermal={(room["temp"],None):[(0.,0.,0,(),seed["thermal"])]}
    lighting=[(0.,0.,0,(),seed["light"])]
    size = 1
    expanded = 0
    for index,(start, end, frame) in enumerate(timeline):
        occupied, n = frame[key]
        dt = end - start
        lo, hi = n["min_light"], n["max_light"]
        ideal = _ideal(n)
        lights = sorted(x for x in set(range(0,101,10)) | {lo,hi,ideal,room["light"]} if lo <= x <= hi)
        acs = [] if n.get("forbid_ac") else list(range(22,31))
        if not n.get("must_ac"):
            acs.append(None)
        size *= len(lights) * len(acs)
        expanded += len(lighting) * len(lights)
        candidates=[]
        for b in lights:
            response=_response([abs(b-ideal) if occupied else 0]*dt,40,joint)
            candidates.extend(_extend(lighting,b,room["light"],dt*b/300000,.003,response))
        lighting=_keep(candidates)
        branches = {}
        window = windows[index]
        for (temp,deadline), histories in thermal.items():
            r = dict(room, temp=temp, occupied=occupied, _target=n["temp"])
            if not window:
                deadline = None
            elif window["start"]==start:
                deadline = _grace(window,r,key,band)["deadline"]
            expanded += len(histories)*len(acs)
            for ac in acs:
                finish,kwh,loss,trace = _thermal(r,ac,dt)
                if occupied and _miss(start,deadline,r,n["temp"],band,trace):
                    continue
                response=_response((abs(t-n["temp"]) if occupied else 0 for _,t,_ in trace),2,joint)
                target = branches.setdefault((finish,deadline), [])
                target.extend(_extend(histories,ac,room["ac"],kwh,.175,response))
        if not branches:
            constraint = "已遵守禁开空调要求，" if n.get("forbid_ac") else ""
            text = (f"第{start}至{end}分钟，{ROOM[key]}{constraint}无法在宽限后持续满足"
                    f"{n['temp']:g}±{band:g}℃。模型只支持制冷和自然回温，请检查时长、温度目标及设备限制。")
            return [],size,expanded,text
        thermal = {t:_keep(histories) for t,histories in branches.items()}
    heat = _front(row for group in thermal.values() for row in group)
    final = _front((a[0]+b[0], a[1]+b[1], a[2]+b[2], tuple(zip(a[3],b[3])))
                   for a in heat for b in _front(lighting))
    return final, size, expanded, ""


def _options(room,key,timeline,band,mind,carry,cuts):
    candidates=[]
    total=expanded=0
    error=""
    # 无人在场也没有后续活动时，恒定最低功耗已经足够，无须反复评估同一路径。
    if len(timeline)==1 and not timeline[0][2][key][0] and not timeline[0][2][key][1].get("must_ac"):
        cuts=[]
    for cut in [None,*cuts]:
        line=timeline if not cut else [(0,cut,timeline[0][2]),(cut,timeline[0][1],timeline[0][2])]
        path,size,work,error=_paths(room,key,line,_windows(line,key,carry),band,mind)
        expanded+=work
        total+=size
        for e,d,s,h in path:
            if cut and h[0]==h[1]:continue
            candidates.append((e,d,s,(cut,h)))
    return _front(candidates),total,expanded,"" if candidates else error


def _pairs(a,right,limit):
    for j in range(limit):
        b=right[j]
        yield a[0]+b[0],a[1]+b[1],a[2]+b[2],(a[3],b[3])


def _render(paths,label,rooms,timeline,windows,band,tariff,budget,total,mind):
    traces,segments,violations,grace = [],[],[],[]
    temps = {k:rooms[k]["temp"] for k in KEYS}
    deadlines = dict.fromkeys(KEYS)
    cumulative = loss = joint_loss = 0.
    strain={k:_seed(mind,k) for k in KEYS}
    for i,(start,end,frame) in enumerate(timeline):
        actions,curves = {},{}
        for k,path in zip(KEYS,paths):
            ac,light = path[i]
            actions[k] = dict(ac=ac,light=light)
            occ,n=frame[k]
            r=dict(rooms[k],temp=temps[k],occupied=occ,_target=n["temp"])
            window=windows[k][i]
            if not window:
                deadlines[k]=None
            elif start==window["start"]:
                grace.append(_grace(window,r,k,band))
                deadlines[k]=grace[-1]["deadline"]
            temps[k],_,dev,curves[k]=_thermal(r,ac,end-start)
            prefix=f"第{start}至{end}分钟{ROOM[k]}"
            if not n["min_light"]<=light<=n["max_light"]:
                violations.append(prefix+"亮度超出范围")
            if (ac is None and n.get("must_ac")) or (ac is not None and n.get("forbid_ac")):
                violations.append(prefix+"空调开关不符")
            if occ:
                loss+=.175*dev+.003*abs(light-_ideal(n))*(end-start)
                if _miss(start,deadlines[k],r,n["temp"],band,curves[k]):
                    violations.append(prefix+"温度不达标")
        before=cumulative
        for a,b in zip(curves["living"],curves["study"]):
            for k,point in zip(KEYS,(a,b)):
                occ,n=frame[k]
                q=strain[k]
                q["thermal"],dt=_advance(q["thermal"],abs(point[1]-n["temp"]) if occ else 0,2,mind.get("joint",True))
                q["light"],dl=_advance(q["light"],abs(actions[k]["light"]-_ideal(n)) if occ else 0,40,mind.get("joint",True))
                joint_loss+=.175*dt+.003*dl
            if a[0]%5 and a[0]!=end-start:
                continue
            watts=sum(act["light"] for act in actions.values())*.2
            cumulative=before+a[2]+b[2]+watts*a[0]/60000
            traces.append(dict(strain={k:{j:round(v,6) for j,v in q.items()} for k,q in strain.items()},minute=start+int(a[0]),temps=dict(living=round(a[1],3),study=round(b[1],3)),
                               energy=round(cumulative,8),cost=round(cumulative*tariff,8)))
        segments.append(dict(start=start,end=end,actions=actions,energy=round(cumulative-before,8),
                             cost=round((cumulative-before)*tariff,8),remaining=round(budget-cumulative*tariff,8),
                             modes={k:frame[k][1]["mode"] for k in KEYS},temps=traces[-1]["temps"],
                             deadlines=deadlines.copy()))
    if cumulative*tariff>budget+EPS:
        violations.append("超出预算")
    return dict(joint_loss=round(joint_loss/total,8),label=label,cost=round(cumulative*tariff,8),energy=round(cumulative,8),loss=round(loss/total,8),
                actions=segments[0]["actions"],curve=traces,segments=segments,grace=grace,
                feasible=not violations,violations=violations)


def plan(state):
    rooms,m=state["rooms"],state["mind"]
    minutes,tariff,budget,w = (m[k] for k in ("minutes","tariff","budget","energy_weight"))
    band=m.get("band",1)
    stats=dict(count=0,feasible_count=0,front_count=0,expanded=0,frontier_pairs=0,baseline=None)
    def failure(reason,issue="input"):
        return dict(status="infeasible",best=None,alternatives=[],issue=issue,reason=reason,**stats)
    if not all(map(math.isfinite,(minutes,tariff,budget,w,band))) or not (isinstance(minutes,int) and not isinstance(minutes,bool) and 0<minutes<=240 and tariff>=0 and 0<=w<=1 and band>=0):
        return failure("请检查时长（1至240分钟）、温度范围、电价和能耗权重。")
    try:
        timeline=_timeline(state)
    except ValueError as exc:
        return failure(str(exc))
    total=max(1,sum((end-start)*int(f[k][0]) for start,end,f in timeline for k in KEYS))
    carry=state.get("deadline") or {}
    if not isinstance(carry,dict) or any(x is not None and (not isinstance(x,int) or isinstance(x,bool) or x<0) for x in carry.values()):
        return failure("剩余温度宽限需为非负整数分钟。")
    windows={k:_windows(timeline,k,carry.get(k)) for k in KEYS}
    paths=tuple([(rooms[k]["ac"],rooms[k]["light"])]*len(timeline) for k in KEYS)
    args=(rooms,timeline,windows,band,tariff,budget,total,m)
    spacing=5 if minutes<=60 else 10
    cuts=list(range(spacing,minutes,spacing)) if len(timeline)==1 and m.get("auto_switch",True) else []
    stats.update(stages=len(timeline),baseline=_render(paths,"保持现状",*args),switch_grid=cuts,joint=m.get("joint",True))
    left,lsize,lwork,lerror=_options(rooms["living"],"living",timeline,band,m,carry.get("living"),cuts)
    right,rsize,rwork,rerror=_options(rooms["study"],"study",timeline,band,m,carry.get("study"),cuts)
    stats.update(expanded=lwork+rwork)
    if lerror or rerror:
        return failure(lerror+rerror,"temperature")
    costs=[r[0]*tariff for r in right]
    limits=[bisect_right(costs,budget-a[0]*tariff+EPS) for a in left]
    n_valid=sum(limits)
    least=(left[0][0]+right[0][0])*tariff
    stats.update(count=lsize*rsize,min_cost=least,feasible_count=n_valid,frontier_pairs=len(left)*len(right))
    if not n_valid:
        return failure(f"当前离散搜索范围内最低费用为{least:.6f}元，剩余预算{budget:.6f}元。请增加预算或调整条件。","budget")
    # 每个左路径对应一个按能耗排序的右前缀，堆归并后按损失下降筛出全局前沿。
    rows=merge(*(_pairs(a,right,j) for a,j in zip(left,limits) if j),key=lambda x:x[:3])
    front=[]
    for row in rows:
        if not front or row[1]<front[-1][1]-EPS:
            front.append(row)
    stats["front_count"]=len(front)
    low,high=front[0],front[-1]
    de,dl=high[0]-low[0],low[1]-high[1]
    def rank(row):
        re=(row[0]-low[0])/de if de>EPS else 0
        rl=(row[1]-high[1])/dl if dl>EPS else 0
        return max(w*re,(1-w)*rl),re+rl,row[2],row[0],re,rl
    def render(row,label):
        times=sorted({c for c,_ in row[3] if c})
        if times:
            bounds=[0,*times,minutes]
            line=[(a,b,timeline[0][2]) for a,b in zip(bounds,bounds[1:])]
            expanded=[[seq[int(bool(c and t>=c))] for t in bounds[:-1]] for c,seq in row[3]]
            wins={k:_windows(line,k,carry.get(k)) for k in KEYS}
            result=_render(expanded,label,rooms,line,wins,band,tariff,budget,total,m)
        else:
            result=_render([seq for _,seq in row[3]],label,*args)
        result["auto_switches"]=times
        score,_,switches,_,re,rl=rank(row)
        result.update(score=round(score,8),regrets=[round(re,8),round(rl,8)],switches=switches)
        return result
    best=render(min(front,key=rank),"综合推荐")
    alternatives=[render(low,"低能耗对照"),render(high,"高舒适对照")]
    delay="；".join(f"{ROOM[g['room']]}从第{g['start']}分钟起宽限{g['minutes']}分钟" for g in best["grace"])
    stats["stages"]=len(best["segments"])
    objective="含预测累积不适的损失" if stats["joint"] else "瞬时舒适损失"
    reason=(f"分{stats['stages']}段，剪枝后{len(left)*len(right)}组轨迹中{n_valid}组满足预算，"
            f"{len(front)}组位于帕累托前沿。按能耗{w:.0%}、{objective}{1-w:.0%}最小化最大加权归一化遗憾。"
            + (delay+"。" if delay else ""))
    return dict(status="ok",best=best,alternatives=alternatives,reason=reason,**stats)
