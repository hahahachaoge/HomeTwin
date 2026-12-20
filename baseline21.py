"""HomeTwin 双房间离散规划器。每个新事件重新规划，预测窗内活动及动作不变。
功率和热参数是可解释的模拟假设，未经实宅标定。所有金额按元，时间按分钟。
"""
import math
from dataclasses import dataclass
from itertools import product


def _thermal(room, ac, minutes):
    """一阶热模型。以一分钟为步长，末端允许不足一分钟。"""
    temp = float(room["temp"])
    outside = float(room.get("outdoor", 32))
    power_sum = loss_sum = elapsed = 0.0
    samples = []
    while elapsed < minutes:
        dt = min(1.0, minutes - elapsed)
        # 房间与室外热交换，人员在室增加热量。空调只制冷不制热。
        passive = temp + (0.012 * (outside - temp) + 0.004 * bool(room["occupied"])) * dt
        if ac is not None:
            cooling = min(0.17 * dt, max(0.0, passive - ac))
            # 开机风扇45W，压缩机按制冷负载比例增加至总功率1kW。
            power_sum += (0.045 * dt + 0.955 * cooling / 0.17) / 60
            passive -= cooling
        temp = passive
        elapsed += dt
        loss_sum += abs(temp - float(room.get("_target", temp))) * dt
        samples.append((elapsed, temp, power_sum))
    return temp, power_sum, loss_sum / max(minutes, 1e-12), samples


def step(room, action, minutes):
    """按实际已过去时间推进模拟状态，不把尚未发生的预测当作观测。"""
    if not math.isfinite(minutes) or minutes < 0:
        raise ValueError("经过时间必须为非负有限值")
    temp, energy, _, _ = _thermal(room, action["ac"], minutes)
    return temp, energy + 0.02 * action["light"] / 100 * minutes / 60



ROOMS = ("living", "study")
MODES = {"study": (25, 80, 100, 85), "normal": (26, 60, 100, 60),
         "rest": (26, 0, 30, 10), "unused": (26, 0, 0, 0)}
GRACE = 15
EPS = 1e-10


@dataclass
class Option:
    light: float
    ac: float | None
    kwh: float
    loss: float
    switches: int
    samples: list
    violations: list


@dataclass
class Pair:
    rooms: tuple
    energy: float
    loss: float
    switches: int
    score: float = 0
    regrets: tuple = (0, 0)


def first_possible(room, target, band, horizon):
    if not room["occupied"]:
        return 0
    ac = 22 if room["temp"] > target + band else None
    if abs(room["temp"] - target) <= band:
        return 0
    trace = _thermal(room, ac, horizon)[3]
    return next((int(t) for t,temp,_ in trace if abs(temp-target) <= band+EPS),None)


def grid(room, need, horizon, band):
    lo,hi,ideal = (need[f] for f in ("min_light","max_light","preferred_light"))
    target = need["temp"]
    earliest = first_possible(room,target,band,horizon)
    deadline = max(min(horizon,GRACE), earliest or 0)
    temps = dict(room,_target=target)
    cache = {}
    def evaluate(light,ac):
        if ac not in cache:
            _,power,dev,trace = _thermal(temps,ac,horizon)
            miss = room["occupied"] and any(abs(temp-target)>band+EPS for t,temp,_ in trace if t>=deadline)
            cache[ac] = power,dev,trace,miss
        power,dev,trace,miss = cache[ac]
        violations = []
        if light<lo:
            violations.append("min_light_pct")
        if light>hi:
            violations.append("max_light_pct")
        if ac is None and need["must_ac"]:
            violations.append("ac")
        if miss:
            violations.append("temperature")
        loss = .7*dev/4+.3*abs(light-ideal)/100 if room["occupied"] else 0
        return Option(light,ac,power+.0002*light*horizon/60,loss,
                      int(light!=room["light"])+int(ac!=room["ac"]),trace,violations)
    lights = sorted(set(range(0,101,10)) | {room["light"],lo,hi,ideal})
    settings = list(range(22,31))
    if not need["must_ac"]:
        settings.append(None)
    items = [evaluate(light,ac) for light in lights if lo<=light<=hi for ac in settings]
    return evaluate(room["light"],room["ac"]),items,earliest


def objectives(pair):
    return pair.energy,pair.loss,pair.switches


def pareto(pairs):
    front=[]
    lowest=math.inf
    for pair in sorted(pairs,key=objectives):
        if pair.loss < lowest-EPS:
            front.append(pair)
            lowest=pair.loss
    return front


def rank(pairs, weight):
    front=pareto(pairs)
    efficient,comfortable=front[0],front[-1]
    span_e=comfortable.energy-efficient.energy
    span_l=efficient.loss-comfortable.loss
    for p in pairs:
        re=max(0,p.energy-efficient.energy)/span_e if span_e>EPS else 0
        rl=max(0,p.loss-comfortable.loss)/span_l if span_l>EPS else 0
        p.regrets=(re,rl)
        p.score=max(weight*re,(1-weight)*rl)
    def key(x):
        return (x.score,sum(x.regrets),x.switches,x.energy)
    best=min(front,key=key)
    stable=min(pairs,key=lambda p:(p.switches,*key(p)))
    return len(front),dict(optimal=best,energy=efficient,comfort=comfortable,stable=stable)


def plan(state):
    rooms,mind=state["rooms"],state["mind"]
    horizon,tariff,budget,weight,band=(mind[k] for k in ("minutes","tariff","budget","energy_weight","band"))
    needs=mind["needs"]
    n=max(1,sum(bool(r["occupied"]) for r in rooms.values()))
    def pair(a,b):
        return Pair((a,b),a.kwh+b.kwh,(a.loss+b.loss)/n,a.switches+b.switches)
    current,items,earliest=zip(*(grid(rooms[k],needs[k],horizon,band) for k in ROOMS))
    original=pair(*current)
    out=dict(count=0,feasible_count=0,front_count=0,min_cost=None,reason="",issue="",
             earliest=dict(zip(ROOMS,earliest)),picks={"keep_current":original})
    def fail(code,reason):
        out.update(issue=code,reason=reason)
        return out
    if any(r["occupied"] is None for r in rooms.values()):
        return fail("unknown","请刷新不确定或过期的观测。")
    out["count"]=len(items[0])*len(items[1])
    if not out["count"]:
        return fail("lighting","亮度上下限冲突，请调整照明需求。")
    qualified=[[p for p in group if not p.violations] for group in items]
    if not all(qualified):
        return fail("temperature","当前预测期内无法持续达到温度要求，请延长时段或调整温度范围。")
    out["min_cost"]=sum(min(x.kwh for x in g) for g in qualified)*tariff
    valid=[pair(a,b) for a,b in product(*qualified) if (a.kwh+b.kwh)*tariff<=budget+EPS]
    if not valid:
        return fail("budget",f"满足设备与温度条件至少需要 {math.ceil(out['min_cost']*1000-EPS)/1000:.3f} 元，当前预算 {budget:g} 元。请提高预算或缩短时段。")
    size,picks=rank(valid,weight)
    out["picks"].update(picks)
    out.update(front_count=size,feasible_count=len(valid),
               reason=f"共搜索 {out['count']} 组，{len(valid)} 组满足条件，{size} 组位于帕累托前沿。")
    return out

