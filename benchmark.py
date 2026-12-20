"""静态和动态配对重放。参照实现以焦耳积分，不调用规划器的热模型或 step。"""
from itertools import product
from statistics import mean
from pathlib import Path
from copy import deepcopy

if __package__:
    from .planner import plan
else:
    from planner import plan

ROOMS = ("living","study")
MODES = {
    "unused":(0,100,False,False,26,0),
    "normal":(40,100,False,False,26,60),
    "rest":(0,20,False,False,27,10),
    "study":(80,100,True,False,25,85),
}
STRATEGIES = ["保持当前","无人关灯","仅规划当前段","HomeTwin V3.1"]


def need(mode):
    lo,hi,must,forbid,temp,ideal=MODES[mode]
    return dict(mode=mode,min_light=lo,max_light=hi,must_ac=must,forbid_ac=forbid,temp=temp,preferred_light=ideal)


def scenarios():
    activities=[("unused","study"),("rest","study"),("normal","unused"),("normal","rest")]
    devices=[((100,24),(100,24)),((0,None),(0,None)),((10,27),(85,25))]
    for dynamic,modes,initial,budget,temps in product([False,True],activities,devices,[0.05,0.55,1.25],[(26,25),(30,29)]):
        rooms,needs={},{}
        for k,mode,(light,ac),temp in zip(ROOMS,modes,initial,temps):
            rooms[k]=dict(occupied=mode!="unused",temp=temp,light=light,ac=ac)
            needs[k]=need(mode)
        future=[]
        if dynamic:
            for after,k,mode in ((17,"living","rest"),(36,"study","unused"),(49,"study","study")):
                future.append(dict(after=after,room=k,occupied=mode!="unused",need=need(mode)))
        yield dict(rooms=rooms,mind=dict(minutes=60,budget=budget,energy_weight=.5,tariff=.6,needs=needs),future=future)


def measure(state,segments):
    """独立逐分钟重算并检查多段热状态与占用权重。"""
    state=deepcopy(state)
    rooms,m=state["rooms"],state["mind"]
    joules=loss=occupied=0
    bad=False
    actions=None
    previous={k:None for k in ROOMS}
    deadline={}
    for t in range(m["minutes"]):
        for event in state["future"]:
            if event["after"]==t:
                key=event["room"]
                rooms[key]["occupied"]=event["occupied"]
                m["needs"][key]=event["need"]
        for segment in segments:
            if segment["start"]==t:
                actions=segment["actions"]
        for k in ROOMS:
            r,n,a=rooms[k],m["needs"][k],actions[k]
            bad |= not n["min_light"]<=a["light"]<=n["max_light"]
            bad |= n["must_ac"] and a["ac"] is None
            bad |= n["forbid_ac"] and a["ac"] is not None
            target=n["temp"] if r["occupied"] else None
            if target is not None and target!=previous[k]:
                # 自然回温 / 全速降温的等比闭式解。其他房间事件不重置宽限。
                duration=min([e["after"]-t for e in state["future"]
                              if e["room"]==k and e["after"]>t and
                              (not e["occupied"] or e["need"]["temp"]!=target)]
                             +[m["minutes"]-t])
                equilibrium=r.get("outdoor",32)+(.004-(.17 if r["temp"]>target+1 else 0))/.012
                earliest=next((i for i in range(duration+1) if abs(
                    equilibrium+(r["temp"]-equilibrium)*.988**i-target)<=1+1e-10),0)
                deadline[k]=t+max(min(15,duration),earliest)
            previous[k]=target
            # 被动温变、制冷占空比和功率，独立使用 60 秒焦耳积分。
            r["temp"]=.988*r["temp"]+.012*r.get("outdoor",32)+(.004 if r["occupied"] else 0)
            watts=.2*a["light"]
            if a["ac"] is not None:
                fraction=max(0,min(1,(r["temp"]-a["ac"])/.17))
                r["temp"]-=.17*fraction
                watts+=45+955*fraction
            joules+=60*watts
            if r["occupied"]:
                bad |= t+1>=deadline[k] and abs(r["temp"]-target)>1+1e-10
                occupied+=1
                loss+=.7*abs(r["temp"]-n["temp"])/4 + .3*abs(a["light"]-n["preferred_light"])/100
            r.update(a)
    energy=joules/3_600_000
    cost=energy*m["tariff"]
    return cost,loss/max(1,occupied),bad or cost>m["budget"]+1e-10,energy,rooms


def baseline(state,kind):
    s=deepcopy(state)
    segments=[]
    stops=sorted({0,s["mind"]["minutes"]}|{f["after"] for f in s["future"]})
    for start,end in zip(stops,stops[1:]):
        for ev in s["future"]:
            if ev["after"]==start:
                s["rooms"][ev["room"]]["occupied"]=ev["occupied"]
                s["mind"]["needs"][ev["room"]]=ev["need"]
        s["mind"]["minutes"]=end-start
        actions={k:dict(light=r["light"],ac=r["ac"]) for k,r in s["rooms"].items()}
        if kind==1:
            for k in ROOMS:
                if not s["rooms"][k]["occupied"]:
                    actions[k]["light"]=0
        if kind==2:
            s["mind"]["auto_switch"]=False
            proposed=plan(dict(s,future=[]))["best"]
            if proposed:
                actions=proposed["actions"]
        segments.append(dict(start=start,end=end,actions=actions))
        cost,_,_,_,s["rooms"]=measure(dict(s,future=[]),[dict(start=0,actions=actions)])
        s["mind"]["budget"]-=cost
    return segments


def run():
    rows=[]
    for s in scenarios():
        paths=[baseline(s,i) for i in range(3)]
        p=plan(s)
        best=p["best"]
        paths.append(best["segments"] if best else paths[0])
        results=[measure(s,segments)[:4] for segments in paths]
        assert abs(results[0][0]-p["baseline"]["cost"])<1e-7
        assert results[0][2]!=p["baseline"]["feasible"]
        cost,loss,bad,energy=results[-1]
        error=abs(energy-best["energy"]) if best else None
        if best:
            assert not bad and error<=1e-7 and abs(cost-best["cost"])<1e-7 and abs(loss-best["loss"])<1e-7
        else:
            assert all(r[2] for r in results)
        rows.append((bool(s["future"]),bool(best),results,error))
    return rows


def report(rows):
    lines=["# HomeTwin V3.1 分段决策层验收","",
           "固定场景和变化场景各72个。各策略从同一初始状态重放一小时。承诺动作只在模拟中按时执行。本测试直接调用规划器，未走交互、感知、接管或确认路径。","",
           "|场景|策略|均费（元）|平均舒适损失↓|至少一次硬约束违规|",
           "|---|---|---:|---:|---:|"]
    for label,dynamic in (("固定",False),("变化",True)):
        group=[x for x in rows if x[0]==dynamic]
        for j,name in enumerate(STRATEGIES):
            costs,losses,bad,_=zip(*(r[2][j] for r in group))
            lines.append(f"|{label}|{name}|{mean(costs):.5f}|{mean(losses):.5f}|{sum(bad)}/{len(group)}|")
    errors=[e for _,_,_,e in rows if e is not None]
    lines.extend(["","## 交叉验证","",
        f"V3.1 在 {len(errors)}/{len(rows)} 组找到满足设备限制和预算的计划。逐分钟独立积分复核后，这些计划的硬约束违规数为零。其余 {len(rows)-len(errors)} 组返回不可行，按保持当前状态计入表内。预测相对独立重算的能耗平均绝对误差为 {mean(errors):.3g} kWh，最大 {max(errors):.3g} kWh。该数值衡量相同物理假设下实现与舍入的一致性，未比较真实电表。","",
        "## 口径","",
        "全因子为两类时序 × 四对活动（空房/学习、休息/学习、日常/空房、日常/休息）× 三组设备初态（全亮24℃、全关、客厅10%与27℃且书房85%与25℃）× 三档预算（0.05、0.55、1.25元）× 两组室温（26/25℃、30/29℃）。室外32℃，电价0.6元/度，能耗与舒适损失各占一半。变化组在第17分钟客厅转休息，第36分钟书房无人，第49分钟书房转学习。变化时刻预先已知。","",
        "学习亮度至少80%且必须开空调，休息最多20%，日常至少40%。每个有人房间每分钟的温差绝对值除以4乘0.7，亮度偏差百分比点除以100乘0.3，二者相加后按全部有人房间分钟平均。任一设备违规、温度超界或总费用超过预算即计一次违规。","",
        "学习、休息、日常温度目标分别为25、27、26℃。有人时同一温度目标连续使用一个截止点，取最早可达时刻与15分钟中较晚者，窗口较短时最晚为区间末尾。从截止点起每分钟须在目标±1℃内。若整个区间不可达则无解。V3.1按可行帕累托前沿的两个端点归一化能耗与含累积负荷的损失，表内舒适损失仍按原瞬时口径展示，最小化两项加权遗憾的最大值。","",
        "无人关灯在起点和每个变更时刻关闭无人房间的灯，其他设备保持。仅规划当前段禁用自主换挡，按当前剩余预算优化到下一变化时刻，无解时保持；V3.1按完整时序分配预算，热状态逐段承接。费用和损失需结合违规率理解。这不是普通LLM对照、跨住户泛化或实宅节电评测。","",
        "复现命令为 python -X utf8 v3/benchmark.py 。",""])
    return "\n".join(lines)


if __name__=="__main__":
    text=report(run())
    Path(__file__).with_suffix(".md").write_text(text,encoding="utf8")
    print(text)
