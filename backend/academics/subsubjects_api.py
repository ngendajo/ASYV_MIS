"""Class-specific sub-subject allocation, staffing, progress and reporting.

Uses the original TopicProgress table so parent totals never double-count topics.
"""
from datetime import date, timedelta
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils.dateparse import parse_date
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from . import models as m
from .api import leader


def deny(message):
    raise serializers.ValidationError({'detail': message})


def active_assignment(user, css, when):
    return m.SubSubjectAssignment.objects.filter(
        class_sub_subject=css, teacher=user, start_date__lte=when
    ).filter(Q(end_date__isnull=True) | Q(end_date__gte=when)).exists()


def permitted(user, css, when=None):
    return leader(user) or active_assignment(user, css, when or date.today())


def require_leader(user):
    if not leader(user): deny('Academic administrator permission required.')


def find_css(pk):
    try: return m.ClassSubSubject.objects.select_related('sub_subject','class_subject__curriculum','class_subject__academic_class').get(pk=pk)
    except (m.ClassSubSubject.DoesNotExist, ValueError, TypeError): deny('Unknown class sub-subject.')


def parse_day(raw, field):
    value = parse_date(str(raw)) if raw else None
    if not value: deny(f'{field} must be YYYY-MM-DD.')
    return value


def save_or_error(obj):
    try: obj.save()
    except DjangoValidationError as exc: raise serializers.ValidationError(getattr(exc,'message_dict', {'detail':exc.messages}))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def catalogue(request):
    """Paginated master sub-subjects, without exposing numeric IDs as visible labels."""
    qs = m.SubSubject.objects.select_related('parent_subject').order_by('parent_subject__name','name','pk')
    if not leader(request.user):
        qs=qs.filter(classsubsubject__assignments__teacher=request.user).distinct()
    if request.query_params.get('parent_subject'):
        qs=qs.filter(parent_subject_id=request.query_params['parent_subject'])
    term=request.query_params.get('q','').strip()
    if term: qs=qs.filter(Q(name__icontains=term)|Q(parent_subject__name__icontains=term))
    page=max(1,int(request.query_params.get('page',1)))
    size=30
    rows=qs[(page-1)*size:page*size]
    return Response({'count':qs.count(),'next':page+1 if page*size<qs.count() else None,'results':[
        {'id':x.id,'name':x.name,'parent_subject':x.parent_subject_id,'parent_subject_name':x.parent_subject.name,'is_active':x.is_active} for x in rows
    ]})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_sub_subject(request):
    require_leader(request.user)
    name=str(request.data.get('name','')).strip()
    if not name: deny('Name is required.')
    obj=m.SubSubject(parent_subject_id=request.data.get('parent_subject'),name=name,
                     code=str(request.data.get('code','')).strip())
    save_or_error(obj)
    return Response({'id':obj.pk,'name':obj.name},status=201)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def activate_sub_subject(request):
    require_leader(request.user)
    obj=m.ClassSubSubject(class_subject_id=request.data.get('class_subject'), sub_subject_id=request.data.get('sub_subject'))
    save_or_error(obj)
    return Response({'id':obj.pk},status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def class_sub_subjects(request):
    q=m.ClassSubSubject.objects.select_related('sub_subject','class_subject__subject','class_subject__academic_class')
    if request.query_params.get('class_subject'):
        q=q.filter(class_subject_id=request.query_params['class_subject'])
    if not leader(request.user):
        q=q.filter(assignments__teacher=request.user).distinct()
    rows=[]
    for x in q.order_by('pk')[:300]:
        rows.append({'id':x.pk,'name':x.sub_subject.name,'parent_subject':x.class_subject.subject.name,
                     'class_subject':x.class_subject_id,'class_name':x.class_subject.academic_class.name,
                     'allocated_topics':x.topic_allocations.count(),'is_active':x.is_active})
    return Response({'results':rows})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def allocate_topics(request):
    require_leader(request.user)
    css=find_css(request.data.get('class_sub_subject'))
    topic_ids=request.data.get('topic_ids',[])
    if not isinstance(topic_ids,list) or not topic_ids or len(topic_ids)>500:
        deny('Provide a list of 1–500 topic IDs.')
    try: ids=set(int(x) for x in topic_ids)
    except (ValueError,TypeError): deny('Invalid topic IDs.')
    with transaction.atomic():
        m.ClassSubject.objects.select_for_update().get(pk=css.class_subject_id)
        topics=list(m.CurriculumTopic.objects.filter(pk__in=ids,unit__curriculum=css.class_subject.curriculum))
        if len(topics)!=len(ids): deny('Some topics are not in the parent curriculum.')
        added=0
        for topic in topics:
            existing=m.SubSubjectTopicAllocation.objects.filter(class_sub_subject__class_subject=css.class_subject,topic=topic).first()
            if existing:
                if existing.class_sub_subject_id != css.id: deny(f'Topic {topic.title} is already owned by another sub-subject.')
                continue
            obj=m.SubSubjectTopicAllocation(class_subject=css.class_subject,class_sub_subject=css,topic=topic)
            save_or_error(obj)
            added+=1
    return Response({'added':added,'total_selected':len(ids)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assign_sub_teacher(request):
    require_leader(request.user)
    css=find_css(request.data.get('class_sub_subject'))
    teacher_id=request.data.get('teacher')
    role=request.data.get('role','lead')
    start=parse_day(request.data.get('start_date'),'start_date')
    if role not in ('lead','co'): deny('Role must be lead or co.')
    with transaction.atomic():
        m.ClassSubSubject.objects.select_for_update().get(pk=css.pk)
        current=list(m.SubSubjectAssignment.objects.select_for_update().filter(class_sub_subject=css,end_date__isnull=True))
        if any(str(x.teacher_id)==str(teacher_id) for x in current): deny('Teacher already assigned.')
        if role=='lead':
            previous=next((x for x in current if x.role=='lead'),None)
            if previous:
                reason=str(request.data.get('reason','')).strip()
                if not reason or start<=previous.start_date: deny('Replacement reason and a later start date are required.')
                previous.end_date=start-timedelta(days=1)
                previous.end_reason=reason
                save_or_error(previous)
        obj=m.SubSubjectAssignment(class_sub_subject=css,teacher_id=teacher_id,role=role,
                                   start_date=start,created_by=request.user)
        save_or_error(obj)
    return Response({'id':obj.pk},status=201)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def end_sub_teacher(request):
    require_leader(request.user)
    with transaction.atomic():
        try: obj=m.SubSubjectAssignment.objects.select_for_update().get(pk=request.data.get('assignment'),end_date__isnull=True)
        except m.SubSubjectAssignment.DoesNotExist: deny('Unknown or closed teacher assignment.')
        end=parse_day(request.data.get('end_date'),'end_date')
        reason=str(request.data.get('reason','')).strip()
        if not reason: deny('End reason is required.')
        obj.end_date=end
        obj.end_reason=reason
        save_or_error(obj)
    return Response({'closed_assignment':obj.pk})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_sub_progress(request):
    css=find_css(request.data.get('class_sub_subject'))
    if not permitted(request.user,css): deny('You are not assigned to this sub-subject.')
    topic_id=request.data.get('topic')
    if not m.SubSubjectTopicAllocation.objects.filter(class_sub_subject=css,topic_id=topic_id).exists():
        deny('Topic is not allocated to this sub-subject.')
    status_value=request.data.get('status')
    if status_value not in m.TopicProgress.Status.values: deny('Invalid status.')
    start=parse_date(str(request.data.get('start_date'))) if request.data.get('start_date') else None
    done=parse_date(str(request.data.get('completed_date'))) if request.data.get('completed_date') else None
    with transaction.atomic():
        m.ClassSubject.objects.select_for_update().get(pk=css.class_subject_id)
        progress,_=m.TopicProgress.objects.select_for_update().get_or_create(
            class_subject=css.class_subject,topic_id=topic_id,defaults={'updated_by':request.user})
        before=(progress.status,progress.start_date,progress.completed_date)
        progress.status=status_value
        progress.start_date=start
        progress.completed_date=done
        progress.remarks=str(request.data.get('remarks',''))
        progress.updated_by=request.user
        save_or_error(progress)
        m.TopicProgressHistory.objects.create(progress=progress,status_before=before[0],status_after=progress.status,
            start_date_before=before[1],start_date_after=progress.start_date,
            completed_date_before=before[2],completed_date_after=progress.completed_date,
            changed_by=request.user,remarks=progress.remarks)
    return Response({'id':progress.pk,'status':progress.status})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def record_sub_activity(request):
    css=find_css(request.data.get('class_sub_subject'))
    when=parse_day(request.data.get('teaching_date'),'teaching_date')
    if not permitted(request.user,css,when): deny('You are not assigned for this teaching date.')
    topic_ids=request.data.get('topic_ids',[])
    try: ids=set(int(i) for i in topic_ids)
    except (ValueError,TypeError): deny('Invalid topic list.')
    if len(ids)>100: deny('Too many topics in one activity.')
    owned=set(m.SubSubjectTopicAllocation.objects.filter(class_sub_subject=css,topic_id__in=ids).values_list('topic_id',flat=True))
    if owned!=ids: deny('All topics must belong to this sub-subject.')
    participant_ids=request.data.get('teacher_ids') or [request.user.pk]
    try: participant_ids=set(int(x) for x in participant_ids)
    except (TypeError,ValueError): deny('Invalid teacher list.')
    if not participant_ids: deny('At least one participating teacher required.')
    for teacher_id in participant_ids:
        if not m.SubSubjectAssignment.objects.filter(class_sub_subject=css,teacher_id=teacher_id,start_date__lte=when).filter(Q(end_date__isnull=True)|Q(end_date__gte=when)).exists():
            deny('All participating teachers must have assignments on the teaching date.')
    with transaction.atomic():
        item=m.TeachingActivity(class_subject=css.class_subject,class_sub_subject=css,term_id=request.data.get('term'),
            teaching_date=when,periods_delivered=int(request.data.get('periods_delivered',1)),
            title=str(request.data.get('title','')).strip(),notes=str(request.data.get('notes','')),
            recorded_by=request.user)
        save_or_error(item)
        for teacher_id in participant_ids:
            m.TeachingActivityParticipant.objects.create(activity=item,teacher_id=teacher_id,periods_contributed=item.periods_delivered)
        for topic_id in ids:
            m.TeachingActivityTopic.objects.create(activity=item,topic_id=topic_id)
    return Response({'id':item.pk},status=201)


def counted(topic_ids, cs):
    statuses=dict(m.TopicProgress.objects.filter(class_subject=cs,topic_id__in=topic_ids).values_list('topic_id','status'))
    complete=sum(statuses.get(i)=='completed' for i in topic_ids)
    underway=sum(statuses.get(i)=='in_progress' for i in topic_ids)
    return {'total':len(topic_ids),'completed':complete,'in_progress':underway,
            'not_started':len(topic_ids)-complete-underway,
            'percent':round(100*complete/len(topic_ids),2) if topic_ids else None}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def sub_coverage(request):
    css=find_css(request.query_params.get('class_sub_subject'))
    if not permitted(request.user,css): deny('Not authorized to see this sub-subject.')
    ids=list(css.topic_allocations.values_list('topic_id',flat=True))
    summary=counted(ids,css.class_subject)
    delivered=m.TeachingActivity.objects.filter(class_sub_subject=css).aggregate(s=Sum('periods_delivered'))['s'] or 0
    summary.update({'name':css.sub_subject.name,'class_sub_subject':css.pk,'parent_subject':css.class_subject.subject.name,
                    'delivered_periods':delivered,'topics':[]})
    progress=dict(m.TopicProgress.objects.filter(class_subject=css.class_subject,topic_id__in=ids).values_list('topic_id','status'))
    for topic in m.CurriculumTopic.objects.filter(pk__in=ids).select_related('unit').order_by('unit__number','number'):
        summary['topics'].append({'id':topic.pk,'unit':topic.unit.title,'title':topic.title,
                                  'status':progress.get(topic.pk,'not_started')})
    return Response(summary)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def parent_coverage(request):
    try: cs=m.ClassSubject.objects.select_related('subject','curriculum').get(pk=request.query_params.get('class_subject'))
    except m.ClassSubject.DoesNotExist: deny('Unknown class subject.')
    if not leader(request.user) and not m.SubSubjectAssignment.objects.filter(class_sub_subject__class_subject=cs,teacher=request.user).exists() and not m.TeachingAssignment.objects.filter(class_subject=cs,teacher=request.user).exists():
        deny('Not authorized to view the subject.')
    all_ids=list(m.CurriculumTopic.objects.filter(unit__curriculum=cs.curriculum).values_list('id',flat=True))
    result=counted(all_ids,cs)
    allocated=set(m.SubSubjectTopicAllocation.objects.filter(class_sub_subject__class_subject=cs).values_list('topic_id',flat=True))
    result['unallocated_count']=len(set(all_ids)-allocated)
    result['unallocated_topics']=list(m.CurriculumTopic.objects.filter(pk__in=set(all_ids)-allocated).values('id','title'))
    result['sub_subjects']=[]
    for css in m.ClassSubSubject.objects.filter(class_subject=cs).select_related('sub_subject'):
        ids=list(css.topic_allocations.values_list('topic_id',flat=True))
        result['sub_subjects'].append({'id':css.pk,'name':css.sub_subject.name,**counted(ids,cs)})
    result['delivered_periods']=m.TeachingActivity.objects.filter(class_subject=cs).aggregate(s=Sum('periods_delivered'))['s'] or 0
    result['parent_subject']=cs.subject.name
    return Response(result)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def class_subject_roster(request):
    """Class -> parent subjects -> active sub-subjects -> active teachers. No FK IDs needed for display."""
    class_id=request.query_params.get('academic_class')
    if not class_id or not str(class_id).isdigit():
        deny('academic_class is required.')
    classroom=m.AcademicClass.objects.filter(pk=class_id).first()
    if not classroom:
        return Response({'detail':'Class not found.'}, status=404)
    qs=m.ClassSubject.objects.filter(academic_class=classroom).select_related('subject').prefetch_related(
        'sub_subjects__sub_subject','sub_subjects__assignments__teacher', 'assignments__teacher'
    ).order_by('subject__name')
    if not leader(request.user):
        qs=qs.filter(Q(assignments__teacher=request.user,assignments__end_date__isnull=True) |
                     Q(sub_subjects__assignments__teacher=request.user,sub_subjects__assignments__end_date__isnull=True)).distinct()
    result=[]
    for cs in qs:
        children=[]
        for sub in cs.sub_subjects.all():
            if not sub.is_active or not sub.sub_subject.is_active: continue
            teachers=[{'id':a.teacher_id,'name':a.teacher.names,'role':a.role,'start_date':a.start_date.isoformat()}
                      for a in sub.assignments.all() if a.end_date is None]
            if not leader(request.user) and not any(t['id']==request.user.pk for t in teachers): continue
            children.append({'id':sub.id,'name':sub.sub_subject.name,'teachers':teachers})
        # Parent teachers only for UNSPLIT subjects. Existing parent assignments remain historically stored.
        parent_teachers=[] if children else [
            {'id':a.teacher_id,'name':a.teacher.names,'role':a.role}
            for a in cs.assignments.all() if a.end_date is None
        ]
        result.append({'class_subject':cs.id,'subject':cs.subject.name,'has_sub_subjects':bool(children),
                       'sub_subjects':children,'teachers':parent_teachers})
    return Response({'results':result})
