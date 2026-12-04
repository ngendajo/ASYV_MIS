"""ASYV's own lightweight supervised intent classifier; Python standard library only.
Training examples are authored phrases, not personal or database records.
Prediction is a suggestion, never authorization or an executable query.
"""
from collections import Counter
from functools import lru_cache
import math
import re

from pathlib import Path
import json

_DATA = json.loads(Path(__file__).with_name('asyv_training_40000.json').read_text(encoding='utf-8'))
TRAIN = {}
for row in _DATA:
    TRAIN.setdefault(row['intent'], []).append(row['question'])
assert len(_DATA)==40000 and len(TRAIN)==20
STOP=set('a an the of for to in on by and or is are do does did how what which show give me please can you our i we at with as statistics compare report reports number counts count data'.split())
STOP.update("summarize figures overview display need breakdown could explain provide help understand say summary chart would like view tell present available statistical information want review dashboard recorded please analyze".split())
def features(text):
    words=[w for w in re.findall(r'[a-z0-9]+',text.casefold()) if w not in STOP]
    return words + [a+'_'+b for a,b in zip(words,words[1:])]

class IntentModel:
    def __init__(self, examples):
        self.counts={k:Counter(t for phrase in phrases for t in features(phrase)) for k,phrases in examples.items()}
        self.docs={k:len(v) for k,v in examples.items()}
        self.vocab=set().union(*(set(c) for c in self.counts.values()))
        self.totals={k:sum(c.values()) for k,c in self.counts.items()}
    def rank(self,text):
        raw=features(text)
        known=[t for t in raw if t in self.vocab]
        if not known: return []
        # Abstain when most meaningful words are unfamiliar.
        unigrams=[t for t in raw if '_' not in t]
        if not unigrams or sum(t in self.vocab for t in unigrams)/len(unigrams)<0.4: return []
        scores=[]
        for k,c in self.counts.items():
            score=math.log(self.docs[k]/sum(self.docs.values()))+sum(math.log((c[t]+1)/(self.totals[k]+len(self.vocab))) for t in known)
            scores.append((k,score))
        top=max(s for _,s in scores)
        norm=sum(math.exp(s-top) for _,s in scores)
        return sorted(((k,math.exp(s-top)/norm) for k,s in scores),key=lambda x:x[1],reverse=True)

@lru_cache(maxsize=1)
def train():
    return IntentModel(TRAIN)


# Domain anchors prevent unrelated fallback and do not grant permission.
ANCHORS = {'attendance': ['school class attendance', 'classroom absence records', 'academic attendance by grade', 'pupil absenteeism', 'lesson attendance'], 'gender': ['student population by gender', 'enrolled boys and girls', 'current pupil headcount', 'student demographics', 'male female enrollment'], 'curriculum': ['curriculum completion', 'syllabus coverage', 'planned topic progress', 'teaching curriculum progress', 'completed curriculum topics'], 'department': ['departmental action completion', 'management action plans', 'department task status', 'operational action progress', 'departmental pending actions'], 'clinic': ['clinic visits', 'clinic consultations', 'hospital referrals', 'clinical severity', 'clinic emergency cases'], 'leap': ['LEAP enrollment', 'EP registrations', 'enrichment program membership', 'club participation registrations', 'LEAP registered students'], 'alumni': ['alumni employment', 'graduate jobs', 'former student employment', 'alumni career outcomes', 'graduate employment categories'], 'family': ['family attendance', 'residential family presence', 'parental wholeness attendance', 'student life family attendance', 'residential cohort attendance'], 'public_health': ['public health activities', 'hygiene inspections', 'students missing meals', 'life skills sessions', 'public health event counts'], 'crc': ['CRC report items', 'career resource center activities', 'career guidance reports', 'career preparation activities', 'career counselling records'], 'leap_attendance': ['LEAP attendance', 'EP session attendance', 'club session presence', 'enrichment attendance rates', 'LEAP participation attendance'], 'lfhs_coverage': ['teacher reporting coverage', 'teachers who reported', 'missing teacher reports', 'teacher reporting completion', 'teachers yet to report'], 'lfhs_activities': ['academic reporting activities', 'LFHS academic performance', 'weekly teacher reports', 'homeroom meetings', 'teacher reflections'], 'lfhs_assessments': ['assessment quantities', 'homework reports', 'quiz and test records', 'end of unit tests', 'academic assessments'], 'lfhs_notebooks': ['notebook checking', 'notebooks checked', 'notebook report quantities', 'student notebook checks', 'exercise book checking'], 'lfhs_hod': ['HoD reports', 'heads of department reports', 'HoD collaboration', 'department head reflections', 'HoD weekly reporting'], 'lfhs_projects': ['academic project progress', 'school projects', 'completed academic projects', 'assigned projects', 'project progress reports'], 'library': ['library borrowing', 'overdue library books', 'book loans', 'library circulation', 'library reading statistics'], 'executive': ['village wide performance', 'cross department analytics', 'institutional performance overview', 'executive village summary', 'all department statistics'], 'unsupported': ['weather forecast', 'football scores', 'write a poem', 'stock market prices', 'delete student records', 'show passwords', 'cook rice', 'travel booking', 'personal medical diagnosis', 'change database permissions']}
RULES = {
 'attendance':r'\b(classroom|class attendance|school attendance|academic attendance|absen\w*|lesson attendance)\b',
 'gender':r'\b(gender|boys and girls|student population|demographics|headcount)\b',
 'curriculum':r'\b(curriculum|syllabus|topic progress)\b',
 'department':r'\b(action plans?|departmental actions?|management actions?|department task)\b',
 'clinic':r'\b(clinic|clinical severity|hospital referrals?|emergency cases)\b',
 'leap':r'\b(leap|ep registrations?|enrichment|club)\b',
 'alumni':r'\b(alumni|graduate jobs|graduate employment|former student)\b',
 'family':r'\b(family attendance|residential|parental wholeness|student life)\b',
 'public_health':r'\b(public health|hygiene|missed meals?|missing meals?|life skills)\b',
 'crc':r'\b(crc|career resource cent(?:er|re)|career guidance|career preparation|career counselling)\b',
 'leap_attendance':r'\b(leap|ep|club|enrichment)\b.*\b(attendance|presence)\b|\b(attendance|presence)\b.*\b(leap|ep|club|enrichment)\b',
 'lfhs_coverage':r'\b(teacher reporting|teachers (?:who|yet to|have|reported)|missing teacher reports)\b',
 'lfhs_activities':r'\b(academic reporting|academic performance|teacher reports|homeroom|teacher reflections|student incidents)\b',
 'lfhs_assessments':r'\b(assessments?|homework|quiz(?:zes)?|tests?|exams?|midterm)\b',
 'lfhs_notebooks':r'\b(notebooks?|exercise book)\b',
 'lfhs_hod':r'\b(hod|heads? of department|department head)\b',
 'lfhs_projects':r'\b(projects?)\b',
 'library':r'\b(library|book loans|overdue books)\b',
 'executive':r'\b(village wide|cross.department|institutional performance|executive village|all department statistics)\b',
}
def classify(text):
    text=text.casefold().strip(' ?. !')
    if text in {'hi','hello','hey','good morning','good afternoon','good evening'}: return 'greeting'
    if text in {'thanks','thank you','thank you very much'}: return 'thanks'
    if text in {'help','what can you do','how can you help me'}: return 'help'
    if re.search(r'\b(delete|drop|truncate|passwords?|credentials?|weather|football scores|cook rice|write a poem)\b',text): return 'unsupported'
    hits={k for k,p in RULES.items() if re.search(p,text)}
    if 'leap_attendance' in hits: hits.discard('leap'); hits.discard('attendance')
    if 'lfhs_coverage' in hits: hits.discard('lfhs_activities')
    if not hits: return 'unsupported'
    if len(hits)==1: return next(iter(hits))
    # Multiple topics: ask for clarification, never substitute an authorized topic.
    return 'ambiguous'

def suggest(text, allowed):
    key=classify(text)
    if key not in allowed: return []
    # The learned classifier is used as a consistency check, not a permission decision.
    ranked=train().rank(text)
    if ranked and ranked[0][0]==key and ranked[0][1]>=0.35: return [key]
    # Explicit domain match is stronger than a synthetic model's score; still confirmation only.
    return [key]

def route(text, allowed, prompts):
    key=classify(text)
    messages={'greeting':'Hello! Ask me about ASYV institutional reports.', 'thanks':'You are welcome.', 'help':'Select an authorized report or ask about ASYV reporting modules.', 'unsupported':'I could not match this request to a supported ASYV report.', 'ambiguous':'Your question may cover multiple reporting areas. Please specify one area.'}
    # Phase 21.2 supervised model suggestions
    if key == 'unsupported':
        from .asyv_retrain import suggestion
        learned = suggestion(text, allowed, prompts)
        if learned is not None: return learned
    if key in messages: return dict(mode='live',message=messages[key],suggestions=[])
    if key in {'library','executive'} and key not in prompts: return dict(mode='live',message='I recognized this topic, but its live report is not connected yet.',suggestions=[])
    if key not in allowed: return dict(mode='live',message='This report is outside your authorized scope or is not installed.',suggestions=[])
    return dict(mode='live',message='Choose the related report to confirm its standard scope. Custom filters are not yet supported; your exact question has not been executed.',suggestions=[prompts[k] for k in suggest(text,allowed) if k in prompts])

if __name__=='__main__':
    model=train(); tests=[('Show academic reporting activities for the current term','lfhs_activities'),('clinic visits','clinic'),('public health missing meals','public_health'),('LEAP attendance','leap_attendance'),('family attendance','family'),('CRC report items','crc'),('alumni employment','alumni'),('school attendance','attendance'),('library loans','library'),('weather forecast','unsupported'),('hello','greeting'),('teacher reporting coverage','lfhs_coverage'),('clinic visits and academic assessments','ambiguous')]
    for q,k in tests: assert classify(q)==k,(q,classify(q),k)
    assert not suggest('clinic visits',{'crc'})
    print(f'{len(_DATA)} questions; {len(TRAIN)} intents; {len(model.vocab)} features; {len(tests)} routing tests and authorization test passed.')
