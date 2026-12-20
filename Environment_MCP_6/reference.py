"""Single-process oracle for contract tests. Not an HTTP server or durable store."""
from pathlib import Path
import copy,json
from physics import step
from radar.radar import predict, predict_feature, held_out
ROOT=Path(__file__).parent
demo={0:('study','A171'),5:('living','D186'),10:('living','B176')}

def timeline():
    events=dict(demo)
    seen={key for room,key in demo.values()}
    for i,key in enumerate(k for k in held_out() if k not in seen):
        events[15+i*5]=('living' if i%2 else 'study',key)
    return events

schedule=timeline()
def meter(x):
    return dict(energy_kwh=round(x,8),cost_yuan=round(x*.6,8))
def sample(t):
    room,key=schedule[t]
    if t in demo:
        x=predict((ROOT/'radar'/(key+'.png')).read_bytes(),key)
    else:
        x=predict_feature(held_out()[key],key)
    active=x['activity']=='active'
    return dict(room=room,sample_id=key,source='RADHOME',observed_minute=t,activity=x['activity'],
                occupied=True if active else None,confidence=x['confidence'],transition=x['transition'],stale=False)
def initial():
    rooms={r:dict(temperature=t,brightness=100,power=True,setpoint=24) for r,t in [('living',29),('study',28)]}
    return dict(rev=0,t=0,rooms=rooms,energy=dict(living=0.,study=0.),obs={'study':sample(0)},cache={},receipts={})
def public(s):
    return {k:dict(r,temperature=round(r['temperature'],6)) for k,r in s['rooms'].items()}
class Oracle:
    def __init__(self):
        self.homes={}
    def call(self,name,args):
        # Caller must validate inputSchema before dispatch. One Oracle per authenticated tenant.
        h=args['home_id']
        s=self.homes.get(h)
        def result(status,data=None,code=None):
            return dict(ok=code is None,status=status,home_id=h,revision=s['rev'] if s else None,
                        minute=s['t'] if s else None,simulated=True,data=copy.deepcopy(data),
                        error=None if code is None else dict(code=code,message=code,retryable=False))
        def fail(code):return result('error',code=code)
        if name=='get_home_state' and args['init'] and not s:
            s=self.homes[h]=initial()
        if not s:return fail('HOME_NOT_FOUND')
        def total():return meter(sum(s['energy'].values()))
        if name=='get_home_state':
            return result('snapshot',dict(rooms=public(s),tariff_yuan_per_kwh=.6,outdoor_c=32,total=total()))
        cid=args.get('command_id')
        if name=='get_execution_feedback':
            if cid not in s['receipts']:return fail('RECEIPT_NOT_FOUND')
            rec,start=s['receipts'][cid]
            k=rec['room']
            return result('feedback',dict(receipt=rec,current=dict(device=public(s)[k],since_command=meter(s['energy'][k]-start))))
        if cid in s['cache']:
            old,params,answer=s['cache'][cid]
            return copy.deepcopy(answer) if old==name and params==args else fail('COMMAND_ID_REUSED')
        if args['expected_revision']!=s['rev']:return fail('REVISION_CONFLICT')
        if name=='get_radar_observation':
            k=args['room']
            obs=copy.deepcopy(s['obs'].get(k,dict(room=k,source='none',sample_id=None,observed_minute=None,
                          activity='unknown',occupied=None,confidence=None,transition=None,stale=True)))
            if obs['observed_minute'] is not None and s['t']-obs['observed_minute']>10:obs['stale']=True
            return result('observation',obs)
        if s['rev']>=2147483647:return fail('LIMIT_REACHED')
        s=copy.deepcopy(s)
        if name=='advance_environment':
            t=s['t']
            end=min([t+args['minutes']]+[a for a in schedule if a>t])
            if end>2147483647:return fail('LIMIT_REACHED')
            delta=0.
            for k,d in s['rooms'].items():
                room=dict(temp=d['temperature'],occupied=(k=='study' or t>=5))
                d['temperature'],use=step(room,dict(ac=d['setpoint'],light=d['brightness']),end-t)
                s['energy'][k]+=use
                delta+=use
            s['t']=end
            events=[sample(end)] if end in schedule else []
            for obs in events:s['obs'][obs['room']]=obs
            data=dict(command_id=cid,elapsed=end-t,unconsumed=args['minutes']-(end-t),delta=meter(delta),
                      total=total(),rooms=public(s),events=events)
            status='advanced'
        elif name in ('control_light','control_ac'):
            k=args['room']
            before=public(s)[k]
            if name=='control_light':
                s['rooms'][k]['brightness']=args['brightness']
            else:
                if args['power']!=('setpoint' in args):return fail('INVALID_ARGUMENT')
                s['rooms'][k].update(power=args['power'],setpoint=args.get('setpoint'))
            after=public(s)[k]
            data=dict(command_id=cid,plan_id=args['plan_id'],room=k,device=name[8:],before=before,after=after,
                      applied_revision=s['rev']+1,applied_minute=s['t'],changed=before!=after,real_device_calls=0)
            s['receipts'][cid]=(data,s['energy'][k])
            status='applied'
        else:return fail('INVALID_ARGUMENT')
        s['rev']+=1
        answer=result(status,data)
        s['cache'][cid]=(name,copy.deepcopy(args),copy.deepcopy(answer))
        self.homes[h]=s
        return answer
def scenario():
    h=dict(home_id='demo_001')
    yield 'get_home_state',dict(**h,init=True)
    for room in ['study','living']:
        yield 'get_radar_observation',dict(**h,expected_revision=0,room=room)
    # The workflow obtains an explicit resident confirmation for living room vacancy.
    for i,(room,action) in enumerate([('living',dict(brightness=0)),('living',dict(power=False)),('study',dict(brightness=85)),('study',dict(power=True,setpoint=25))]):
        yield ('control_light' if 'brightness' in action else 'control_ac'),dict(**h,room=room,plan_id='p1',command_id='c'+str(i+1),expected_revision=i,**action)
    yield 'get_execution_feedback',dict(**h,command_id='c4')
    yield 'advance_environment',dict(**h,minutes=20,expected_revision=4,command_id='tick1')
    yield 'get_execution_feedback',dict(**h,command_id='c4')
    yield 'get_home_state',dict(**h,init=False)
    yield 'get_radar_observation',dict(**h,room='living',expected_revision=5)
if __name__=='__main__':
    service=Oracle()
    rows=[dict(params=dict(name=n,arguments=a),expected=service.call(n,a)) for n,a in scenario()]
    (ROOT/'examples.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf8')
    print(rows[8]['expected'])
