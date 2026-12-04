"""Canonical annual academic placement via academics.ClassEnrollment.

Never deletes historical placements. Uses the student row lock so simultaneous
registrations cannot create overlapping enrollments via this API.
"""
from datetime import date
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from academics.models import AcademicClass, ClassEnrollment, ClassEnrollmentEvent


def placement_rows(profile):
    queryset = ClassEnrollment.objects.filter(student=profile).select_related(
        'academic_class__academic_year',
        'academic_class__level_combination__level',
        'academic_class__level_combination__combination',
        'academic_class__grade',
    ).order_by('academic_class__academic_year__start_date', 'enrolled_on', 'pk')
    result = []
    for enrollment in queryset:
        academic_class = enrollment.academic_class
        result.append({
            'id': enrollment.id,
            'academic_class_id': academic_class.id,
            'class_name': academic_class.name,
            'academic_year_id': academic_class.academic_year_id,
            'academic_year': academic_class.academic_year.name,
            'level': academic_class.level_combination.level.name,
            'combination': (academic_class.level_combination.combination.name if academic_class.level_combination.combination_id else ''),
            'grade': academic_class.grade.name if academic_class.grade_id else None,
            'enrolled_on': enrollment.enrolled_on,
            'exited_on': enrollment.exited_on,
            'status': enrollment.status,
            'exit_reason': enrollment.exit_reason,
        })
    return result


def add_placements(profile, items, recorded_by=None):
    """Append-only batch for new/history placements; existing rows are never deleted.

    Existing enrollments may be submitted as unchanged items (id), but editing,
    closing, and transfers must use the dedicated audited workflow endpoints.
    """
    if not isinstance(items, list):
        raise serializers.ValidationError({'placements': 'Must be a list.'})
    if len(items) > 40:
        raise serializers.ValidationError({'placements': 'Too many placement entries.'})
    with transaction.atomic():
        type(profile).objects.select_for_update().get(pk=profile.pk)
        for item in items:
            if not isinstance(item, dict):
                raise serializers.ValidationError({'placements': 'Every placement must be an object.'})
            row_id = item.get('id')
            if row_id:
                row = ClassEnrollment.objects.filter(pk=row_id, student=profile).first()
                if not row:
                    raise serializers.ValidationError({'placements': 'Unknown enrollment for this student.'})
                allowed = ('academic_class_id', 'enrolled_on', 'exited_on', 'status', 'exit_reason')
                for field in allowed:
                    if field in item and str(item[field] or '') != str(getattr(row, field) or ''):
                        raise serializers.ValidationError({'placements': 'Existing placements cannot be edited here. Use Academic Management transfer/close.'})
                continue
            try:
                class_id = int(item['academic_class_id'])
            except (ValueError, KeyError, TypeError):
                raise serializers.ValidationError({'academic_class_id': 'Choose an academic class.'})
            academic_class = AcademicClass.objects.select_related('academic_year').filter(pk=class_id).first()
            if not academic_class:
                raise serializers.ValidationError({'academic_class_id': 'Academic class does not exist.'})
            on_raw = item.get('enrolled_on')
            try:
                on = date.fromisoformat(str(on_raw))
            except (ValueError, TypeError):
                raise serializers.ValidationError({'enrolled_on': 'Use YYYY-MM-DD.'})
            state = item.get('status') or 'active'
            if state not in ClassEnrollment.Status.values:
                raise serializers.ValidationError({'status': 'Invalid enrollment status.'})
            end_raw = item.get('exited_on')
            try:
                end = date.fromisoformat(str(end_raw)) if end_raw else None
            except (ValueError, TypeError):
                raise serializers.ValidationError({'exited_on': 'Use YYYY-MM-DD.'})
            if state != 'active' and end is None:
                raise serializers.ValidationError({'exited_on': 'Historical/closed enrollment needs an exit date.'})
            # Retrying an identical bulk row should not duplicate a placement.
            previous = ClassEnrollment.objects.filter(
                student=profile, academic_class=academic_class, enrolled_on=on,
            ).first()
            if previous:
                if previous.status == state and previous.exited_on == end:
                    continue
                raise serializers.ValidationError({
                    'placements': 'A placement for this student, class and date already exists with different details. Use Academic Management.'
                })
            obj = ClassEnrollment(
                student=profile, academic_class=academic_class, enrolled_on=on,
                exited_on=end, status=state, exit_reason=str(item.get('exit_reason') or ''),
            )
            try:
                obj.save()
            except DjangoValidationError as exc:
                raise serializers.ValidationError(getattr(exc, 'message_dict', {'placements': exc.messages}))
            ClassEnrollmentEvent.objects.create(
                enrollment=obj, event_type='enrolled' if state == 'active' else 'legacy_import',
                event_date=on, recorded_by=recorded_by,
                note='Registered through People Management',
            )
