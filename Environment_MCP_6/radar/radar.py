"""RADHOME v2 processed radar image classifier, blocked repetition split."""
from pathlib import Path
from functools import lru_cache
import hashlib, json, io, zipfile
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
HASH = 'b349083da0c6c61c68177c6798a5a5746679ebc7e4cb9fa6a7099d64604b9947'
LABELS = ['坐到行走','坐到伸展','行走到拾物','坐到喝水','行走到跌倒','跌倒后挥手']
def feature(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.format != 'PNG' or im.size != (875,656):
            raise ValueError('Expected RADHOME 875x656 PNG')
        return np.asarray(im.convert("RGB").resize((24,18),Image.Resampling.BOX)).flatten()

def observation(key, pred, confidence):
    # No vacant/sleep examples. Abstain on uncertain or exceptional transitions.
    return dict(sample_id=key,source="RADHOME_v2_ExtraTrees",
                activity='active' if pred in 'ABCD' and confidence>=.7 else 'unknown',
                confidence=round(float(confidence),6),transition=LABELS[ord(pred)-65])

def train():
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.metrics import f1_score, confusion_matrix
    with zipfile.ZipFile(ROOT/'RADHOME.zip') as z:
        data=z.read(next(n for n in z.namelist() if n.endswith('Processed data.zip')))
    assert hashlib.sha256(data).hexdigest()==HASH
    z=zipfile.ZipFile(io.BytesIO(data))
    keys,features,hashes=[],[],[]
    for file in sorted(z.namelist()):
        if file.endswith('.png'):
            keys.append(Path(file).stem)
            raw=z.read(file)
            hashes.append(hashlib.sha256(raw).hexdigest())
            features.append(feature(raw))
    assert len(set(keys))==1200
    X=np.array(features)
    y=np.array([k[0] for k in keys])
    train=np.array([int(k[1:])<=160 for k in keys])
    assert not set(np.array(hashes)[train]) & set(np.array(hashes)[~train])
    assert not {x.tobytes() for x in X[train]} & {x.tobytes() for x in X[~train]}
    model=ExtraTreesClassifier(n_estimators=160,random_state=42,n_jobs=4).fit(X[train],y[train])
    proba=model.predict_proba(X[~train])
    pred=model.classes_[proba.argmax(axis=1)]
    events=[observation(k,p,c) for k,p,c in zip(np.array(keys)[~train],pred,proba.max(axis=1))]
    events.sort(key=lambda e:(e["activity"]!="active",-e["confidence"],e["sample_id"]))
    def save(file,obj):
        (ROOT/file).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf8")
    save("replay.json",events)
    metrics=dict(n_train=int(train.sum()),n_test=int((~train).sum()),labels=LABELS,correct=int((pred==y[~train]).sum()),macro_f1=f1_score(y[~train],pred,average="macro"),confusion=confusion_matrix(y[~train],pred).tolist(),active=sum(e['activity']=='active' for e in events))
    print(metrics,events[:1],flush=True)
    save('metrics.json',metrics)
    np.savez_compressed(ROOT/'features.npz',keys=keys,X=X,hashes=hashes)
    arrays={}
    for i,tree in enumerate(model.estimators_):
        t=tree.tree_
        arrays[str(i)]=np.stack([t.feature,t.threshold,t.children_left,t.children_right,t.value[:,0,:].argmax(axis=1)])
        assert np.all(t.value[t.children_left<0,0,:].max(axis=1)==1)
    np.savez_compressed(ROOT/'forest.npz',**arrays)
    for key in [events[0]['sample_id'],events[-1]['sample_id']]:
        raw=z.read(next(n for n in z.namelist() if n.endswith('/'+key+'.png')))
        (ROOT/(key+'.png')).write_bytes(raw)
        assert predict(raw,key)==next(e for e in events if e['sample_id']==key)

@lru_cache(maxsize=1)
def _forest():
    # Immutable arrays can be shared across concurrent demo homes.
    with np.load(ROOT/'forest.npz',allow_pickle=False) as forest:
        trees=tuple(forest[name] for name in forest.files)
    for t in trees:
        t.flags.writeable=False
    return trees

@lru_cache(maxsize=1)
def held_out():
    """Load original feature vectors only. Order by image digest, never prediction."""
    with np.load(ROOT/'features.npz',allow_pickle=False) as files:
        rows=sorted((str(h),str(k),x) for h,k,x in zip(files['hashes'],files['keys'],files['X'])
                    if int(k[1:])>160)
    samples={k:x for _,k,x in rows}
    if len(samples)!=240:
        raise ValueError('Incomplete RADHOME split')
    for x in samples.values():
        x.flags.writeable=False
    return samples

def predict_feature(x,key):
    votes=np.zeros(6)
    for t in _forest():
        k=0
        while t[2,k]>=0:
            k=int(t[2 if x[int(t[0,k])]<=t[1,k] else 3,k])
        votes[int(t[4,k])]+=1
    return observation(key,chr(65+int(votes.argmax())),votes.max()/votes.sum())

def predict(raw,key):
    return predict_feature(feature(raw),key)

if __name__=='__main__':
    import sys
    if len(sys.argv)>1:
        file=Path(sys.argv[1])
        print(json.dumps(predict(file.read_bytes(),file.stem),ensure_ascii=False))
    else:
        train()
