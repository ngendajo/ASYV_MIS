"""Atomic, authenticated multi-teacher LFHS sub-department appointments.
Add this file to the existing lfhs_reports Django app; do not replace models/migrations.
"""
from datetime import date

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import LFHSSubDepartment, LFHSDepartmentMember
from .permissions import management


def _eligible_lfhs_teacher_ids():
    """Academic teachers OR staff explicitly appointed to a teaching position."""
    from academics.models import TeachingAssignment
    from registry.models import StaffAssignment

    ids = set(TeachingAssignment.objects.values_list("teacher_id", flat=True))
    Position = StaffAssignment._meta.get_field("position").remote_field.model
    field_names = {f.name for f in Position._meta.fields}
    title_field = "name" if "name" in field_names else (
        "position_name" if "position_name" in field_names else None
    )
    if title_field:
        eligible_positions = (
            Q(**{f"position__{title_field}__icontains": "teacher"}) |
            Q(**{f"position__{title_field}__iexact": "head of department"}) |
            Q(**{f"position__{title_field}__iexact": "deputy head of department"})
        )
        ids.update(StaffAssignment.objects.filter(eligible_positions).values_list("user_id", flat=True))
    return ids


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_department_members_bulk(request):
    """Create 1–100 memberships atomically. Fail all if any selection is invalid."""
    if not management(request.user):
        raise PermissionDenied("Only authorized school management can appoint department members.")

    body = request.data
    teacher_ids = body.get("teacher_ids")
    if not isinstance(teacher_ids, list) or not 1 <= len(teacher_ids) <= 100:
        raise ValidationError({"teacher_ids": "Select between 1 and 100 teachers."})

    try:
        dep_id = int(body.get("department"))
        teacher_ids = [int(value) for value in teacher_ids]
        start_date = date.fromisoformat(str(body.get("start_date")))
        end_date = date.fromisoformat(str(body["end_date"])) if body.get("end_date") else None
    except (TypeError, ValueError, KeyError):
        raise ValidationError({"detail": "Provide a valid sub-department, teacher IDs and dates."})

    if len(set(teacher_ids)) != len(teacher_ids):
        raise ValidationError({"teacher_ids": "Remove duplicate teacher selections."})
    if end_date is not None and end_date < start_date:
        raise ValidationError({"end_date": "End date cannot precede start date."})

    dep = LFHSSubDepartment.objects.filter(pk=dep_id, is_active=True).first()
    if dep is None:
        raise ValidationError({"department": "Choose an active LFHS sub-department."})

    eligible = _eligible_lfhs_teacher_ids()
    active = set(get_user_model().objects.filter(
        pk__in=teacher_ids, is_active=True
    ).values_list("pk", flat=True))
    invalid = set(teacher_ids) - (eligible & active)
    if invalid:
        raise ValidationError({"teacher_ids": "Selection includes a user who is not an active LFHS teacher."})

    with transaction.atomic():
        # Serialize appointments for the same sub-department to prevent concurrent duplicates.
        LFHSSubDepartment.objects.select_for_update().get(pk=dep_id)
        existing = LFHSDepartmentMember.objects.filter(
            department_id=dep_id, teacher_id__in=teacher_ids
        ).filter(Q(end_date__isnull=True) | Q(end_date__gte=start_date))
        if existing.exists():
            raise ValidationError({"teacher_ids": "One or more teachers already have a membership overlapping this appointment."})
        created = []
        for teacher_id in teacher_ids:
            row = LFHSDepartmentMember(
                department_id=dep_id,
                teacher_id=teacher_id,
                start_date=start_date,
                end_date=end_date,
            )
            row.full_clean()
            row.save()
            created.append(row)

    return Response({"created": len(created)}, status=201)
