import csv,json,copy
from pathlib import Path
from statistics import mean
import baseline21
import benchmark as b

web=Path(__file__).parent/'web'

def single(state):
    s=copy.deepcopy(state)
    m=s['mind']
    stops=[0]+[e['after'] for e in s['future']]+[60]
    segments=[]
    for i,(start,end) in enumerate(zip(stops,stops[1:])):
        if i:
            e=s['future'][i-1]
            k=e['room']
            s['rooms'][k]['occupied']=e['occupied']
            m['needs'][k]=e['need']
        m.update(band=1,minutes=end-start)
        pick=baseline21.plan(s)['picks'].get('optimal')
        actions={k:dict(light=r['light'],ac=r['ac']) for k,r in s['rooms'].items()}
        if pick:
            actions={k:dict(light=r.light,ac=r.ac) for k,r in zip(b.ROOMS,pick.rooms)}
        segments.append(dict(start=start,actions=actions))
        cost,_,_,_,s['rooms']=b.measure(dict(s,future=[]),[dict(start=0,actions=actions)])
        m['budget']-=cost
    return segments

def compare():
    rows=[]
    for i,s in enumerate(b.scenarios()):
        for n in list(s['mind']['needs'].values())+[e['need'] for e in s['future']]:
            if n['mode']=='normal':n['min_light']=60
            if n['mode']=='unused':n['max_light']=0
        paths=[b.baseline(s,j) for j in range(2)]
        best=b.plan(s)['best']
        paths.extend([single(s),best['segments'] if best else paths[0]])
        for name,path in zip(['保持现状','无人关灯','V2.1','V3.2'],paths):
            cost,loss,bad,energy,_=b.measure(s,path)
            if name=='V3.2' and best:
                assert not bad and abs(best['energy']-energy)<1e-7
            rows.append(dict(group='动态' if s['future'] else '固定',case=i+1,method=name,
                budget=s['mind']['budget'],cost=cost,loss=loss,bad=int(bad),energy=energy,segments=json.dumps(path)))
    with (web/'paired.csv').open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.DictWriter(out,rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    stats=[]
    for group in ('动态','固定'):
        for name in dict.fromkeys(r['method'] for r in rows):
            items=[r for r in rows if r['method']==name and r['group']==group]
            assert len(items)==72
            stats.append(dict(group=group,name=name,passed=sum(1-r['bad'] for r in items),
                              **{k:round(mean(r[k] for r in items),4) for k in ('cost','loss','energy')}))
    (web/'metrics.js').write_text('const metrics='+json.dumps(stats,ensure_ascii=False)+';',encoding='utf8')
    print(stats)

if __name__=='__main__':
    compare()
