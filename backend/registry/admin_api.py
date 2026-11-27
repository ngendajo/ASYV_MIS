
"""Administrator-only ASYV Registry Management APIs.

Features:
- Secure administration CRUD
- Search and pagination
- Infinite scrolling support
- Reference dropdown choices
- Family Mama eligibility checking
- Mama contact information
- Historical assignment support
- Django model validation
- Protected deletion

Uses existing database models.
"""

from django.core.exceptions import (
    ValidationError as DjangoValidationError,
)
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.utils import timezone

from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from users.views import IsSystemAdministrator

from .models import (
    AcademicYear,
    Term,
    Grade,
    Family,
    Level,
    Combination,
    Department,
    Position,
    EPProgram,
    StaffAssignment,
    eligible_family_mama,
)


# ========================================
# REGISTRY MODELS
# ========================================

MODELS = {
    "academic-years": AcademicYear,
    "terms": Term,
    "grades": Grade,
    "families": Family,
    "levels": Level,
    "combinations": Combination,
    "departments": Department,
    "positions": Position,
    "programs": EPProgram,
}


# Only explicitly listed fields are writable.
FIELDS = {
    "academic-years": (
        "name",
        "start_date",
        "end_date",
        "is_active",
    ),
    "terms": (
        "academic_year",
        "number",
        "start_date",
        "end_date",
    ),
    "grades": (
        "name",
        "start_academic_year",
        "end_academic_year",
    ),
    "families": (
        "name",
        "grade",
        "mama",
        "is_active",
    ),
    "levels": ("name",),
    "combinations": ("name",),
    "departments": (
        "name",
        "parent",
        "is_active",
    ),
    "positions": ("name",),
    "programs": (
        "name",
        "program_type",
        "is_active",
    ),
}


PAGE_SIZE = 30
MAX_CHOICES = 1000


# ========================================
# DYNAMIC SERIALIZER
# ========================================

def serializer_for(category):
    model = MODELS[category]
    fields = ("id",) + FIELDS[category]

    # Dynamic Meta class avoids nested-class
    # variable resolution problems.
    meta = type(
        "Meta",
        (),
        {
            "model": model,
            "fields": fields,
            "read_only_fields": ("id",),
        },
    )

    return type(
        "RegistryReferenceSerializer",
        (serializers.ModelSerializer,),
        {"Meta": meta},
    )


# ========================================
# ERROR FORMATTING
# ========================================

def formatted_error(error):
    if hasattr(error, "message_dict"):
        return error.message_dict

    if hasattr(error, "messages"):
        return {"detail": error.messages}

    return {"detail": str(error)}


# ========================================
# FAMILY MAMA ELIGIBILITY
# ========================================

def mama_is_eligible(assignment):
    """
    Check that a staff assignment qualifies
    as a Family Mother under Student Life /
    Parental Form.

    The registry model's existing helper is
    also respected.
    """

    if assignment is None:
        return False

    if not eligible_family_mama(assignment):
        return False

    if not assignment.position_id:
        return False

    position_name = (
        assignment.position.name or ""
    ).strip().casefold()

    if position_name not in (
        "mama",
        "family mother",
    ):
        return False

    today = timezone.localdate()

    if (
        assignment.start_date
        and assignment.start_date > today
    ):
        return False

    if (
        assignment.end_date
        and assignment.end_date < today
    ):
        return False

    department = assignment.department

    if not department:
        return False

    if (
        department.name or ""
    ).strip().casefold() != "parental form":
        return False

    # Verify that Parental Form belongs
    # to the Student Life hierarchy.
    ancestor = department.parent
    visited = set()

    while ancestor and ancestor.pk not in visited:
        if (
            ancestor.name or ""
        ).strip().casefold() in (
            "student life",
            "student life department",
        ):
            return True

        visited.add(ancestor.pk)
        ancestor = ancestor.parent

    return False


# ========================================
# MAMA PHONE NUMBERS
# ========================================

def mama_phone_map(user_ids):
    """
    Retrieve phone numbers from the optional
    imported Mama contact table.

    No database migration is required if
    this table already exists.
    """

    if not user_ids:
        return {}

    table_name = "asyv_mama_contact_import"

    existing_tables = (
        connection.introspection.table_names()
    )

    if table_name not in existing_tables:
        return {}

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT user_id, phone
            FROM asyv_mama_contact_import
            WHERE user_id = ANY(%s)
            """,
            [list(user_ids)],
        )

        return dict(cursor.fetchall())


# ========================================
# FAMILY MAMA OPTIONS
# ========================================

class FamilyMamaOptions(APIView):

    permission_classes = [
        IsSystemAdministrator
    ]

    def get(self, request):

        # Include historically assigned Mamas.
        linked_ids = (
            Family.objects
            .exclude(mama_id__isnull=True)
            .values_list("mama_id", flat=True)
        )

        assignments = (
            StaffAssignment.objects
            .select_related(
                "user",
                "position",
                "department",
                "department__parent",
            )
            .filter(
                Q(position__name__iexact="mama")
                | Q(
                    position__name__iexact="family mother"
                )
                | Q(pk__in=linked_ids)
            )
            .order_by("user__names", "pk")
            .distinct()
        )

        user_ids = set(
            assignments.values_list(
                "user_id",
                flat=True,
            )
        )

        phone_lookup = mama_phone_map(user_ids)

        search = (
            request.query_params.get("search") or ""
        ).strip().casefold()

        records = []

        for assignment in assignments:

            user = assignment.user

            phone = (
                phone_lookup.get(user.pk)
                or getattr(user, "phone", "")
                or getattr(user, "phone_number", "")
                or ""
            )

            name = user.names or ""

            eligible = mama_is_eligible(
                assignment
            )

            label = (
                f"{name} ({phone})"
                if phone
                else name
            )

            registration = (
                user.reg_number or ""
            )

            department_name = (
                assignment.department.name
                if assignment.department_id
                else ""
            )

            position_name = (
                assignment.position.name
                if assignment.position_id
                else ""
            )

            if search:
                searchable_values = (
                    name,
                    phone,
                    registration,
                    department_name,
                    position_name,
                )

                matched = any(
                    search in str(value).casefold()
                    for value in searchable_values
                )

                if not matched:
                    continue

            records.append({
                "id": assignment.pk,
                "name": name,
                "phone": phone,
                "reg_number": registration,
                "label": label,
                "eligible": eligible,
                "department": department_name,
                "position": position_name,
            })

        return Response(records)


# ========================================
# REGISTRY ADMINISTRATION API
# ========================================

class RegistryManage(APIView):

    permission_classes = [
        IsSystemAdministrator
    ]

    # ------------------------------------
    # GET: LIST / SEARCH / DETAIL
    # ------------------------------------

    def get(self, request, category, pk=None):

        if category not in MODELS:
            return Response(
                {"detail": "Unknown section"},
                status=status.HTTP_404_NOT_FOUND,
            )

        model = MODELS[category]
        serializer_class = serializer_for(category)

        queryset = model.objects.order_by("pk")

        # Individual record
        if pk is not None:

            obj = queryset.filter(
                pk=pk
            ).first()

            if obj is None:
                return Response(
                    {"detail": "Record not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            return Response(
                serializer_class(obj).data
            )

        # Search
        search = (
            request.query_params.get("search") or ""
        ).strip()

        if search:

            if category == "families":

                queryset = queryset.filter(
                    Q(name__icontains=search)
                    | Q(
                        grade__name__icontains=search
                    )
                    | Q(
                        mama__user__names__icontains=search
                    )
                    | Q(
                        mama__user__reg_number__icontains=search
                    )
                ).distinct()

            else:

                searchable_fields = [
                    field
                    for field in ("name",)
                    if any(
                        model_field.name == field
                        for model_field
                        in model._meta.fields
                    )
                ]

                if searchable_fields:
                    query = Q()

                    for field in searchable_fields:
                        query |= Q(
                            **{
                                f"{field}__icontains": search
                            }
                        )

                    queryset = queryset.filter(query)

        # Dropdown options:
        # ?choices=1
        if (
            request.query_params.get("choices")
            == "1"
        ):
            choices = queryset[:MAX_CHOICES]

            return Response(
                serializer_class(
                    choices,
                    many=True,
                ).data
            )

        # Pagination:
        # ?page=1&search=...
        try:
            page = int(
                request.query_params.get(
                    "page",
                    "1",
                )
            )

            page = max(1, page)

        except (TypeError, ValueError):
            page = 1

        total = queryset.count()

        start = (page - 1) * PAGE_SIZE
        end = start + PAGE_SIZE

        items = queryset[start:end]

        results = serializer_class(
            items,
            many=True,
        ).data

        next_page = (
            page + 1
            if end < total
            else None
        )

        return Response({
            "count": total,
            "page": page,
            "page_size": PAGE_SIZE,
            "next": next_page,
            "results": results,
        })

    # ------------------------------------
    # POST: CREATE
    # ------------------------------------

    def post(self, request, category, pk=None):

        if category not in MODELS:
            return Response(
                {"detail": "Unknown section"},
                status=404,
            )

        if pk is not None:
            return Response(
                {
                    "detail":
                    "POST requires a collection"
                },
                status=405,
            )

        return self._save(
            request,
            category,
            None,
        )

    # ------------------------------------
    # PATCH: UPDATE
    # ------------------------------------

    def patch(self, request, category, pk=None):

        if category not in MODELS:
            return Response(
                {"detail": "Unknown section"},
                status=404,
            )

        if pk is None:
            return Response(
                {"detail": "Record ID required"},
                status=405,
            )

        obj = (
            MODELS[category]
            .objects
            .filter(pk=pk)
            .first()
        )

        if obj is None:
            return Response(
                {"detail": "Record not found"},
                status=404,
            )

        return self._save(
            request,
            category,
            obj,
        )

    # ------------------------------------
    # SAVE: CREATE / UPDATE
    # ------------------------------------

    def _save(self, request, category, obj):

        serializer_class = serializer_for(
            category
        )

        serializer = serializer_class(
            instance=obj,
            data=request.data,
            partial=obj is not None,
        )

        serializer.is_valid(
            raise_exception=True
        )

        try:
            with transaction.atomic():

                original_mama_id = (
                    obj.mama_id
                    if (
                        obj is not None
                        and category == "families"
                    )
                    else None
                )

                entity = (
                    obj
                    if obj is not None
                    else MODELS[category]()
                )

                for key, value in (
                    serializer.validated_data.items()
                ):
                    setattr(
                        entity,
                        key,
                        value,
                    )

                # Family Mother validation
                if category == "families":

                    if not entity.mama_id:
                        return Response(
                            {
                                "mama": [
                                    "Select a Family Mother."
                                ]
                            },
                            status=400,
                        )

                    mama_changed = (
                        obj is None
                        or entity.mama_id
                        != original_mama_id
                    )

                    if mama_changed:

                        if not mama_is_eligible(
                            entity.mama
                        ):
                            return Response(
                                {
                                    "mama": [
                                        "The selected staff "
                                        "assignment is not "
                                        "an eligible Family "
                                        "Mother under Student "
                                        "Life / Parental Form."
                                    ]
                                },
                                status=400,
                            )

                # Validate the complete model
                entity.full_clean()

                # Save
                entity.save()

            return Response(
                serializer_class(entity).data,
                status=(
                    status.HTTP_200_OK
                    if obj is not None
                    else status.HTTP_201_CREATED
                ),
            )

        except DjangoValidationError as error:

            return Response(
                formatted_error(error),
                status=400,
            )

        except IntegrityError:

            return Response(
                {
                    "detail":
                    "Duplicate or invalid linked record"
                },
                status=409,
            )

    # ------------------------------------
    # DELETE: PROTECTED
    # ------------------------------------

    def delete(self, request, category, pk=None):

        if category not in MODELS:
            return Response(
                {"detail": "Unknown section"},
                status=404,
            )

        if pk is None:
            return Response(
                {"detail": "Record ID required"},
                status=405,
            )

        obj = (
            MODELS[category]
            .objects
            .filter(pk=pk)
            .first()
        )

        if obj is None:
            return Response(
                {"detail": "Record not found"},
                status=404,
            )

        try:
            with transaction.atomic():
                obj.delete()

            return Response(
                status=status.HTTP_204_NO_CONTENT
            )

        except ProtectedError:
            return Response(
                {
                    "detail":
                    "This record is in use. "
                    "Remove dependent links first."
                },
                status=409,
            )

        except IntegrityError:
            return Response(
                {
                    "detail":
                    "Record is referenced by "
                    "other records."
                },
                status=409,
            )
