import re
SUPPORTED = {
 'lfhs_assessments': {'class','grade','subject','sub-subject','assessment type'},
 'lfhs_notebooks': {'class','grade','subject','sub-subject'},
 'lfhs_hod': {'department'},
 'attendance': {'class','grade'}, 'family': {'family'}, 'leap_attendance': {'program'},
}
def parse(text):
    parts=text.split(';'); filters={}
    for part in parts[1:]:
        name,sep,value=part.partition('='); name=name.strip(); value=value.strip()
        if not sep or not value or name not in set().union(*SUPPORTED.values()) or name in filters:
            raise ValueError('Use one supported filter per semicolon, e.g. ; class=S4 MSI')
        filters[name]=value
    return parts[0].strip(),filters

def validate(key, filters):
    if set(filters)-SUPPORTED.get(key,set()):
        raise ValueError('This report does not support the requested filter. No broader report was executed.')

def norm(s): return ' '.join(s.casefold().replace('_',' ').split())

def classes(value,lo,hi,grade=False):
    from academics.models import AcademicClass
    q=AcademicClass.objects.filter(academic_year__start_date__lte=hi,academic_year__end_date__gte=lo).select_related('level_combination__level','level_combination__combination')
    ids=[c.pk for c in q if norm(c.level_combination.level.name if grade else c.name)==norm(value)]
    if not ids: raise ValueError('No matching class or academic level in the reporting period.')
    if not grade and len(ids)>1: raise ValueError('Class is ambiguous across academic years; choose a narrower period.')
    return ids

def exact(q,value):
    ids=list(q.filter(name__iexact=value).values_list('pk',flat=True)[:2])
    if len(ids)!=1: raise ValueError('Entity name is unknown or ambiguous. Use the exact registered name.')
    return ids[0]

def academic_items(q,key,filters,lo,hi):
    from django.db.models import Q
    from academics.models import Subject,SubSubject
    from lfhs_reports.models import TeacherReportItem
    from django.db.models.functions import Lower, Replace, Trim
    from django.db.models import Value
    for name,value in filters.items():
        if name=='department': continue
        if name=='assessment type':
            q=q.annotate(_type=Lower(Replace(Trim('title'),Value('_'),Value(' ')))).filter(_type=norm(value)); continue
        if name in ('class','grade'):
            path='academic_class_id__in'; v=classes(value,lo,hi,name=='grade')
        elif name=='subject': path='subject_id'; v=exact(Subject.objects.all(),value)
        elif name=='sub-subject':
            q=q.filter(class_sub_subject__sub_subject_id=exact(SubSubject.objects.all(),value)); continue
        else: raise ValueError('Unsupported academic filter.')
        # Combine class and subject on the same relationship below.
        if name in ('class','grade'):
            if '_class_ids' not in locals(): _class_ids=set(v)
            else: _class_ids &= set(v)
        else: _subject_id=v
    lookup={}
    if '_class_ids' in locals(): lookup['academic_class_id__in']=_class_ids
    if '_subject_id' in locals(): lookup['subject_id']=_subject_id
    if lookup:
        from academics.models import ClassSubject
        cs=ClassSubject.objects.filter(**lookup)
        condition=Q(class_subject__in=cs)
        if key=='lfhs_assessments' and 'sub-subject' not in filters:
            # EXISTS-style subquery avoids multiplying quantities through the M2M join.
            condition |= Q(pk__in=TeacherReportItem.objects.filter(assessment_class_subjects__in=cs).values('pk'))
        q=q.filter(condition)
    return q

def attendance(q,key,filters,lo,hi):
    from registry.models import Family,EPProgram
    for name,value in filters.items():
        if name in ('class','grade'): q=q.filter(academic_class_id__in=classes(value,lo,hi,name=='grade'))
        elif name=='family': q=q.filter(family_id=exact(Family.objects.all(),value))
        elif name=='program': q=q.filter(program_id=exact(EPProgram.objects.all(),value))
    return q

def label(filters): return ', '.join(f'{k}: {v}' for k,v in filters.items())
