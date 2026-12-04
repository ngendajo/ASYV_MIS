"""Experimental offline MLP. Predictions are never executed as MIS queries."""
import argparse
import hashlib
import json
import math
import os
import random
import tempfile
from pathlib import Path
from . import asyv_intent as intent
from . import asyv_retrain as retrain
from . import asyv_evaluate as evaluation

MODEL = retrain.learning.STORE / 'neural_candidate.json'
HIDDEN = 16

def encode(text, vocab):
    raw = intent.features(text)
    words = [w for w in raw if '_' not in w]
    if not words or sum(w in vocab for w in words)/len(words) < .4:
        return []
    return sorted({vocab[w] for w in raw if w in vocab})

class Network:
    def __init__(self, size, labels, seed=22):
        rng = random.Random(seed)
        self.labels = labels
        self.w = [[rng.uniform(-.1,.1) for _ in range(HIDDEN)] for _ in range(size)]
        self.b = [0.] * HIDDEN
        self.v = [[rng.uniform(-.2,.2) for _ in range(HIDDEN)] for _ in labels]
        self.c = [0.] * len(labels)

    def forward(self, ids):
        scale = 1/math.sqrt(max(1,len(ids)))
        h = self.b.copy()
        for i in ids:
            for j, x in enumerate(self.w[i]): h[j] += x * scale
        h = [math.tanh(x) for x in h]
        logits = [b+sum(a*z for a,z in zip(row,h)) for row,b in zip(self.v,self.c)]
        top = max(logits)
        p = [math.exp(x-top) for x in logits]
        s = sum(p)
        return h, [x/s for x in p], scale

    def step(self, ids, target, lr):
        h,p,scale = self.forward(ids)
        loss = -math.log(max(p[target],1e-15))
        p[target] -= 1
        dh = [sum(p[k]*self.v[k][j] for k in range(len(p)))*(1-h[j]**2) for j in range(HIDDEN)]
        for k,d in enumerate(p):
            self.c[k] -= lr*d
            for j,z in enumerate(h): self.v[k][j] -= lr*d*z
        for j,d in enumerate(dh): self.b[j] -= lr*d
        for i in ids:
            for j,d in enumerate(dh): self.w[i][j] -= lr*d*scale
        return loss

    def predict(self, text, vocab, threshold=.85):
        ids = encode(text,vocab)
        if not ids: return 'unsupported',0.
        _,p,_ = self.forward(ids)
        k = max(range(len(p)),key=p.__getitem__)
        return (self.labels[k] if p[k]>=threshold else 'unsupported'),p[k]

def load_data():
    raw = retrain.BASE.read_bytes()
    rows = json.loads(raw)
    if len(rows)!=40000: raise ValueError('Expected 40000 original rows')
    review = retrain.approved()
    groups,added = retrain.examples(rows,review)
    return groups,added,hashlib.sha256(raw).hexdigest(),retrain.digest(review)

def train(epochs=3):
    groups,added,base_hash,review_hash = load_data()
    labels = sorted(groups)
    vocab = {w:i for i,w in enumerate(sorted({w for qs in groups.values() for q in qs for w in intent.features(q)}))}
    samples = [(encode(q,vocab),k) for k,label in enumerate(labels) for q in groups[label]]
    samples = [(ids,k) for ids,k in samples if ids]
    net = Network(len(vocab),labels)
    rng = random.Random(22)
    losses=[]
    for epoch in range(epochs):
        rng.shuffle(samples)
        loss=sum(net.step(ids,k,.04/(1+.3*epoch)) for ids,k in samples)/len(samples)
        losses.append(loss)
        print(f'Epoch {epoch+1}/{epochs}: training loss {loss:.5f}',flush=True)
    snap = dict(format=1,base_sha256=base_hash,approved_sha256=review_hash,added=added,examples=len(samples),epochs=epochs,losses=losses,vocab=vocab,labels=labels,w=net.w,b=net.b,v=net.v,c=net.c)
    snap['version']=retrain.digest(snap)[:16]
    MODEL.parent.mkdir(parents=True,exist_ok=True)
    (MODEL.parent/'.gitignore').write_text('*\n',encoding='utf-8')
    # Preserve candidates by content ID. Replace active experimental pointer atomically.
    archive=MODEL.parent/('neural_'+snap['version']+'.json')
    atomic_save(archive,snap)
    atomic_save(MODEL,snap)
    print('Experimental version:',snap['version'],'Examples:',len(samples),'Features:',len(vocab),'Classes:',len(labels))
    return snap

def atomic_save(path,data):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='neural-',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(data,f,allow_nan=False)
        os.replace(tmp,path)
    finally: Path(tmp).unlink(missing_ok=True)

def restore():
    snap=json.loads(MODEL.read_text(encoding='utf-8'))
    version=snap.pop('version')
    if retrain.digest(snap)[:16]!=version: raise ValueError('Candidate checksum mismatch')
    groups,_,base_hash,review_hash=load_data()
    if snap['base_sha256']!=base_hash or snap['approved_sha256']!=review_hash: raise ValueError('Training data changed; retrain candidate')
    net=Network(len(snap['vocab']),snap['labels'])
    net.w,net.b,net.v,net.c=(snap[k] for k in ('w','b','v','c'))
    snap['version']=version
    return net,snap,groups

def evaluate(threshold=.85):
    net,snap,groups=restore()
    seen={evaluation.normalize(q) for qs in groups.values() for q in qs}
    cases=[(q,k) for k,qs in evaluation.CASES.items() for q in qs if evaluation.normalize(q) not in seen]
    if not cases: raise ValueError('No benchmark questions remain')
    labels=sorted(set(groups)|{'unsupported','ambiguous','greeting','thanks','help'})
    nb=intent.IntentModel(groups)
    rows=[dict(question=q,expected=k,neural=net.predict(q,snap['vocab'],threshold)[0],naive_bayes=evaluation.predict(nb,q,threshold)) for q,k in cases]
    scores={m:evaluation.metrics([(r['expected'],r[m]) for r in rows],labels) for m in ('neural','naive_bayes')}
    report=dict(version=snap['version'],threshold=threshold,test_count=len(rows),excluded_overlap=sum(map(len,evaluation.CASES.values()))-len(rows),metrics=scores,errors=[r for r in rows if r['neural']!=r['expected']],limitations='Small authored benchmark, not production accuracy; classifier only. Softmax scores are not calibrated probabilities.')
    atomic_save(MODEL.parent/('neural_evaluation_'+snap['version']+'.json'),report)
    for m,s in scores.items(): print(m,'accuracy',round(s['accuracy']*100,2),'macro F1',round(s['macro_f1'],4))
    print('Benchmark questions:',len(rows))
    return report

def selftest():
    vocab={'alpha':0,'beta':1}; n=Network(2,['a','b']); initial=n.forward([0])[1][0]
    for _ in range(100): n.step([0],0,.1); n.step([1],1,.1)
    assert n.forward([0])[1][0]>initial
    assert n.forward([0])[1][0]>.9 and n.forward([1])[1][1]>.9
    assert abs(sum(n.forward([0])[1])-1)<1e-10
    assert n.predict('unfamiliar',vocab)[0]=='unsupported'
    print('4 neural network checks passed.')

def main():
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['train','evaluate','predict','test']); p.add_argument('question',nargs='?'); p.add_argument('--epochs',type=int,default=3); p.add_argument('--threshold',type=float,default=.85); a=p.parse_args()
    if not 1<=a.epochs<=20 or not 0<=a.threshold<=1: p.error('Invalid epochs or threshold')
    if a.action=='test': selftest()
    elif a.action=='train': train(a.epochs)
    elif a.action=='evaluate': evaluate(a.threshold)
    else:
        if not a.question: p.error('Question required')
        n,s,_=restore(); print('Experimental intent and score:',n.predict(a.question,s['vocab'],a.threshold))
if __name__=='__main__': main()
