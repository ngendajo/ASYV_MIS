"""Offline version history for ASYV supervised classifier. Stop writers before use."""
import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from . import asyv_retrain as training

STORE = training.learning.STORE
ACTIVE = STORE / 'trained_version.json'
HISTORY = STORE / 'versions'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def validate(snap, require_approved=True):
    if not isinstance(snap, dict): raise ValueError('Invalid snapshot')
    version = snap.get('version', '')
    if not isinstance(version, str) or not re.fullmatch(r'[0-9a-f]{16}', version): raise ValueError('Invalid version ID')
    if training.digest({k:v for k,v in snap.items() if k!='version'})[:16] != version: raise ValueError('Snapshot checksum mismatch')
    if hashlib.sha256(training.BASE.read_bytes()).hexdigest()!=snap['base_sha256']: raise ValueError('Original dataset changed; rollback refused')
    review=snap['review']
    if not isinstance(review,dict) or training.digest(review)!=snap['approved_sha256']: raise ValueError('Invalid approved examples')
    if require_approved:
        current=training.approved()
        if any(current.get(q)!=k for q,k in review.items()): raise ValueError('Snapshot contains revoked or changed approvals; retrain instead')
    return version

def atomic(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='version-',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(data,f,indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally: Path(tmp).unlink(missing_ok=True)

def archive(snap):
    version=validate(snap,False)
    path=HISTORY/(version+'.json')
    if path.exists():
        if read(path)!=snap: raise ValueError('Conflicting archived version')
    else: atomic(path,snap)
    return version

def train():
    if ACTIVE.exists(): archive(read(ACTIVE))
    result=training.retrain()
    archive(read(ACTIVE))
    return result

def rollback(version):
    if not re.fullmatch(r'[0-9a-f]{16}',version): raise ValueError('Invalid version ID')
    snap=read(HISTORY/(version+'.json'))
    if validate(snap)!=version: raise ValueError('Wrong version in archive')
    # Reconstruct model first; do not activate an incompatible snapshot.
    model=training.model_for(snap['base_sha256'],json.dumps(snap['review'],sort_keys=True))
    if sum(model.docs.values())!=snap['examples'] or len(model.vocab)!=snap['features']: raise ValueError('Model statistics differ; rollback refused')
    if ACTIVE.exists(): archive(read(ACTIVE))
    atomic(ACTIVE,snap)
    return version

def versions():
    active=read(ACTIVE).get('version') if ACTIVE.exists() else None
    rows=[]
    for path in sorted(HISTORY.glob('*.json')):
        snap=read(path); version=validate(snap,False)
        rows.append({k:snap[k] for k in ('version','examples','added','features','intents')} | {'active':version==active})
    return rows

def evaluate():
    from . import asyv_evaluate
    snap=read(ACTIVE); version=validate(snap)
    # The existing evaluator rebuilds from current approvals; do not mislabel it
    # as an evaluation of a rolled-back subset.
    if snap['review']!=training.approved(): raise ValueError('Evaluator requires current approvals to equal active snapshot; retrain or evaluate separately')
    report=asyv_evaluate.evaluate()
    report['training_version']=version
    if read(ACTIVE)!=snap or training.approved()!=snap['review']: raise ValueError('Training state changed during evaluation')
    path=HISTORY/(version+'.evaluation.json')
    # Evaluation files live outside the snapshot glob.
    path=STORE/'evaluations'/(version+'.json')
    atomic(path,report)
    return str(path)

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='action',required=True)
    for action in ('archive','train','list','status','evaluate'): sub.add_parser(action)
    r=sub.add_parser('rollback'); r.add_argument('version')
    args=p.parse_args()
    try:
        if args.action=='archive': result=archive(read(ACTIVE))
        elif args.action=='train': result=train()
        elif args.action=='list': result=versions()
        elif args.action=='status':
            snap=read(ACTIVE); result={'version':validate(snap),'examples':snap['examples'],'added':snap['added'],'current_approvals':len(training.approved())}
        elif args.action=='evaluate': result=evaluate()
        else: result=rollback(args.version)
        print(json.dumps(result,indent=2))
    except (OSError,ValueError,KeyError,TypeError) as e: p.exit(1,'Version operation refused: '+str(e)+'\n')
if __name__=='__main__': main()
