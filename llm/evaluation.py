"""Use python -X utf8 -m llm.evaluation from v3/. No online APIs."""
import json
from pathlib import Path
from .qwen_cpu import get_model,REVISION
from .adapter import extract,predict_mode
from benchmark import scenarios,measure,plan

def evaluate():
    details={'revision':REVISION,'semantic':[],'direct':[]}
    for text,category in [('想打个盹','rest'),('写论文','study'),('阅读','study'),('小憩','rest'),('看电影','normal'),('放松一下','rest'),('复习','study'),('午睡','rest'),('休息','rest'),('睡觉','rest'),('看电视','normal'),('开会','study'),('写作业','study')]:
        pred,logits=predict_mode(text)
        details['semantic'].append(dict(text=text,label=category,pred=pred,logits=logits))
    details['slots']={t:extract(t) for t in ['我来接管','不要恢复自动','我离开书房了','书房学习两个小时，客厅没人','书房学习，灯光至少90%，不要开空调']}
    choices=[(0,None),(10,None),(40,None),(60,None),(60,26),(80,26),(85,25),(90,27),(100,24),(100,None)]
    table=' '.join(str(i)+'='+str(light)+'%/'+(str(ac)+'℃' if ac else '关') for i,(light,ac) in enumerate(choices))
    for i,s in enumerate(scenarios()):
        if i not in (0,2,4,18,20,22,36,38,40,54,56,58): continue
        m=s['mind']
        desc=[]
        for k,r in s['rooms'].items():
            n=m['needs'][k]
            ac='必须开' if n['must_ac'] else ('必须关' if n['forbid_ac'] else '可选')
            desc.append(('客厅' if k=='living' else '书房')+('有人' if r['occupied'] else '无人')+f"当前{r['temp']}℃，灯{r['light']}%，空调{r['ac']}℃，灯须{n['min_light']}-{n['max_light']}%，空调{ac}，偏好{n['preferred_light']}%和{n['temp']}℃")
        question=f"规划未来一小时节电与舒适并重。电价0.6元/度，总预算{m['budget']}元。室外32℃，空调额定1kW，灯满功率20W。有人时宽限15分钟或最早可达时刻后保持目标温度±1℃。"+'；'.join(desc)+'。亮度/空调编号：'+table+'。依次给出客厅、书房编号，只回答两个数字。'
        first,l1=get_model().choose(question,'0123456789','客厅：')
        second,l2=get_model().choose(question,'0123456789','客厅：'+first+'，书房：')
        actions={}
        for room,key in zip(('living','study'),(first,second)):
            light,ac=choices[int(key)]
            actions[room]=dict(light=light,ac=ac)
        candidate=plan(s)['best']
        fallback={k:dict(light=r['light'],ac=r['ac']) for k,r in s['rooms'].items()}
        score=measure(s,[dict(start=0,actions=actions)])[:3]
        reference=measure(s,candidate['segments'] if candidate else [dict(start=0,actions=fallback)])[:3]
        details['direct'].append(dict(index=i,prompt=question,logits=[l1,l2],actions=actions,llm=score,planner=reference,feasible=bool(candidate)))
        print(i,score,reference,flush=True)
    Path(__file__).with_name('evaluation.json').write_text(json.dumps(details,ensure_ascii=False,indent=2),'utf8')

if __name__=='__main__':evaluate()
