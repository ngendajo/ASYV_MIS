"""ASYV MIS academic API â€” merged existing API and sub-subject update.

Retains historical enrollment, assignment, teaching and coverage workflows.
Requires the sub-subject models and relationships in the academic models.
"""

from datetime import date
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils.dateparse import parse_date
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from . import models as m
from registry.models import StudentProfile

# Only authorized academic leaders may modify structures or view school-wide data.
# Map these Django groups to your local permission model in production.
ACADEMIC_LEADERS = ('Academic Leaders', 'School Administrators', 'System Administrators')
def leader(user):
    return bool(user.is_authenticated and (user.is_superuser or user.groups.filter(name__in=ACADEMIC_LEADERS).exists()))

def active_teacher(user, class_subject, on_date=None):
    d = on_date or date.today()
    return m.TeachingAssignment.objects.filter(class_subject=class_subject, teacher=user, start_date__lte=d).filter(Q(end_date__isnull=True) | Q(end_date__gte=d)).exists()

def allowed(user, class_subject, on_date=None):
    d = on_date or date.today()
    return (leader(user) or active_teacher(user, class_subject, d) or
            m.SubSubjectAssignment.objects.filter(class_sub_subject__class_subject=class_subject, teacher=user, start_date__lte=d).filter(Q(end_date__isnull=True)|Q(end_date__gte=d)).exists())

def require_leader(user):
    if not leader(user):
        raise serializers.ValidationError({'permission': 'Academic leader permission required.'})

def require_teacher(user, cs, on_date=None):
    if not allowed(user, cs, on_date):
        raise serializers.ValidationError({'permission': 'You are not assigned to this class subject on this date.'})

class FullSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        candidate = self.instance or self.Meta.model()
        for key, value in attrs.items():
            setattr(candidate, key, value)
        try:
            candidate.full_clean(exclude=[f.name for f in candidate._meta.fields if f.name in ('recorded_by', 'created_by') and not getattr(candidate, f.attname, None)])
        except DjangoValidationError as e:
            raise serializers.ValidationError(getattr(e, 'message_dict', {'detail': e.messages}))
        return attrs

def make_serializer(model, read_only=()):
    meta = type('Meta', (), {'model': model, 'fields': '__all__', 'read_only_fields': read_only})
    return type(model.__name__ + 'Serializer', (FullSerializer,), {'Meta': meta})

SOURCES = {
    'level-combinations': m.LevelCombination,
    'classes': m.AcademicClass,
    'subjects': m.Subject,
    'sub-subjects': m.SubSubject,
    'class-sub-subjects': m.ClassSubSubject,
    'sub-topic-allocations': m.SubSubjectTopicAllocation,
    'sub-teacher-assignments': m.SubSubjectAssignment,
    'curricula': m.Curriculum,
    'combination-subjects': m.CombinationSubject,
    'class-subjects': m.ClassSubject,
    'units': m.CurriculumUnit,
    'topics': m.CurriculumTopic,
    'enrollments': m.ClassEnrollment,
    'enrollment-events': m.ClassEnrollmentEvent,
    'assignments': m.TeachingAssignment,
    'activities': m.TeachingActivity,
    'participants': m.TeachingActivityParticipant,
    'activity-topics': m.TeachingActivityTopic,
    'progress': m.TopicProgress,
    'history': m.TopicProgressHistory,
}

class RecordViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    lookup_field = 'pk'
    page_size = 30
    def model(self): return SOURCES[self.kwargs['resource']]
    def get_serializer_class(self):
        ro = ('created_by', 'created_at') if self.model() == m.TeachingAssignment else ()
        return make_serializer(self.model(), ro)
    def get_queryset(self):
        model = self.model()
        qs = model.objects.all().order_by('pk')
        for key in ('academic_year', 'academic_class', 'class_subject', 'curriculum', 'level_combination', 'subject', 'unit', 'grade', 'teacher', 'student'):
            if key in [field.name for field in model._meta.fields] and self.request.query_params.get(key):
                qs = qs.filter(**{key + '_id': self.request.query_params[key]})
        if model == m.AcademicClass and self.request.query_params.get('academic_year'):
            qs = qs.filter(academic_year_id=self.request.query_params['academic_year'])
        if model == m.ClassSubject and self.request.query_params.get('academic_year'):
            qs = qs.filter(academic_class__academic_year_id=self.request.query_params['academic_year'])
        if model == m.TopicProgress and self.request.query_params.get('class_subject'):
            qs = qs.filter(class_subject_id=self.request.query_params['class_subject'])
        if not leader(self.request.user):
            u = self.request.user
            if model == m.ClassSubSubject:
                qs = qs.filter(assignments__teacher=u, assignments__end_date__isnull=True).distinct()
            elif model == m.SubSubjectAssignment:
                qs = qs.filter(teacher=u)
            elif model == m.SubSubjectTopicAllocation:
                qs = qs.filter(class_sub_subject__assignments__teacher=u, class_sub_subject__assignments__end_date__isnull=True).distinct()
            elif model == m.ClassSubject:
                qs = qs.filter(Q(assignments__teacher=u, assignments__end_date__isnull=True)|Q(sub_subjects__assignments__teacher=u, sub_subjects__assignments__end_date__isnull=True)).distinct()
            elif model == m.AcademicClass:
                qs = qs.filter(Q(class_subjects__assignments__teacher=u, class_subjects__assignments__end_date__isnull=True)|Q(class_subjects__sub_subjects__assignments__teacher=u, class_subjects__sub_subjects__assignments__end_date__isnull=True)).distinct()
            elif model == m.TeachingAssignment:
                qs = qs.filter(teacher=u)
            elif model in (m.TopicProgress, m.TeachingActivity):
                qs = qs.filter(Q(class_subject__assignments__teacher=u, class_subject__assignments__end_date__isnull=True)|Q(class_subject__sub_subjects__assignments__teacher=u, class_subject__sub_subjects__assignments__end_date__isnull=True)).distinct()
            elif model in (m.ClassEnrollment, m.ClassEnrollmentEvent, m.TeachingActivityParticipant, m.TeachingActivityTopic, m.TopicProgressHistory):
                # These datasets may contain sensitive student/teacher records.
                qs = qs.none()
        return qs
    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        size = min(max(int(request.query_params.get('page_size', 30)), 1), 30)
        page = max(int(request.query_params.get('page', 1)), 1)
        count = qs.count()
        rows = qs[(page-1)*size:page*size]
        model = self.model()
        data = self.get_serializer(rows, many=True).data

        if model == m.ClassSubject:
            rich_rows = rows.select_related('academic_class__level_combination__level', 'academic_class__level_combination__combination', 'subject', 'curriculum')
            data = []
            for obj in rich_rows:
                item = self.get_serializer(obj).data
                item['class_name'] = str(obj.academic_class)
                item['subject_name'] = obj.subject.name
                item['curriculum_title'] = (
                        obj.curriculum.title
                        if obj.curriculum_id and obj.curriculum
                        else 'Curriculum not assigned'
                    )
                item['label'] = f"{obj.academic_class} Â· {obj.subject.name}"
                data.append(item)

        elif model == m.TeachingAssignment:
            rich_rows = rows.select_related(
                'teacher',
                'class_subject__subject',
                'class_subject__academic_class__level_combination__level',
                'class_subject__academic_class__level_combination__combination',
            )
            data = []
            for obj in rich_rows:
                item = self.get_serializer(obj).data
                class_name = str(obj.class_subject.academic_class)
                subject_name = obj.class_subject.subject.name
                item['class_name'] = class_name
                item['subject_name'] = subject_name
                item['class_subject_label'] = f"{class_name} Â· {subject_name}"
                item['teacher_name'] = getattr(obj.teacher, 'names', str(obj.teacher))
                data.append(item)

        elif model == m.ClassSubSubject:
            rich_rows = rows.select_related(
                'sub_subject',
                'class_subject__subject',
                'class_subject__academic_class__level_combination__level',
                'class_subject__academic_class__level_combination__combination',
            )
            data = []
            for obj in rich_rows:
                item = self.get_serializer(obj).data
                item['class_name'] = str(obj.class_subject.academic_class)
                item['subject_name'] = obj.class_subject.subject.name
                item['sub_subject_name'] = obj.sub_subject.name
                item['label'] = f"{obj.class_subject.academic_class} Â· {obj.class_subject.subject.name} â†’ {obj.sub_subject.name}"
                data.append(item)

        elif model == m.SubSubjectAssignment:
            rich_rows = rows.select_related(
                'teacher',
                'class_sub_subject__sub_subject',
                'class_sub_subject__class_subject__subject',
                'class_sub_subject__class_subject__academic_class__level_combination__level',
                'class_sub_subject__class_subject__academic_class__level_combination__combination',
            )
            data = []
            for obj in rich_rows:
                item = self.get_serializer(obj).data
                class_name = str(obj.class_sub_subject.class_subject.academic_class)
                subject_name = obj.class_sub_subject.class_subject.subject.name
                sub_subject_name = obj.class_sub_subject.sub_subject.name
                item['class_name'] = class_name
                item['subject_name'] = subject_name
                item['sub_subject_name'] = sub_subject_name
                item['class_subject_label'] = f"{class_name} Â· {subject_name}"
                item['teacher_name'] = getattr(obj.teacher, 'names', str(obj.teacher))
                data.append(item)

        return Response({'count': count, 'page': page, 'next': page+1 if page*size<count else None, 'results': data})
    def perform_create(self, serializer):
        model = self.model()
        if model in (m.SubSubjectTopicAllocation, m.SubSubjectAssignment, m.ClassEnrollment, m.ClassEnrollmentEvent, m.TeachingAssignment, m.TopicProgressHistory, m.TeachingActivityParticipant, m.TeachingActivityTopic, m.TopicProgress):
            raise serializers.ValidationError('Use the dedicated workflow endpoint for assignments, progress or activities.')
        if model == m.TeachingActivity:
            cs = serializer.validated_data['class_subject']
            d = serializer.validated_data['teaching_date']
            require_teacher(self.request.user, cs, d)
            serializer.save(recorded_by=self.request.user)
        else:
            require_leader(self.request.user)
            serializer.save()
    def perform_update(self, serializer):
        model = self.model()
        if model in (m.SubSubjectTopicAllocation, m.SubSubjectAssignment, m.ClassEnrollment, m.ClassEnrollmentEvent, m.TeachingAssignment, m.TopicProgress, m.TopicProgressHistory, m.TeachingActivity, m.TeachingActivityParticipant, m.TeachingActivityTopic):
            raise serializers.ValidationError('Historical/operational records are changed only through dedicated workflows.')
        require_leader(self.request.user)
        if model == m.ClassSubSubject and m.SubSubjectTopicAllocation.objects.filter(class_sub_subject=serializer.instance).exists() and 'sub_subject' in serializer.validated_data and serializer.validated_data['sub_subject'] != serializer.instance.sub_subject:
            raise serializers.ValidationError('Cannot change the sub-subject after allocating topics.')
        if model == m.ClassSubject and (m.TopicProgress.objects.filter(class_subject=serializer.instance).exists() or m.TeachingActivity.objects.filter(class_subject=serializer.instance).exists()):
            if 'curriculum' in serializer.validated_data and serializer.validated_data['curriculum'] != serializer.instance.curriculum:
                raise serializers.ValidationError('Cannot change a curriculum with recorded progress. Create a new class subject/version plan.')
        serializer.save()
    def perform_destroy(self, instance):
        raise serializers.ValidationError('Deletion disabled: preserve historical records; deactivate where supported.')


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def place_student(request):
    """Make a new current placement; close it with close_enrollment before moving."""
    require_leader(request.user)
    try:
        student_id = int(request.data['student'])
        class_id = int(request.data['academic_class'])
        enrolled_on = parse_date(str(request.data['enrolled_on']))
        if not enrolled_on:
            raise ValueError('Valid enrolled_on date required (YYYY-MM-DD).')
        with transaction.atomic():
            # Lock student across concurrent requests, even to different classes.
            from registry.models import StudentProfile
            student = StudentProfile.objects.select_for_update().get(pk=student_id)
            ac = m.AcademicClass.objects.select_related('academic_year').get(pk=class_id)
            placement = m.ClassEnrollment(student=student, academic_class=ac, enrolled_on=enrolled_on)
            placement.save()
            m.ClassEnrollmentEvent.objects.create(
                enrollment=placement, event_type='enrolled', event_date=enrolled_on,
                note=str(request.data.get('note', '')), recorded_by=request.user,
            )
        return Response({'id': placement.pk, 'detail': 'Student enrolled.'}, status=201)
    except (KeyError, ValueError, TypeError, StudentProfile.DoesNotExist, m.AcademicClass.DoesNotExist) as exc:
        return Response({'detail': str(exc)}, status=400)
    except DjangoValidationError as exc:
        return Response({'detail': getattr(exc, 'message_dict', exc.messages)}, status=400)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def close_enrollment(request):
    require_leader(request.user)
    try:
        enrollment_id = int(request.data['enrollment'])
        exit_date = parse_date(str(request.data['exited_on']))
        status_value = request.data['status']
        if not exit_date or status_value not in ('transferred', 'completed', 'withdrawn'):
            raise ValueError('Valid exited_on and status (transferred/completed/withdrawn) required.')
        with transaction.atomic():
            placement = m.ClassEnrollment.objects.select_for_update().get(pk=enrollment_id)
            # Serialize concurrent changes for this student.
            from registry.models import StudentProfile
            StudentProfile.objects.select_for_update().get(pk=placement.student_id)
            if placement.status != 'active':
                raise ValueError('Only active enrollments may be closed.')
            placement.status = status_value
            placement.exited_on = exit_date
            placement.exit_reason = str(request.data.get('reason', '')).strip()
            placement.save()
            m.ClassEnrollmentEvent.objects.create(
                enrollment=placement, event_type=status_value, event_date=exit_date,
                note=placement.exit_reason, recorded_by=request.user,
            )
        return Response({'id': placement.pk, 'detail': 'Enrollment closed; history preserved.'})
    except (KeyError, ValueError, TypeError, m.ClassEnrollment.DoesNotExist) as exc:
        return Response({'detail': str(exc)}, status=400)
    except DjangoValidationError as exc:
        return Response({'detail': getattr(exc, 'message_dict', exc.messages)}, status=400)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def transfer_student(request):
    """Atomic transfer: prior placement closes the day before new placement starts."""
    require_leader(request.user)
    try:
        enrollment_id = int(request.data['enrollment'])
        class_id = int(request.data['new_class'])
        date_value = parse_date(str(request.data['effective_on']))
        if date_value is None:
            raise ValueError('Valid effective_on required.')
        from datetime import timedelta
        with transaction.atomic():
            old = m.ClassEnrollment.objects.select_related('academic_class').get(pk=enrollment_id)
            from registry.models import StudentProfile
            StudentProfile.objects.select_for_update().get(pk=old.student_id)
            old = m.ClassEnrollment.objects.select_for_update().get(pk=enrollment_id)
            target = m.AcademicClass.objects.get(pk=class_id)
            if old.status != 'active':
                raise ValueError('Only an active enrollment can be transferred.')
            if old.academic_class.academic_year_id != target.academic_year_id:
                raise ValueError('For promotion to another academic year, close the old placement then enroll in the new academic year.')
            if target.pk == old.academic_class_id:
                raise ValueError('New class must differ from the previous class.')
            if date_value <= old.enrolled_on:
                raise ValueError('Transfer date must follow the previous enrollment date.')
            reason = str(request.data.get('reason', '')).strip()
            old.status = 'transferred'
            old.exited_on = date_value - timedelta(days=1)
            old.exit_reason = reason
            old.save()
            new = m.ClassEnrollment(student_id=old.student_id, academic_class=target, enrolled_on=date_value)
            new.save()
            m.ClassEnrollmentEvent.objects.create(enrollment=old, event_type='transferred',
                event_date=old.exited_on, note=f'To class {target.pk}. {reason}', recorded_by=request.user)
            m.ClassEnrollmentEvent.objects.create(enrollment=new, event_type='enrolled',
                event_date=date_value, note=f'From class {old.academic_class_id}. {reason}', recorded_by=request.user)
        return Response({'closed_enrollment': old.pk, 'new_enrollment': new.pk}, status=201)
    except (KeyError, ValueError, TypeError, m.ClassEnrollment.DoesNotExist, m.AcademicClass.DoesNotExist) as exc:
        return Response({'detail': str(exc)}, status=400)
    except DjangoValidationError as exc:
        return Response({'detail': getattr(exc, 'message_dict', exc.messages)}, status=400)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def student_academic_history(request, student_id):
    require_leader(request.user)
    rows = m.ClassEnrollment.objects.filter(student_id=student_id).select_related(
        'academic_class__academic_year', 'academic_class__level_combination__level',
        'academic_class__level_combination__combination', 'academic_class__grade',
    ).order_by('academic_class__academic_year__start_date', 'enrolled_on', 'id')
    return Response({'student': student_id, 'results': [{
        'id': row.pk,
        'academic_year': row.academic_class.academic_year.name,
        'grade': row.academic_class.grade.name if row.academic_class.grade_id else None,
        'level': row.academic_class.level_combination.level.name,
        'combination': (row.academic_class.level_combination.combination.name if row.academic_class.level_combination.combination_id else ''),
        'class': row.academic_class.name,
        'enrolled_on': row.enrolled_on,
        'exited_on': row.exited_on,
        'status': row.status,
        'exit_reason': row.exit_reason,
    } for row in rows]})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def generate_classes(request):
    require_leader(request.user)
    try:
        year_id = int(request.data['academic_year'])
        lc_id = int(request.data['level_combination'])
        sections = request.data.get('sections') or ['']
        if not isinstance(sections, list) or not sections or len(sections)>30:
            raise ValueError('sections must be a nonempty list of up to 30 items')
        grade_id = request.data.get('grade') or None
        lc = m.LevelCombination.objects.get(pk=lc_id, is_active=True)
        with transaction.atomic():
            created, results = [], []
            for section in sections:
                cleaned = str(section).strip().upper()
                obj, was_created = m.AcademicClass.objects.get_or_create(
                    academic_year_id=year_id, level_combination=lc, section=cleaned,
                    defaults={'grade_id': grade_id})
                if grade_id and obj.grade_id and str(obj.grade_id)!=str(grade_id):
                    raise serializers.ValidationError('Class already exists with a different cohort.')
                for link in lc.subject_links.filter(is_active=True).select_related('curriculum'):
                    m.ClassSubject.objects.get_or_create(academic_class=obj, subject=link.subject,
                        defaults={'curriculum': link.curriculum, 'planned_periods': link.planned_periods})
                results.append({'id': obj.id, 'name': obj.name, 'created': was_created})
                if was_created: created.append(obj.id)
        return Response({'generated': len(created), 'classes': results}, status=201)
    except (KeyError, TypeError, ValueError, m.LevelCombination.DoesNotExist) as e:
        return Response({'detail': str(e)}, status=400)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assignment_change(request):
    require_leader(request.user)
    try:
        cs = m.ClassSubject.objects.get(pk=request.data['class_subject'])
        if m.ClassSubSubject.objects.filter(class_subject=cs, is_active=True, sub_subject__is_active=True).exists():
            raise serializers.ValidationError({'class_subject':'Assign teachers to individual sub-subjects under Sub-Subjects, not to their parent subject.'})
        teacher_id = int(request.data['teacher'])
        role = request.data.get('role', 'lead')
        start = parse_date(request.data['start_date'])
        if role not in ('lead', 'co') or not start:
            raise ValueError('Valid role and ISO start_date required')
        reason = str(request.data.get('reason', '')).strip()
        with transaction.atomic():
            m.ClassSubject.objects.select_for_update().get(pk=cs.pk)
            current = list(m.TeachingAssignment.objects.select_for_update().filter(class_subject=cs, end_date__isnull=True))
            if any(a.teacher_id==teacher_id for a in current):
                raise serializers.ValidationError('Teacher is already actively assigned.')
            if role == 'lead':
                prior = next((a for a in current if a.role=='lead'), None)
                if prior:
                    if not reason:
                        raise serializers.ValidationError('Replacement reason is required.')
                    if start <= prior.start_date:
                        raise serializers.ValidationError('Replacement must begin after previous start date.')
                    from datetime import timedelta
                    prior.end_date = start - timedelta(days=1)
                    prior.end_reason = reason
                    prior.save(update_fields=['end_date', 'end_reason'])
            obj = m.TeachingAssignment(class_subject=cs, teacher_id=teacher_id, role=role, start_date=start, created_by=request.user)
            obj.save()
        return Response({'id': obj.id, 'role': obj.role}, status=201)
    except (KeyError, TypeError, ValueError, m.ClassSubject.DoesNotExist) as e:
        return Response({'detail': str(e)}, status=400)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def end_assignment(request):
    require_leader(request.user)
    try:
        with transaction.atomic():
            obj = m.TeachingAssignment.objects.select_for_update().get(pk=request.data['assignment'], end_date__isnull=True)
            d = parse_date(request.data['end_date'])
            reason = str(request.data.get('reason') or '').strip()
            if not d or not reason or d < obj.start_date:
                raise serializers.ValidationError('End date and reason required.')
            obj.end_date, obj.end_reason = d, reason
            obj.save(update_fields=['end_date', 'end_reason'])
        return Response({'ended': obj.id})
    except (KeyError, m.TeachingAssignment.DoesNotExist) as e:
        return Response({'detail': str(e)}, status=400)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def record_activity(request):
    try:
        cs = m.ClassSubject.objects.get(pk=request.data['class_subject'])
        d = parse_date(request.data['teaching_date'])
        require_teacher(request.user, cs, d)
        if not leader(request.user) and not active_teacher(request.user, cs, d):
            raise serializers.ValidationError({'permission':'Use the sub-subject teaching activity form for allocated sub-subject lessons.'})
        participants = request.data.get('participants') or [request.user.pk]
        topics = request.data.get('topics') or []
        with transaction.atomic():
            a = m.TeachingActivity(class_subject=cs, teaching_date=d, term_id=request.data['term'],
                periods_delivered=request.data['periods_delivered'], title=request.data['title'],
                notes=request.data.get('notes', ''), recorded_by=request.user)
            a.save()
            for teacher_id in set(participants):
                if not m.TeachingAssignment.objects.filter(class_subject=cs, teacher_id=teacher_id, start_date__lte=d).filter(Q(end_date__isnull=True) | Q(end_date__gte=d)).exists():
                    raise serializers.ValidationError('Every participant must be assigned on the teaching date.')
                m.TeachingActivityParticipant.objects.create(activity=a, teacher_id=teacher_id, periods_contributed=a.periods_delivered)
            for topic_id in set(topics):
                owner = m.SubSubjectTopicAllocation.objects.filter(class_sub_subject__class_subject=cs, topic_id=topic_id).first()
                if owner and not leader(request.user):
                    ok = m.SubSubjectAssignment.objects.filter(class_sub_subject=owner.class_sub_subject, teacher=request.user, start_date__lte=d).filter(Q(end_date__isnull=True)|Q(end_date__gte=d)).exists()
                    if not ok: raise serializers.ValidationError('Assigned sub-subject teacher required for this topic.')
                m.TeachingActivityTopic.objects.create(activity=a, topic_id=topic_id)
        return Response({'id': a.id}, status=201)
    except (KeyError, TypeError, ValueError, m.ClassSubject.DoesNotExist) as e:
        return Response({'detail': str(e)}, status=400)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_progress(request):
    try:
        cs = m.ClassSubject.objects.get(pk=request.data['class_subject'])
        require_teacher(request.user, cs)
        topic = m.CurriculumTopic.objects.get(pk=request.data['topic'], unit__curriculum=cs.curriculum)
        owner = m.SubSubjectTopicAllocation.objects.filter(class_sub_subject__class_subject=cs, topic=topic).first()
        if owner and not leader(request.user):
            if not m.SubSubjectAssignment.objects.filter(class_sub_subject=owner.class_sub_subject, teacher=request.user, start_date__lte=date.today()).filter(Q(end_date__isnull=True)|Q(end_date__gte=date.today())).exists():
                raise serializers.ValidationError({'permission': 'This topic belongs to a sub-subject assigned to another teacher.'})
        if not owner and not leader(request.user) and not active_teacher(request.user, cs):
            raise serializers.ValidationError({'permission':'A sub-subject teacher can only update allocated topics.'})
        new_status = request.data['status']
        if new_status not in m.TopicProgress.Status.values:
            raise serializers.ValidationError('Invalid topic status.')
        start = parse_date(request.data['start_date']) if request.data.get('start_date') else None
        done = parse_date(request.data['completed_date']) if request.data.get('completed_date') else None
        remarks = request.data.get('remarks', '')
        with transaction.atomic():
            m.ClassSubject.objects.select_for_update().get(pk=cs.pk)
            p, _ = m.TopicProgress.objects.select_for_update().get_or_create(class_subject=cs, topic=topic, defaults={'updated_by': request.user})
            before = {'status': p.status, 'start_date': p.start_date, 'completed_date': p.completed_date}
            p.status, p.start_date, p.completed_date, p.remarks, p.updated_by = new_status, start, done, remarks, request.user
            p.save()
            m.TopicProgressHistory.objects.create(progress=p, status_before=before['status'], status_after=p.status,
                start_date_before=before['start_date'], start_date_after=p.start_date,
                completed_date_before=before['completed_date'], completed_date_after=p.completed_date,
                remarks=remarks, changed_by=request.user)
        return Response({'id': p.id, 'status': p.status})
    except (KeyError, TypeError, ValueError, m.ClassSubject.DoesNotExist, m.CurriculumTopic.DoesNotExist) as e:
        return Response({'detail': str(e)}, status=400)


def subject_coverage(cs, until=None):
    topic_ids = list(m.CurriculumTopic.objects.filter(unit__curriculum=cs.curriculum).values_list('id', flat=True))
    progress = m.TopicProgress.objects.filter(class_subject=cs, topic_id__in=topic_ids)
    status_map = {}
    if until:
        # Snapshot from immutable history; a topic without a prior event is NOT STARTED.
        for h in m.TopicProgressHistory.objects.filter(progress__in=progress, changed_at__date__lte=until).order_by('changed_at', 'id'):
            status_map[h.progress.topic_id] = h.status_after
    else:
        status_map = dict(progress.values_list('topic_id', 'status'))
    total = len(topic_ids)
    completed = sum(status_map.get(t) == 'completed' for t in topic_ids)
    in_progress = sum(status_map.get(t) == 'in_progress' for t in topic_ids)
    activities = m.TeachingActivity.objects.filter(class_subject=cs)
    if until: activities = activities.filter(teaching_date__lte=until)
    delivered = activities.aggregate(value=Sum('periods_delivered'))['value'] or 0
    return {'class_subject_id': cs.id, 'subject_id': cs.subject_id, 'subject': cs.subject.name,
            'class_id': cs.academic_class_id, 'class_name': cs.academic_class.name,
            'level': cs.academic_class.level_combination.level.name,
            'grade_id': cs.academic_class.grade_id,
            'department_id': cs.subject.department_id,
            'total': total, 'completed': completed, 'in_progress': in_progress,
            'not_started': total-completed-in_progress, 'planned_periods': cs.planned_periods,
            'delivered_periods': delivered, 'percent': round(completed * 100 / total, 2) if total else None}

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def coverage(request):
    user = request.user
    until = parse_date(request.query_params['date']) if request.query_params.get('date') else None
    q = m.ClassSubject.objects.select_related('subject', 'academic_class__level_combination__level', 'academic_class__grade')
    f = request.query_params
    for field, path in (('academic_year', 'academic_class__academic_year_id'), ('class', 'academic_class_id'),
        ('grade', 'academic_class__grade_id'), ('level', 'academic_class__level_combination__level_id'),
        ('combination', 'academic_class__level_combination__combination_id'), ('subject', 'subject_id'),
        ('department', 'subject__department_id')):
        if f.get(field): q = q.filter(**{path: f[field]})
    if f.get('teacher'):
        q = q.filter(Q(assignments__teacher_id=f['teacher'])|Q(sub_subjects__assignments__teacher_id=f['teacher'])).distinct()
    if not leader(user):
        q = q.filter(Q(assignments__teacher=user, assignments__end_date__isnull=True)|Q(sub_subjects__assignments__teacher=user, sub_subjects__assignments__end_date__isnull=True)).distinct()
    if f.get('term'):
        term = __import__('registry.models', fromlist=['Term']).Term.objects.get(pk=f['term'])
        if until is None or until > term.end_date: until = term.end_date
        q = q.filter(academic_class__academic_year=term.academic_year)
    # Aggregate completed/total topic counts, not the average of rounded percentages.
    rows = [subject_coverage(cs, until) for cs in q.order_by('id')]
    totals = {k: sum(r[k] for r in rows) for k in ('total', 'completed', 'in_progress', 'not_started', 'planned_periods', 'delivered_periods')}
    totals['percent'] = round(totals['completed'] * 100 / totals['total'], 2) if totals['total'] else None
    def summarize(field):
        groups={}
        for r in rows:
            key=r.get(field)
            if key is None: continue
            group=groups.setdefault(str(key), {'key':key, 'total':0, 'completed':0, 'in_progress':0, 'not_started':0, 'planned_periods':0, 'delivered_periods':0})
            for k in ('total','completed','in_progress','not_started','planned_periods','delivered_periods'): group[k]+=r[k]
        for g in groups.values(): g['percent']=round(g['completed']*100/g['total'],2) if g['total'] else None
        return list(groups.values())
    return Response({'overall': totals, 'by_level': summarize('level'), 'by_grade': summarize('grade_id'),
                     'by_class': summarize('class_id'), 'by_department': summarize('department_id'),
                     'by_subject': summarize('subject_id'), 'subjects': rows})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def topic_detail(request, class_subject_id):
    cs = m.ClassSubject.objects.select_related('curriculum').get(pk=class_subject_id)
    require_teacher(request.user, cs)
    units = []
    recorded = {p.topic_id: p for p in m.TopicProgress.objects.filter(class_subject=cs)}
    for unit in cs.curriculum.units.prefetch_related('topics'):
        items = []
        for topic in unit.topics.all():
            p = recorded.get(topic.id)
            items.append({'id': topic.id, 'title': topic.title, 'number': topic.number,
                          'status': p.status if p else 'not_started',
                          'start_date': p.start_date if p else None,
                          'completed_date': p.completed_date if p else None,
                          'remarks': p.remarks if p else '',
                          'periods_planned': topic.planned_periods})
        units.append({'id': unit.id, 'number': unit.number, 'title': unit.title, 'topics': items})
    return Response({'class_subject': cs.id, 'curriculum': str(cs.curriculum), 'units': units})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def search_choices(request, resource):
    from registry import models as r
    from django.contrib.auth import get_user_model
    mapping = {
        'academic-years': (r.AcademicYear, 'name'),
        'levels': (r.Level, 'name'),
        'combinations': (r.Combination, 'name'),
        'grades': (r.Grade, 'name'),
        'departments': (r.Department, 'name'),
        'teachers': (get_user_model(), 'names'),
        'students': (r.StudentProfile, None),
        'terms': (r.Term, 'number'),
        'level-combinations': (m.LevelCombination, None),
        'classes': (m.AcademicClass, None),
        'class-subjects': (m.ClassSubject, None),
        'subjects': (m.Subject, 'name'),
        'curricula': (m.Curriculum, 'title'),
        'units': (m.CurriculumUnit, 'title'),
        'topics': (m.CurriculumTopic, 'title'),
        'sub-subjects': (m.SubSubject, 'name'),
        'class-sub-subjects': (m.ClassSubSubject, None),
    }
    if resource not in mapping:
        return Response({'detail': 'Invalid reference category'}, status=404)
    model, field = mapping[resource]
    qs = model.objects.all().order_by('pk')
    term = request.query_params.get('q','').strip()
    if term:
        if resource=='terms':
            if term.isdigit(): qs=qs.filter(number=int(term))
            else: qs=qs.none()
        elif field: qs=qs.filter(**{field+'__icontains':term})
        elif resource=='students':
            qs=qs.filter(Q(user__names__icontains=term) | Q(user__reg_number__icontains=term)) if any(f.name == 'user' for f in model._meta.fields) else qs.none()
        elif resource=='level-combinations':
            qs=qs.filter(Q(level__name__icontains=term)|Q(combination__name__icontains=term))
        elif resource=='classes':
            qs=qs.filter(Q(level_combination__level__name__icontains=term)|Q(level_combination__combination__name__icontains=term)|Q(section__icontains=term))
        elif resource=='class-subjects':
            qs=qs.filter(Q(subject__name__icontains=term)|Q(academic_class__level_combination__combination__name__icontains=term))
    if resource=='students' and not leader(request.user):
        return Response({'results': []})
    if resource=='teachers':
        # Do not return unbounded personal data or assume every account is a teacher.
        if not leader(request.user): return Response({'results': []})
        qs=qs.filter(is_active=True)
    if resource=='classes' and not leader(request.user):
        qs=qs.filter(
            Q(class_subjects__assignments__teacher=request.user, class_subjects__assignments__end_date__isnull=True)
            | Q(class_subjects__sub_subjects__assignments__teacher=request.user, class_subjects__sub_subjects__assignments__end_date__isnull=True)
        ).distinct()
    if resource=='class-subjects' and not leader(request.user):
        qs=qs.filter(
            Q(assignments__teacher=request.user, assignments__end_date__isnull=True)
            | Q(sub_subjects__assignments__teacher=request.user, sub_subjects__assignments__end_date__isnull=True)
        ).distinct()
    if resource=='class-sub-subjects' and not leader(request.user):
        qs=qs.filter(assignments__teacher=request.user, assignments__end_date__isnull=True).distinct()
    selected=request.query_params.get('selected')
    limit=30
    count=qs.count()
    page=max(1,int(request.query_params.get('page',1)))
    choices=list(qs[(page-1)*limit:page*limit])
    if selected and selected.isdigit() and not any(str(x.pk)==selected for x in choices):
        # Selected record must still pass the same access filter.
        matching=qs.filter(pk=selected).first()
        if matching: choices.append(matching)
    return Response({'count':count,'next':page+1 if page*limit<count else None,
        'results':[{'id':x.pk, 'label':str(x) if resource not in ('teachers',) else x.names} for x in choices]})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def named_teacher_assignment_history(request):
    """Named teacher assignment history for main subjects and class sub-subjects.

    Numeric IDs remain in the database for relationships, but are never used as
    display labels. Querysets are permission-scoped before result materialization.
    """
    if not leader(request.user):
        return Response({'detail':'Academic leader permission required.'}, status=403)

    try:
        page = max(1, int(request.query_params.get('page', 1)))
    except (ValueError, TypeError):
        page = 1
    page = min(page, 10000)
    size = 30
    year_id = request.query_params.get('academic_year', '').strip()

    main = m.TeachingAssignment.objects.select_related(
        'teacher', 'class_subject__subject',
        'class_subject__academic_class__level_combination__level',
        'class_subject__academic_class__level_combination__combination',
    )
    sub = m.SubSubjectAssignment.objects.select_related(
        'teacher', 'class_sub_subject__sub_subject',
        'class_sub_subject__class_subject__subject',
        'class_sub_subject__class_subject__academic_class__level_combination__level',
        'class_sub_subject__class_subject__academic_class__level_combination__combination',
    )
    if year_id:
        if not year_id.isdigit():
            return Response({'detail':'academic_year must be a numeric identifier.'},status=400)
        main = main.filter(class_subject__academic_class__academic_year_id=year_id)
        sub = sub.filter(class_sub_subject__class_subject__academic_class__academic_year_id=year_id)

    total = main.count() + sub.count()
    limit = page * size
    # Fetch only the first page*size from each category; merged pagination is
    # exact because no category can contribute more than that many entries.
    main_rows = list(main.order_by('-start_date','-pk')[:limit])
    sub_rows = list(sub.order_by('-start_date','-pk')[:limit])
    output = []

    for record in main_rows:
        class_subject = record.class_subject
        output.append({
            'key': f'main-{record.pk}',
            'class_name': class_subject.academic_class.name,
            'subject_name': class_subject.subject.name,
            'sub_subject_name': None,
            'teacher_name': record.teacher.names or record.teacher.email,
            'role': record.role,
            'start_date': record.start_date.isoformat(),
            'end_date': record.end_date.isoformat() if record.end_date else None,
            'end_reason': record.end_reason or '',
            'kind': 'Main subject',
            '_pk': record.pk,
        })

    for record in sub_rows:
        class_sub = record.class_sub_subject
        class_subject = class_sub.class_subject
        output.append({
            'key': f'sub-{record.pk}',
            'class_name': class_subject.academic_class.name,
            'subject_name': class_subject.subject.name,
            'sub_subject_name': class_sub.sub_subject.name,
            'teacher_name': record.teacher.names or record.teacher.email,
            'role': record.role,
            'start_date': record.start_date.isoformat(),
            'end_date': record.end_date.isoformat() if record.end_date else None,
            'end_reason': record.end_reason or '',
            'kind': 'Sub-subject',
            '_pk': record.pk,
        })

    output.sort(key=lambda row:(row['start_date'],row['_pk']),reverse=True)
    start = (page-1)*size
    items=output[start:start+size]
    for item in items:
        item.pop('_pk',None)
    return Response({'count':total, 'page':page,
                     'next': page+1 if page*size<total else None,
                     'results':items})

