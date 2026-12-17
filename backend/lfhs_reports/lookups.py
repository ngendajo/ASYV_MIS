"""Name-based dropdown data for LFHS Reports.

This is an additive module. No migrations or changes to existing views required.
"""
from django.contrib.auth import get_user_model
from django.db.models import Exists, OuterRef, Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import LFHSSubDepartment, Book, BookCopy, Issue_Book, Author, Category
from .permissions import librarian
from .permissions import management, is_hod


def _eligible_teacher_ids():
    """Teachers assigned to academic teaching OR holding teacher-designated staff positions."""
    from academics.models import TeachingAssignment
    from registry.models import StaffAssignment

    teacher_fk = next((f.name for f in TeachingAssignment._meta.fields
                       if f.name in ('teacher', 'staff', 'user') and f.is_relation), None)
    ids = set()
    if teacher_fk:
        ids.update(TeachingAssignment.objects.values_list(teacher_fk + '_id', flat=True))

    position_model = StaffAssignment._meta.get_field('position').remote_field.model
    name_field = next((f for f in ('name', 'position_name', 'title')
                       if any(field.name == f for field in position_model._meta.fields)), None)
    if name_field:
        lookup = 'position__' + name_field
        ids.update(StaffAssignment.objects.filter(
            Q(**{lookup + '__icontains': 'teacher'}) |
            Q(**{lookup + '__iexact': 'Head of Department'}) |
            Q(**{lookup + '__iexact': 'Deputy Head of Department'})
        ).values_list('user_id', flat=True))
    return ids


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def lookup(request, kind):
    """Return {count, next, previous, results} with 30 items per request.

    Only authorized managers/HoDs may use staffing dropdowns.
    Backend save permissions remain the final authority.
    """
    library_kinds = {'books','copies','borrowers','authors','categories'}
    if kind in library_kinds:
        if not librarian(request.user): raise PermissionDenied('Library access required.')
    elif not (management(request.user) or is_hod(request.user)):
        raise PermissionDenied('Not authorized to view LFHS staffing selections.')

    term = request.query_params.get('q', '').strip()[:120]
    raw_page = request.query_params.get('page', '1')
    page = max(1, int(raw_page)) if raw_page.isdigit() else 1
    page = min(page, 100000)
    offset = (page - 1) * 30

    if kind in ('books','authors','categories','copies','borrowers'):
        selected=request.query_params.get('selected','').strip()
        if kind=='books':
            qs=Book.objects.all()
            if term: qs=qs.filter(Q(book_name__icontains=term)|Q(isbnumber__icontains=term))
            results_list=[{'id':x.pk,'name':f'{x.book_name} · {x.isbnumber}'} for x in qs.order_by('book_name','pk')[offset:offset+30]]
        elif kind=='authors':
            qs=Author.objects.all()
            if term: qs=qs.filter(author_name__icontains=term)
            results_list=[{'id':x.pk,'name':x.author_name} for x in qs.order_by('author_name','pk')[offset:offset+30]]
        elif kind=='categories':
            qs=Category.objects.all()
            if term: qs=qs.filter(category_name__icontains=term)
            results_list=[{'id':x.pk,'name':x.category_name} for x in qs.order_by('category_name','pk')[offset:offset+30]]
        elif kind=='copies':
            qs=BookCopy.objects.filter(is_active=True)
            if request.query_params.get('book'): qs=qs.filter(book_id=request.query_params['book'])
            available_copies = qs.filter(~Exists(Issue_Book.objects.filter(
                book_id=OuterRef('book_id'), library_number=OuterRef('library_number'),
                actual_return_date__isnull=True,
            )))
            qs = available_copies
            if term: qs=qs.filter(Q(library_number__icontains=term)|Q(book__book_name__icontains=term))
            results_list=[{'id':x.library_number,'name':f'{x.library_number} · {x.book.book_name}'} for x in qs.select_related('book').order_by('library_number')[offset:offset+30]]
        else:
            User=get_user_model()
            qs=User.objects.filter(is_active=True)
            if term: qs=qs.filter(Q(names__icontains=term)|Q(reg_number__icontains=term)|Q(email__icontains=term))
            results_list=[{'id':x.pk,'name':f'{x.names} · {x.reg_number}'} for x in qs.order_by('names','pk')[offset:offset+30]]
        count=qs.count()
        results=results_list
        # Preserve selected values when a searchable page is reopened.
        if selected and not any(str(x['id'])==selected for x in results):
            if kind=='copies':
                selected_obj=available_copies.filter(library_number=selected).select_related('book').first()
                if selected_obj: results.insert(0,{'id':selected_obj.library_number,'name':f'{selected_obj.library_number} · {selected_obj.book.book_name}'})
            else:
                model={'books':Book,'authors':Author,'categories':Category,'borrowers':get_user_model()}[kind]
                obj=model.objects.filter(pk=selected).first() if selected.isdigit() else None
                if obj: results.insert(0,{'id':obj.pk,'name':str(obj)})
    # ASYV_HOMEROOM_CLASS_LOOKUP_V1
    elif kind == 'classes':
        from academics.models import AcademicClass
        from registry.models import AcademicYear
        from django.utils import timezone
        selected = request.query_params.get('selected', '').strip()
        year_id = request.query_params.get('academic_year', '').strip()
        if year_id:
            if not year_id.isdigit():
                return Response({'detail': 'Invalid academic year.'}, status=400)
            year = AcademicYear.objects.filter(pk=year_id).first()
            if year is None:
                return Response({'detail': 'Academic year not found.'}, status=400)
        else:
            today = timezone.localdate()
            year = AcademicYear.objects.filter(start_date__lte=today, end_date__gte=today).order_by('-is_active', '-start_date').first()
            if year is None:
                year = AcademicYear.objects.filter(is_active=True).order_by('-start_date').first()
        qs = AcademicClass.objects.filter(is_active=True, academic_year=year) if year else AcademicClass.objects.none()
        qs = qs.select_related('academic_year', 'level_combination__level', 'level_combination__combination')
        # Search the displayed class name, including spaces or underscores.
        normalize = lambda value: ' '.join(str(value).replace('_', ' ').split()).casefold()
        words = normalize(term).split()
        classes = sorted(qs, key=lambda c: (normalize(c.name), c.pk))
        matches = [c for c in classes if all(w in normalize(c.name) for w in words)]
        count = len(matches)
        results = [{'id': c.pk, 'name': c.name} for c in matches[offset:offset+30]]
        # Keep the selected historical class visible when editing an appointment.
        if selected.isdigit() and not any(str(x['id']) == selected for x in results):
            c = AcademicClass.objects.select_related('academic_year', 'level_combination__level', 'level_combination__combination').filter(pk=selected).first()
            if c:
                results.insert(0, {'id': c.pk, 'name': f'{c.name} · {c.academic_year}'})
    elif kind == 'departments':
        qs = LFHSSubDepartment.objects.filter(is_active=True)
        if not management(request.user):
            # HoD should only see their appointed departments.
            from .permissions import hod_departments
            qs = qs.filter(pk__in=hod_departments(request.user))
        if term:
            qs = qs.filter(name__icontains=term)
        qs = qs.order_by('name', 'pk')
        count = qs.count()
        results = [{'id': dep.pk, 'name': dep.name} for dep in qs[offset:offset+30]]
    elif kind == 'teachers':
        User = get_user_model()
        qs = User.objects.filter(is_active=True, pk__in=_eligible_teacher_ids())
        user_fields = {f.name for f in User._meta.fields}
        if term:
            filters = Q(pk__in=[])
            for field in ('names', 'first_name', 'last_name', 'email', 'reg_number'):
                if field in user_fields:
                    filters |= Q(**{field + '__icontains': term})
            qs = qs.filter(filters)
        qs = qs.order_by('pk')
        count = qs.count()
        results = []
        for user in qs[offset:offset+30]:
            full_name = (getattr(user, 'names', '') or
                         (user.get_full_name() if hasattr(user, 'get_full_name') else '') or str(user))
            reg_no = getattr(user, 'reg_number', '') or getattr(user, 'email', '')
            results.append({'id': user.pk, 'name': f'{full_name} · {reg_no}' if reg_no else str(full_name)})
    else:
        return Response({'detail': 'Unknown lookup type.'}, status=404)

    query = request.query_params.copy()
    next_url = None
    if offset + 30 < count:
        query['page'] = str(page + 1)
        next_url = request.build_absolute_uri('?' + query.urlencode())
    previous_url = None
    if page > 1:
        query['page'] = str(page - 1)
        previous_url = request.build_absolute_uri('?' + query.urlencode())
    return Response({'count': count, 'next': next_url, 'previous': previous_url, 'results': results})
