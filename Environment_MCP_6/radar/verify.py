"""Verify every replay event from model weights and held-out radar features offline."""
import json
from radar import ROOT, LABELS, observation, predict, np


def verify():
    events = json.loads((ROOT/'replay.json').read_text('utf8'))
    expected = json.loads((ROOT/'metrics.json').read_text('utf8'))
    lookup = {r['sample_id']: r for r in events}
    assert len(lookup) == len(events) == 240
    with np.load(ROOT/'features.npz', allow_pickle=False) as data:
        keys, X = data['keys'], data['X']
    held = np.array([int(k[1:]) > 160 for k in keys])
    assert held.sum() == 240 and (~held).sum() == 960
    keys, X = keys[held], X[held]
    rows = np.arange(len(keys))
    votes = np.zeros((len(keys), len(LABELS)), dtype=int)
    with np.load(ROOT/'forest.npz', allow_pickle=False) as forest:
        for name in forest.files:
            t = forest[name]
            k = np.zeros(len(keys), dtype=int)
            for _ in range(t.shape[1]):
                active = np.flatnonzero(t[2,k] >= 0)
                if not active.size:
                    break
                nodes = k[active]
                right = X[active, t[0,nodes].astype(int)] > t[1,nodes]
                k[active] = t[2+right, nodes].astype(int)
            assert np.all(t[2,k] < 0)
            votes[rows, t[4,k].astype(int)] += 1
    confusion = np.zeros((6,6),dtype=int)
    for key, scores in zip(keys, votes):
        winner = int(scores.argmax())
        confidence = scores.max()/scores.sum()
        assert observation(key, chr(65+winner), confidence) == lookup[key]
        confusion[ord(key[0])-65, winner] += 1
    assert expected['confusion'] == confusion.tolist()
    assert expected['correct'] == int(confusion.trace())
    assert expected['active'] == sum(e['activity']=='active' for e in events)
    f1 = np.mean(2*confusion.diagonal()/(confusion.sum(0)+confusion.sum(1)))
    assert abs(f1-expected['macro_f1']) < 1e-9
    for key in ['A171','B176']:
        assert predict((ROOT/(key+'.png')).read_bytes(), key) == lookup[key]
    print('240/240 replay predictions reproduced; 2/2 PNG matched; correct:',confusion.trace(),'macro-F1:',f1)


if __name__ == '__main__':
    verify()
