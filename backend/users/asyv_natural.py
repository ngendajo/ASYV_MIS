"""Translate complete supported English patterns; never generate SQL."""
import re
from . import asyv_period

# Only complete phrases are accepted. Unrecognized constraints are not discarded.
RULES = {
    'lfhs_assessments': r'(?:assessment quantities by type|assessment counts by type|assessments by type|how many assessments(?: were recorded)?)',
    'lfhs_notebooks': r'(?:notebook checking quantities|notebook checks|how many notebooks were checked)',
    'lfhs_coverage': r'(?:teacher reporting coverage|teacher reporting completion|how many teachers (?:reported|have reported))',
    'lfhs_activities': r'(?:academic reporting activities|academic activity counts|academic reports overview)',
    'lfhs_hod': r'(?:hod reports by department|hod reporting by department|how many hod reports were recorded)',
    'lfhs_projects': r'(?:project progress|academic project status distribution)',
    'attendance': r'(?:school attendance by grade|class attendance by academic level|classroom attendance by grade)',
    'family': r'(?:family attendance by cohort|family attendance rates by cohort)',
    'leap_attendance': r'(?:leap attendance by program type|leap attendance rates by program type)',
    'leap': r'(?:leap participation by program type|leap enrollment by program type)',
    'clinic': r'(?:clinic activity|monthly clinic activity|clinic activity by month)',
    'public_health': r'(?:public health activity counts|public health activities by category)',
    'crc': r'(?:crc report items by category|career resource center report items by category)',
    'alumni': r'(?:alumni employment|alumni employment distribution)',
    'gender': r'(?:student population by gender|student gender distribution)',
    'curriculum': r'(?:curriculum completion|curriculum completion comparison)',
    'department': r'(?:departmental action completion|departmental action status)',
}
# Phase 13.1: ordinary attendance aliases
for _attendance_key, _attendance_aliases in {'attendance': 'school attendance|class attendance|classroom attendance|academic attendance|student attendance|attendance at school|school attendance rate|school attendance rates|class attendance rate|class attendance rates|recorded class attendance by academic level', 'family': 'family attendance|student life attendance|residential attendance|family attendance rate|family attendance rates|recorded family attendance by cohort', 'leap_attendance': 'leap attendance|leap attendance rate|leap attendance rates|recorded leap attendance by program type'}.items():
    RULES[_attendance_key] = "(?:" + RULES[_attendance_key] + "|" + _attendance_aliases + ")"

CLASS = r'(?:ey|s[456](?:\s+[a-z][a-z0-9]*(?:\s+[ab])?))'
SUBJECT = r'[a-z][a-z ]{1,55}'
TYPE = r'quiz|test|homework|assignment|midterm|project|exam|end of unit test|assessment|practical assessment|presentation'

def rewrite(text, prompts):
    # Phase 13.4: current student population aliases
    population_text = " ".join(text.strip().rstrip("?!. ").casefold().split())
    if "gender" in prompts and re.fullmatch('(?:how many (?:current |active |enrolled )?students(?: do we have| are there| are enrolled| do we currently have| are currently enrolled)?|(?:show |give me |what is |what is the )?(?:the )?(?:total (?:number of )?|number of )?(?:current |active |enrolled )?students(?: population| count)?|(?:show |give me )?(?:current |total )?student population(?: by gender)?|how many (?:boys and girls|girls and boys)(?: do we have| are enrolled)?)', population_text):
        return " ".join(prompts["gender"].casefold().split())
    if ';' in text: return text
    if text in (' '.join(p.casefold().split()) for p in prompts.values()): return text
    # Phase 8 routing normalization fix
    base, period = asyv_period.split(text.casefold())
    # No date means do not silently choose a scope; retain existing confirmation flow.
    if not period: return text
    key=None; filters={}
    m=re.fullmatch(r'how many (?P<subject>'+SUBJECT+r') assessments did (?P<class>'+CLASS+r') have',base)
    if m:
        key='lfhs_assessments'; filters={'class':m['class'],'subject':m['subject']}
    else:
        m=re.fullmatch(r'(?:show |give me )?(?P<type>'+TYPE+r') (?:assessment quantities|reports|counts) (?:for|in) (?P<class>'+CLASS+r')',base)
        if m: key='lfhs_assessments'; filters={'class':m['class'],'assessment type':m['type']}
    if key is None:
        m=re.fullmatch(r'(?:show )?(?:assessment quantities by type|assessments by type|notebook checking quantities|notebook checks) (?:for|in) (?P<class>'+CLASS+r')',base)
        if m:
            key='lfhs_notebooks' if 'notebook' in base else 'lfhs_assessments'; filters={'class':m['class']}
    if key is None:
        m=re.fullmatch(r'(?:show |give me |display )?(?:school|class|classroom|academic) attendance (?:for|in) (?P<class>'+CLASS+r')',base)
        if m: key='attendance'; filters={'class':m['class']}
    if key is None:
        m=re.fullmatch(r'(?:show |give me |display )?(?:school|class|classroom|academic) attendance (?:for|in) (ey|s[456])',base)
        if m: key='attendance'; filters={'grade':m[1]}
    if key is None:
        m=re.fullmatch(r'(?:show )?notebook checks (?:for|in) (s[456])',base)
        if m: key='lfhs_notebooks'; filters={'grade':m[1]}
    if key is None:
        stripped=re.sub(r'^(?:show|give me|display) ', '',base)
        matches=[k for k,v in RULES.items() if re.fullmatch(v,stripped)]
        if len(matches)==1: key=matches[0]
    if key not in prompts or key not in asyv_period.DATED: return text
    canonical,_=asyv_period.split(prompts[key].casefold())
    return canonical+' for '+period+''.join('; '+k+'='+v for k,v in filters.items())
