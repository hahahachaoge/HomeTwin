"""CPU prefill and constrained next-token decoding for Qwen2.5-0.5B-Instruct."""
from pathlib import Path
import os, json, struct, functools
os.environ.setdefault("OPENBLAS_NUM_THREADS","4")
import numpy as np
from tokenizers import Tokenizer

REVISION="7ae557604adf67be50417f59c2c2f167def9a775"
ROOT=Path(os.getenv("HOMETWIN_QWEN",Path.home()/".cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B-Instruct/snapshots"/REVISION))

def norm(x,w):
    return x*(w/np.sqrt((x*x).mean(-1,keepdims=True)+1e-6))

def rope(x,pos):
    a,b=np.split(x,2,axis=-1)
    c,s=np.cos(pos),np.sin(pos)
    return np.concatenate((a*c-b*s,b*c+a*s),axis=-1)

class Qwen:
    def __init__(self):
        self.tok=Tokenizer.from_file(str(ROOT/'tokenizer.json'))
        model=ROOT/'model.safetensors'
        with model.open('rb') as fp:
            size=struct.unpack('<Q',fp.read(8))[0]
            header=json.loads(fp.read(size))
        self.weights={}
        for name, meta in header.items():
            if name=='__metadata__': continue
            if meta['dtype']!='BF16': raise RuntimeError('Expected BF16 weights')
            raw=np.memmap(model,mode='r',dtype='<u2',offset=8+size+meta['data_offsets'][0],shape=tuple(meta['shape']))
            self.weights[name]=np.left_shift(raw.astype('uint32'),16).view('float32')
        self.emb=self.weights['model.embed_tokens.weight']
        self.freq=np.float32(1e6)**(-np.arange(32,dtype='float32')/32)

    def forward(self,ids):
        # 24 Qwen2 transformer blocks, 14 attention heads and 2 grouped KV heads
        n=len(ids)
        if n>768: raise ValueError('输入过长')
        pos=np.arange(n,dtype='float32')[:,None]*self.freq
        causal=np.triu(np.full((n,n),-np.inf,dtype='float32'),1)
        x=self.emb[ids]
        for layer in range(24):
            def w(key): return self.weights[f'model.layers.{layer}.'+key]
            y=norm(x,w('input_layernorm.weight'))
            def project(k,h):
                p='self_attn.'+k+'_proj.'
                return (y@w(p+'weight').T+w(p+'bias')).reshape(n,h,64).transpose(1,0,2)
            q=rope(project('q',14),pos).reshape(2,7,n,64)
            k=rope(project('k',2),pos)[:,None]
            v=project('v',2)[:,None]
            z=(q@k.swapaxes(-1,-2))/8+causal
            z=np.exp(z-z.max(-1,keepdims=True))
            z/=z.sum(-1,keepdims=True)
            out=(z@v).reshape(14,n,64).transpose(1,0,2).reshape(n,-1)
            x+=out@w('self_attn.o_proj.weight').T
            y=norm(x,w('post_attention_layernorm.weight'))
            gate=y@w('mlp.gate_proj.weight').T
            x+=((gate/(1+np.exp(np.clip(-gate,-80,80))))*(y@w('mlp.up_proj.weight').T))@w('mlp.down_proj.weight').T
        return norm(x[-1],self.weights['model.norm.weight'])

    def choose(self,question,choices,prefix=''):
        prompt='<|im_start|>system\nYou are a helpful assistant.<|im_end|>\n<|im_start|>user\n'+question+'<|im_end|>\n<|im_start|>assistant\n'+prefix
        labels=[self.tok.encode(c).ids for c in choices]
        if any(len(t)!=1 for t in labels): raise ValueError('Labels need one token each')
        x=self.forward(self.tok.encode(prompt).ids)
        logits=self.emb[[t[0] for t in labels]]@x
        return choices[int(logits.argmax())], [round(float(a),4) for a in logits]

@functools.lru_cache(maxsize=1)
def get_model():
    return Qwen()

if __name__=='__main__':
    import time
    m=get_model()
    for problem in ('书房有点冷','书房需要读书','客厅没人','书房不要开空调'):
        start=time.monotonic()
        print(problem,m.choose(f'判断房间用途，A学习 B休息 C无人 D其他。只输出选项字母。用户：{problem}','ABCD'),time.monotonic()-start,flush=True)
