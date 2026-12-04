"""Versioned supervised Naive Bayes training; no database or external services."""
import hashlib
import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from . import asyv_learning as learning
from . import asyv_intent as intent

BASE = Path(intent.__file__).with_name('asyv_training_40000.json')

def approved():
    return {q:r['intent'] for q,r in learning.load().items() if r['state']=='approved'}

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=True).encode()).hexdigest()

def examples(rows, review):
    seen={}
    result={}
    for row in rows:
        q=learning.normalize(row['question']); k=row['intent']
        if q in seen and seen[q]!=k: raise ValueError('Conflicting original training labels')
        seen[q]=k
        result.setdefault(k,[]).append(row['question'])
    added=0
    for q,k in sorted(review.items()):
        if q in seen:
            if seen[q]!=k: raise ValueError('Approved example conflicts with original dataset: '+q)
            continue
        if k not in result or k not in learning.KEYS: raise ValueError('Invalid approved intent')
        result[k].append(q); added+=1
    return result,added

def retrain():
    raw=BASE.read_bytes(); rows=json.loads(raw); review=approved()
    if len(rows)!=40000: raise ValueError('Expected original 40000 rows')
    data,added=examples(rows,review)
    model=intent.IntentModel(data)
    snapshot={'base_sha256':hashlib.sha256(raw).hexdigest(),'approved_sha256':digest(review),'added':added,'examples':sum(model.docs.values()),'intents':len(model.docs),'features':len(model.vocab),'review':review}
    snapshot['version']=digest(snapshot)[:16]
    learning.STORE.mkdir(parents=True,exist_ok=True)
    (learning.STORE/'.gitignore').write_text('*\n',encoding='utf-8')
    path=learning.STORE/'trained_version.json'
    fd,tmp=tempfile.mkstemp(dir=learning.STORE,prefix='trained-',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(snapshot,f,indent=2)
        os.replace(tmp,path)
    finally: Path(tmp).unlink(missing_ok=True)
    return {k:v for k,v in snapshot.items() if k!='review'}

@lru_cache(maxsize=1)
def model_for(base_hash,review_json):
    raw=BASE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=base_hash: raise ValueError('Base changed; retrain')
    data,_=examples(json.loads(raw),json.loads(review_json))
    return intent.IntentModel(data)

def suggestion(text,allowed,prompts):
    # Suggestions only: never execute a guessed query or substitute another intent.
    try:
        q=learning.phrase(text)
        review=approved()
        snap=json.loads((learning.STORE/'trained_version.json').read_text(encoding='utf-8'))
        # Phase 21.4: older snapshots may use a still-approved subset.
        if digest(snap['review'])!=snap['approved_sha256']: return None
        if digest({k:v for k,v in snap.items() if k!='version'})[:16]!=snap['version']: return None
        if any(review.get(q)!=k for q,k in snap['review'].items()): return None
        review=snap['review']
        if not review: return None
        model=model_for(snap['base_sha256'],json.dumps(review,sort_keys=True))
        ranked=model.rank(q)
        if not ranked: return None
        k,score=ranked[0]
        if k not in allowed or k not in prompts or k not in learning.KEYS or score<0.85: return None
        if len(ranked)>1 and score-ranked[1][1]<0.35: return None
        words=set(intent.features(q))
        # Require strong resemblance to an approved aggregate example of this intent.
        if not any(label==k and words and len(words & set(intent.features(p)))/len(words | set(intent.features(p)))>=0.6 for p,label in review.items()): return None
        return dict(mode='live',message='Possible related report from supervised learning. Confirm its standard scope; your exact request has not been executed.',suggestions=[prompts[k]])
    except (OSError,ValueError,TypeError,KeyError,AttributeError): return None

if __name__=='__main__':
    print(json.dumps(retrain(),indent=2))
