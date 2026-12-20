"""Black-box regression checks over app.run with disposable SQLite homes."""
from pathlib import Path
import tempfile, runpy, json
from app import run, Oracle
from planner import plan
from benchmark import scenarios, measure

def main():
    rows=[]
    def check(layer,name,condition,detail=''):
        rows.append((layer,name,bool(condition),detail))
    with tempfile.TemporaryDirectory() as tmp:
        db=str(Path(tmp)/'audit.sqlite')
        def go(home,text='',**args):
            if text:args['text']=text
            return run(home,args,db)
        def start(home):
            return go(home,'确认客厅无人')
        for i,phrase in enumerate(['如果预算只有0.1元，书房改为休息会怎样？','预算改成0.1元会怎么样','假设书房想休息']):
            h=f'hypo{i}'
            before=start(h)['state']
            r=go(h,phrase)
            check('心智',phrase,r['status']=='hypothetical' and not (r['plan'] or {}).get('id') and go(h)['state']==before,'重读完整状态不变，假设无执行凭证')
        for i,phrase in enumerate(['书房不允许开空调','书房不可以开空调','书房不要打开空调']):
            h=f'off{i}'
            start(h)
            x=go(h,phrase)
            check('心智',phrase,x['state']['mind']['needs']['study']['forbid_ac'] and (not x['plan']['best'] or x['plan']['best']['actions']['study']['ac'] is None),x['status'])
        for i,phrase in enumerate(['书房改为休息，其他限制保持不变','书房不要取消空调限制','书房不要解除空调限制']):
            h=f'lock{i}'
            start(h)
            go(h,'书房始终禁止开空调')
            r=go(h,phrase)
            n=r['state']['mind']['needs']['study']
            check('心智','始终禁开后说“'+phrase+'”',n['forbid_ac'] and n['mode']==('rest' if not i else 'study'),r['status'])
        start('neg')
        r=go('neg','不要把书房切换成休息')
        check('心智','否定切换休息',r['state']['mind']['needs']['study']['mode']=='study')
        start('task')
        r=go('task','30分钟后客厅有人看电视，书房无人')
        check('心智','两个房间同一时刻变更',{(x['room'],x['after'],x['need']['mode']) for x in r['state']['future']}=={('living',30,'normal'),('study',30,'unused')})
        for i,phrase in enumerate(['我不确认客厅无人','能确认客厅无人吗？','我没有确认客厅无人','我不确定，确认客厅无人']):
            h=f'radar{i}'
            start(h)
            q=go(h,advance=5)
            r=go(h,phrase)
            check('冲突',phrase,q['status']==r['status']=='needs_confirmation' and r['state']['rooms']['living']['effective'] is True and r['plan']['best']['actions']['living']['light']>=60 and not r['state']['receipts'],'D186 后保留冲突和有人照明')
        check('对照','明确确认客厅有人后解除冲突',go('radar0','确认客厅有人')['status']=='ok')
        check('对照','初始确认客厅无人无冲突',start('ok')['status']=='ok')
        x=start('write')
        y=go('write',apply=True,revision=x['state']['revision'],plan_id=x['plan']['id'])
        check('回执','执行首段',y['status']=='applied' and len(y['state']['receipts'])==4 and all(r['real_device_calls']==0 for r in y['state']['receipts']))
        y=go('write',advance=5)
        check('回执','回读费用与实际经历负荷',y['state']['spent']>0 and y['state']['mind']['strain']['study']['thermal']>0 and y['status']=='needs_confirmation')
        go('write','人工接管')
        check('心智','人工接管后询问恢复',go('write','可以恢复自动控制吗？')['state']['manual'])
    s=next(s for s in scenarios() if s['mind']['needs']['living']['mode']=='rest' and s['mind']['needs']['study']['mode']=='study')
    s['mind']['budget']=.3491
    b=plan(s)['best']
    cost,_,bad,*_=measure(s,b['segments'])
    check('规划','预算 0.3491 元',not bad and cost<=.3491 and b['auto_switches'],f'独立复算 {cost:.8f} 元')
    node=runpy.run_path(str(Path(__file__).parent/'agentarts'/'01_snapshot.py'))['main']
    o=Oracle()
    for key in ['room','minute']:
        a={'home_id':'probe'}
        args=dict(a,snapshot=o.call('get_home_state',dict(a,init=True)))
        for room in ('living','study'):
            args[room]=o.call('get_radar_observation',dict(a,expected_revision=0,room=room))
        if key=='room':args['living']=args['study']
        else:args['living']['minute']+=1
        try:node(args)
        except ValueError:check('节点','拒绝错配 '+key,True)
        else:check('节点','拒绝错配 '+key,False)
    report=['# V3.1 独立回归验收','','在 v3 目录运行 python -X utf8 audit31.py。心智、冲突、对照与回执走 app.run、临时 SQLite 和本地六工具环境。规划直接调用规划器并独立积分。节点使用生成的 01_snapshot.py。未调用云端服务。','','冲突组在相同 D186 观测下测试不同否定语句。按测试序列计数，未用独立住户抽样，不代表泛化准确率。预算或温度无解时，守住禁止开机要求计为心智更新正确。','']
    for layer in dict.fromkeys(r[0] for r in rows):
        vals=[r[2] for r in rows if r[0]==layer]
        report.append(f'- {layer}通过 {sum(vals)}/{len(vals)}')
    report.extend(['','|层次|测试|结果|核对项或返回状态|','|---|---|---|---|'])
    for layer,name,ok,detail in rows:report.append(f"|{layer}|{name}|{'通过' if ok else '失败'}|{detail}|")
    Path(__file__).with_suffix('.md').write_text('\n'.join(report)+'\n',encoding='utf8')
    print('\n'.join(report))
    if not all(r[2] for r in rows):raise SystemExit(1)

if __name__=='__main__':main()
