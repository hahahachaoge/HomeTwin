import hashlib,json
from pathlib import Path


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'))

def load():
    raw=(Path(__file__).parent/'agentarts/full.jsonl').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='abf2d5613cf795f4524f4eaedd4eb020e6c9054edcd3257198d93561a2dd5c21':
        raise RuntimeError('V31_Full 工作流校验失败')
    row=json.loads(raw)
    workflow=row['dsl']
    nodes={n['id']:n for n in workflow['nodes']}
    order=['node_start']+['node_full_'+str(i) for i in range(1,10)]+['node_end']
    workflow['nodes']=[nodes[k] for k in order]
    workflow['edges'].sort(key=lambda e:order.index(e['source']))
    funcs=[]
    for n in workflow['nodes'][1:-1]:
        ns={}
        exec(compile(n['configs']['code'],n['id'],'exec'),ns)
        funcs.append(ns['main'])
    def execute(query):
        values={'node_start':{'query':encode(query)}}
        for i,(node,edge) in enumerate(zip(workflow['nodes'][1:],workflow['edges'])):
            args={}
            for x in node['inputs']:
                ref=x['value']['content']
                assert ref['ref_node_id']==edge['source'] and node['id']==edge['target']
                args[x['name']]=values[ref['ref_node_id']][ref['ref_var_name']]
            if node['type']=='End':
                assert node['configs']['response_template']=='{{result}}'
                return json.loads(args['result'])
            values[node['id']]=funcs[i](args)

    return execute,[n['name'] for n in workflow['nodes'][1:-1]]

execute,steps=load()

def preview(s,call,text,model):
    snap=call('get_home_state',init=False)
    obs={k:call('get_radar_observation',room=k,expected_revision=snap['revision']) for k in ('living','study')}
    if snap['revision']!=s['env_revision']:raise ValueError('家庭快照已更新')
    q=dict(phase="preview",home_id=s['home_id'],state=s,snapshot=snap,utterance=text,candidate=model or {},**obs)
    result=execute(q)
    if result.get('execution_status')!='not_executed':raise ValueError('工作流输出异常')
    return result
