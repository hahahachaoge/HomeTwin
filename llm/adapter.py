"""Offline room intent prediction + grounded slot extraction. No control authorization."""
import re, threading

_lock=threading.Lock()
_modes=('study','rest','normal')

import os,subprocess,shutil
from pathlib import Path
from functools import lru_cache

folder=Path(os.getenv('HT32_GGUF_DIR',Path(__file__).resolve().parents[2]/'HomeTwin_V21_inference'))
available=bool(shutil.which('node') and (folder/'qwen.gguf').is_file() and (folder/'node_modules/node-llama-cpp').is_dir())

@lru_cache(maxsize=64)
def predict_mode(phrase):
    if not available:return original_predict(phrase)
    try:
        res=subprocess.run(['node',str(Path(__file__).with_name('classify.mjs')),str(folder)],input=phrase.encode(),capture_output=True,timeout=45,check=True)
        return res.stdout.decode().split('MODE=')[1].splitlines()[0],None
    except (OSError,IndexError,subprocess.SubprocessError) as exc:
        raise RuntimeError('本地模型加载失败，请切换规则解析') from exc

def original_predict(phrase):
    """Constrained decoding; return label and logits in 学休娱 order."""
    try:
        from .qwen_cpu import get_model
        prompt='把活动分类为学习、休息、娱乐三种之一。例子：读书=学习，睡觉=休息，玩游戏=娱乐。请只给出分类。活动：'+phrase
        with _lock:
            choice,logits=get_model().choose(prompt,'学休娱','分类：')
        order=sorted(logits)
        return (_modes['学休娱'.index(choice)] if order[-1]-order[-2]>=.5 else 'unknown'),logits
    except (ImportError,OSError,ValueError,KeyError,TypeError) as e:
        raise RuntimeError('Qwen2.5 本地推理不可用，请检查模型目录、numpy 和 tokenizers') from e

def extract(text):
    """Only bind explicit rooms; delegate schedule, authority and confirmation to the parent."""
    if not isinstance(text,str) or len(text)>500 or '<|' in text: raise ValueError('输入格式不支持')
    out={'rooms':{}}
    text=text.replace('五毛','0.5元').replace('两个小时','2小时').replace('两小时','2小时').replace('一个小时','1小时').replace('一小时','1小时')
    if re.search('接管|恢复自动|[?？]|分钟后|小时后|离开|走出|不确定|是不是',text):return out
    b=re.search(r'(?<![-\d.])(\d+(?:\.\d+)?)\s*元',text)
    if b and 0<float(b[1])<=10000:out['budget']=float(b[1])
    d=re.search(r'(?<![-\d.])(\d+)\s*(小时|分钟)',text)
    if d and 0<int(d[1])*(60 if d[2]=='小时' else 1)<=240:out['minutes']=int(d[1])*(60 if d[2]=='小时' else 1)
    if re.search('省电|节能',text) and not re.search('不.*(省电|节能)',text):out['priority']='energy'
    elif '舒适优先' in text:out['priority']='comfort'
    elif '平衡' in text:out['priority']='balanced'
    for room,phrase in re.findall(r'(客厅|书房)((?:(?!客厅|书房).)*)',text):
        key='living' if room=='客厅' else 'study'
        item={}
        phrase=phrase.strip(' ，,。；;')
        if not phrase: continue
        pred,_=predict_mode(phrase)
        if re.search('无人|没人|没有人|暂时不用|空无一人',phrase):
            item.update(mode='unused',occupied=False)
        elif not re.search('不学习|不休息|不读书|不睡|不想|别再|不用学习',phrase):
            if '有人' in phrase: item['occupied']=True
            if re.search('学习|读书|写作业|看书|办公',phrase):item['mode']='study'
            elif re.search('休息|睡觉|睡眠',phrase):item['mode']='rest'
            elif re.search('论文|打盹|打个盹|眯|工作|阅读|备考|小憩|看电视|会客|写报告|看电影|用餐|开会|做题|复习|午睡|放松|写代码|躺|歇|翻书',phrase) and pred in ('study','rest','normal'):
                item['mode']=pred
        if re.search('(?:不要|别|不许|禁止|不用|不能|不开|关闭|关掉|关).{0,3}空调|空调.{0,3}(?:不许|禁止|别|不要|不开|关闭|关掉)',phrase):item['ac']='off'
        elif re.search('开空调|空调.{0,3}开',phrase):item['ac']='on'
        for op,val in re.findall(r'(至少|不低于|最多|不超过|调到)\s*(\d+)\s*[%％]',phrase):
            if 0<=int(val)<=100:
                if op not in ('最多','不超过'):item['min_light']=int(val)
                if op not in ('至少','不低于'):item['max_light']=int(val)
        t=re.search(r'(\d{2})\s*[度℃]',phrase)
        if t and 22<=int(t[1])<=30:item['temp']=int(t[1])
        if item:out['rooms'].setdefault(key,{}).update(item)
    return out
