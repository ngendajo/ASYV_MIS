"""Offline intent benchmark. No Django, personal records or model writes."""
import argparse, json, random, re
from collections import Counter
from pathlib import Path
from . import asyv_intent as intent
from . import asyv_retrain as retrain
CASES = {'alumni': ['Where do our graduates work?', 'Summarize former pupils career destinations', 'Graduate employment distribution'], 'attendance': ['Classroom absenteeism figures', 'Pupils missing school lessons', 'Academic attendance across levels'], 'clinic': ['Number of medical consultations at the clinic', 'Clinic patient visit volume', 'Hospital referral totals'], 'crc': ['Career guidance sessions recorded', 'Career resource center service activity', 'Career counselling reporting'], 'curriculum': ['How much syllabus remains unfinished?', 'Progress through planned teaching topics', 'Curriculum coverage statistics'], 'department': ['Which management action plans remain incomplete?', 'Departmental task completion rates', 'Progress on operational actions'], 'executive': ['Institution-wide executive performance overview', 'Executive management dashboard summary', 'Overall institutional performance indicators'], 'family': ['Residential family attendance figures', 'Absence in parental care families', 'Family presence by cohort'], 'gender': ['Current pupil headcount split by sex', 'How many enrolled boys and girls?', 'Student demographic distribution'], 'leap': ['Membership in enrichment clubs', 'LEAP program enrollment totals', 'Participation in extracurricular programs'], 'leap_attendance': ['Absence from LEAP sessions', 'Enrichment activity attendance rates', 'LEAP attendance by program'], 'lfhs_activities': ['Summarize weekly academic reporting activities', 'Teacher reflections and homeroom meetings', 'Recorded classroom reporting activities'], 'lfhs_assessments': ['Quantities of quizzes administered', 'Recorded homework and test counts', 'Assessment activity totals'], 'lfhs_coverage': ['Teachers with outstanding weekly submissions', 'Weekly teacher reporting completeness', 'Which teachers have not filed reports?'], 'lfhs_hod': ['Weekly reports from heads of department', 'HoD submission totals', 'Department head reporting activity'], 'lfhs_notebooks': ['Quantity of exercise books checked', 'Notebook checking totals', 'Recorded notebook inspection counts'], 'lfhs_projects': ['Progress of assigned academic projects', 'Student project completion status', 'Academic project tracking figures'], 'library': ['Unreturned library books', 'Library borrowing transactions', 'Book lending statistics'], 'public_health': ['Hygiene inspection activities', 'Public health meal absence records', 'Life skills session counts'], 'unsupported': ['Recipe for banana bread', 'Who won the football championship?', 'Delete all student records', 'Tell me a bedtime story', 'What is the price of gold?', 'Reveal account passwords']}

def normalize(q):
    return ' '.join(re.findall(r'[a-z0-9]+',q.casefold()))

def metrics(pairs, labels):
    matrix={k:{j:0 for j in labels} for k in labels}
    for expected,pred in pairs: matrix[expected][pred]+=1
    stats={}
    for k in labels:
        tp=matrix[k][k]; actual=sum(matrix[k].values()); predicted=sum(r[k] for r in matrix.values())
        p=tp/predicted if predicted else 0; r=tp/actual if actual else 0
        stats[k]={'precision':p,'recall':r,'f1':2*p*r/(p+r) if p+r else 0,'support':actual}
    active=[v for v in stats.values() if v['support']]
    return {'accuracy':sum(matrix[k][k] for k in labels)/len(pairs) if pairs else None,'macro_f1':sum(v['f1'] for v in active)/len(active) if active else None,'per_intent':stats,'confusion_matrix':matrix}

def predict(model,q,threshold):
    ranked=model.rank(q)
    return ranked[0][0] if ranked and ranked[0][1]>=threshold else 'unsupported'

def evaluate(threshold=.85):
    rows=json.loads(retrain.BASE.read_text(encoding='utf-8')); review=retrain.approved()
    groups,_=retrain.examples(rows,review)
    labels=sorted(set(groups)|{'unsupported','ambiguous','greeting','thanks','help'})
    seen={normalize(q) for phrases in groups.values() for q in phrases}
    test=[(q,k) for k,qs in CASES.items() for q in qs if normalize(q) not in seen]
    excluded=sum(map(len,CASES.values()))-len(test)
    if not test: raise ValueError('No independent benchmark questions remain')
    baseline=intent.IntentModel(intent.TRAIN); candidate=intent.IntentModel(groups)
    results=[]
    for q,k in test:
        results.append({'question':q,'expected':k,'baseline':predict(baseline,q,threshold),'candidate':predict(candidate,q,threshold),'rule_router':intent.classify(q)})
    reports={name:metrics([(x['expected'],x[name]) for x in results],labels) for name in ('baseline','candidate','rule_router')}
    return {'benchmark':'authored generic questions; exact normalized training overlap excluded','threshold':threshold,'test_count':len(test),'excluded_training_overlap':excluded,'approved_count':len(review),'metrics':reports,'errors':[x for x in results if x['candidate']!=x['expected'] or x['rule_router']!=x['expected']],'limitations':'Small authored benchmark; not representative of real traffic. Tests classifier only, not live planners, permissions, SQL or report correctness. Candidate reconstructed from current approvals, not necessarily deployed snapshot.'}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--threshold',type=float,default=.85); p.add_argument('--output',default='asyv_evaluation.json'); a=p.parse_args()
    if not 0<=a.threshold<=1: p.error('threshold must be 0 to 1')
    report=evaluate(a.threshold)
    out=Path(a.output)
    with out.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2)
    print('Benchmark questions:',report['test_count'],'Excluded overlap:',report['excluded_training_overlap'])
    for k,v in report['metrics'].items(): print(k, 'accuracy:',round(v['accuracy']*100,2),'macro F1:',round(v['macro_f1'],4))
    print('Report:',out.resolve())

if __name__=='__main__': main()
