"""Local, manually curated supervised aliases. No automatic chat logging."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

KEYS = frozenset('attendance gender curriculum department clinic leap alumni family public_health crc leap_attendance lfhs_coverage lfhs_activities lfhs_assessments lfhs_notebooks lfhs_hod lfhs_projects'.split())
STORE = Path(__file__).resolve().parents[1] / '.asyv_learning'

def normalize(s):
    return ' '.join(s.casefold().strip().rstrip('?.!').split())

def phrase(s):
    if not isinstance(s,str) or not 8 <= len(s.strip()) <= 160 or not re.fullmatch(r"[A-Za-z][A-Za-z '\-?.!]*",s.strip()):
        raise ValueError('Use a generic English question without numbers, IDs, or special characters.')
    s=normalize(s)
    if re.search(r'\b(passwords?|credentials?|delete|drop|update|insert|truncate|diagnosis|medical records?|who is|who are|named|called|list|names?|last|previous|next|yesterday|tomorrow|week|month|year|term|specific|each|per|only|except|without)\b',s):
        raise ValueError('Only generic aggregate aliases are permitted; no personal lookup, dates or custom filters.')
    return s

def load():
    path=STORE/'review.json'
    if not path.exists(): return {}
    data=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or len(data)>2000: raise ValueError('Invalid learning file')
    for q,r in data.items():
        if phrase(q)!=q or not isinstance(r,dict) or r.get('intent') not in KEYS or r.get('state') not in ('pending','approved','rejected'):
            raise ValueError('Invalid learning entry')
    return data

def save(data):
    STORE.mkdir(parents=True,exist_ok=True)
    (STORE/'.gitignore').write_text('*\n',encoding='utf-8')
    fd,p=tempfile.mkstemp(dir=STORE,prefix='review-',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(data,f,indent=2,sort_keys=True); f.write('\n')
        os.replace(p,STORE/'review.json')
    finally:
        Path(p).unlink(missing_ok=True)

def resolve(text, prompts, original, filters, spec):
    # Only the untouched question at the normal unsupported-report fallback.
    if filters or spec or text!=normalize(original): return None
    try:
        q=phrase(text); r=load().get(q,{})
        key=r.get('intent')
        if r.get('state')=='approved' and key in KEYS and key in prompts: return key
    except (OSError,ValueError,TypeError): pass
    return None

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='action',required=True)
    a=sub.add_parser('propose'); a.add_argument('question'); a.add_argument('intent',choices=sorted(KEYS))
    for cmd in ('approve','reject','remove'):
        sub.add_parser(cmd).add_argument('question')
    sub.add_parser('list'); sub.add_parser('export'); sub.add_parser('intents')
    a=p.parse_args()
    if a.action=='intents': print('\n'.join(sorted(KEYS))); return
    d=load()
    if a.action=='list': print(json.dumps(d,indent=2)); return
    if a.action=='export':
        STORE.mkdir(parents=True,exist_ok=True); (STORE/'.gitignore').write_text('*\n',encoding='utf-8')
        rows=[dict(question=q,intent=r['intent']) for q,r in sorted(d.items()) if r['state']=='approved']
        out=STORE/'approved_training.json'; out.write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8'); print(len(rows),'approved examples:',out); return
    q=phrase(a.question)
    if a.action=='propose':
        if q in d: raise SystemExit('Already exists; remove before proposing a different mapping.')
        if len(d)>=2000: raise SystemExit('Review queue full.')
        d[q]={'intent':a.intent,'state':'pending'}
    else:
        if q not in d: raise SystemExit('No such proposal.')
        if a.action=='remove': del d[q]
        else: d[q]['state']='approved' if a.action=='approve' else 'rejected'
    save(d); print(a.action,'complete:',q)

if __name__=='__main__': main()
