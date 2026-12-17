"""Library borrower verification and ISBN lookup. No schema change required."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from .models import Book, BookCopy, Issue_Book
from .permissions import librarian

LOAN_DAYS = 30
STUDENT_MAX_ACTIVE = 3


def _guard(request):
    if not librarian(request.user):
        raise PermissionDenied('Only library staff may use this function.')


def _loan_payload(loan):
    return {'id':loan.pk,'book_name':loan.book.book_name,'isbn':loan.book.isbnumber,
            'library_number':loan.library_number,'issuedate':loan.issuedate.isoformat(),
            'due_date':(loan.issuedate+timedelta(days=LOAN_DAYS)).isoformat(),
            'overdue':loan.issuedate < timezone.localdate()-timedelta(days=LOAN_DAYS),
            'days_overdue':max(0,(timezone.localdate()-(loan.issuedate+timedelta(days=LOAN_DAYS))).days)}


def _is_student(user):
    try:
        return user.student_profile.status == 'ongoing'
    except Exception:
        return False


def _profile(user):
    from django.core.exceptions import ObjectDoesNotExist
    from academics.models import ClassEnrollment
    data = {'id': user.pk, 'name': user.names, 'reg_number': user.reg_number,
            'email': user.email, 'grade': '', 'family': '', 'class_name': ''}
    try:
        profile = user.student_profile
    except ObjectDoesNotExist:
        return data
    if profile.family_id:
        data['family'] = profile.family.name
        if profile.family.grade_id:
            data['grade'] = profile.family.grade.name
    placement = (ClassEnrollment.objects.filter(student_id=profile.pk)
                 .select_related('academic_class__academic_year',
                                 'academic_class__level_combination__level',
                                 'academic_class__level_combination__combination')
                 .order_by('-academic_class__academic_year__start_date',
                           '-enrolled_on', '-pk').first())
    if placement is not None:
        data['class_name'] = placement.academic_class.name.strip()
    return data


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def borrower_check(request):
    _guard(request)
    kind=request.query_params.get('kind','student')
    identifier=request.query_params.get('identifier','').strip()
    selected_id=request.query_params.get('borrower_id','').strip()
    if selected_id and not selected_id.isdigit(): raise ValidationError('Invalid borrower ID.')
    if not identifier and not selected_id: raise ValidationError({'identifier':'Select a borrower.'})
    User=get_user_model()
    if kind=='student':
        # Look up the registration number first. A missing/ineligible profile is
        # different from an unknown registration number; never silently treat
        # alumni, inactive students, or people without a profile as eligible.
        user = User.objects.filter(pk=selected_id).first() if selected_id else User.objects.filter(pk=selected_id).first() if selected_id else User.objects.filter(reg_number__iexact=identifier).first()
        if user is None:
            return Response({
                'detail': (
                    f'No person with registration number {identifier} exists in ASYV MIS. '
                    'This may be a student who was in the previous LFHS library '
                    'but has not yet been imported into the new registry. '
                    'Search the main People/Students directory and reconcile the '
                    'student record before issuing any book.'
                ),
                'code': 'registration_not_found',
            }, status=404)
        if not user.is_active:
            return Response({
                'detail': 'This account is inactive. Reactivate it through authorized registry administration before issuing books.',
                'code': 'inactive_account',
            }, status=403)
        try:
            profile = user.student_profile
        except Exception:
            return Response({
                'detail': (
                    f'{user.names} ({user.reg_number}) exists in ASYV MIS, but has no StudentProfile. '
                    'Complete the student enrollment and family assignment in the registry first.'
                ),
                'code': 'student_profile_missing',
            }, status=409)
        if profile.status != 'ongoing':
            return Response({
                'detail': (
                    f'{user.names} ({user.reg_number}) has student status '
                    f'"{profile.get_status_display()}". Only ongoing students may borrow as students.'
                ),
                'code': 'student_not_ongoing',
                'status': profile.status,
            }, status=403)
    elif kind=='staff':
        from registry.models import StaffAssignment
        user = User.objects.filter(pk=selected_id).first() if selected_id else User.objects.filter(pk=selected_id).first() if selected_id else User.objects.filter(email__iexact=identifier).first()
        if user is None:
            return Response({'detail': f'No staff account matches email {identifier}. Check the People/Staff directory.',
                             'code': 'staff_not_found'}, status=404)
        if not user.is_active:
            return Response({'detail': 'This staff account is inactive.', 'code': 'inactive_account'}, status=403)
        if not (user.is_superuser or StaffAssignment.objects.filter(user=user).exists()):
            return Response({'detail': 'This user exists but has no staff assignment. Verify their staff record.',
                             'code': 'staff_assignment_missing'}, status=403)
    else:
        raise ValidationError({'kind': 'Choose student or staff.'})
    loans=list(Issue_Book.objects.filter(borrower=user,actual_return_date__isnull=True).select_related('book').order_by('returndate'))
    overdue=any(loan.issuedate<timezone.localdate()-timedelta(days=LOAN_DAYS) for loan in loans)
    reasons=[]
    if kind=='student':
        if len(loans)>=STUDENT_MAX_ACTIVE: reasons.append('Student already has 3 active borrowed books.')
        if overdue: reasons.append('Student has overdue books.')
    return Response({'borrower':_profile(user),'kind':kind,'active_count':len(loans),
                     'active_loans':[_loan_payload(x) for x in loans],
                     'eligible':not reasons,'reasons':reasons,
                     'max_books':STUDENT_MAX_ACTIVE if kind=='student' else None})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def find_isbn(request):
    _guard(request)
    isbn=request.query_params.get('isbn','').strip()
    book_id=request.query_params.get('book_id','').strip()
    if book_id and not book_id.isdigit(): raise ValidationError('Invalid book ID.')
    if not isbn and not book_id: raise ValidationError({'isbn':'Select a book.'})
    book=Book.objects.filter(pk=book_id).first() if book_id else Book.objects.filter(isbnumber__iexact=isbn).first()
    if not book: return Response({'detail':'ISBN not found in catalog.'},status=404)
    copies=list(BookCopy.objects.filter(book=book,is_active=True).order_by('library_number'))
    occupied=set(Issue_Book.objects.filter(book=book,actual_return_date__isnull=True).values_list('library_number',flat=True))
    available=[{'library_number':copy.library_number,'condition':copy.condition} for copy in copies if copy.library_number not in occupied]
    return Response({'id':book.pk,'title':book.book_name,'isbn':book.isbnumber,
                     'author':book.author.author_name,'category':book.category.category_name,
                     'author':book.author.author_name,'category':book.category.category_name,
                     'total_copies':len(copies),'borrowed_copies':len(copies)-len(available),
                     'available_count':len(available),'available_copies':available})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def issue_checked(request):
    _guard(request)
    kind=request.data.get('kind','student')
    borrower_id=request.data.get('borrower_id')
    copy_number=str(request.data.get('library_number') or '').strip()
    if kind not in ('student','staff') or not borrower_id or not copy_number:
        raise ValidationError('Borrower, borrower type and physical library number are required.')
    try:
        with transaction.atomic():
            User=get_user_model()
            user=User.objects.select_for_update().get(pk=borrower_id,is_active=True)
            if kind=='student' and not _is_student(user):
                raise ValidationError('This borrower is not a current student.')
            if kind=='staff':
                from registry.models import StaffAssignment
                if not (user.is_superuser or StaffAssignment.objects.filter(user=user).exists()):
                    raise ValidationError('This borrower is not registered as staff.')
            copy_query=BookCopy.objects.select_for_update().select_related('book').filter(library_number=copy_number,is_active=True)
            if request.data.get('book_id'):
                copy_query=copy_query.filter(book_id=request.data['book_id'])
            copy=copy_query.get()
            existing=Issue_Book.objects.filter(borrower=user,actual_return_date__isnull=True)
            if Issue_Book.objects.filter(book_id=copy.book_id,library_number=copy_number,actual_return_date__isnull=True).exists():
                raise ValidationError('This physical copy has already been issued.')
            if kind=='student':
                if existing.count()>=STUDENT_MAX_ACTIVE: raise ValidationError('Student has reached the 3-book limit.')
                if existing.filter(issuedate__lt=timezone.localdate()-timedelta(days=LOAN_DAYS)).exists(): raise ValidationError('Return overdue books before borrowing again.')
                if existing.filter(book__isbnumber__iexact=copy.book.isbnumber).exists():
                    raise ValidationError('Student already has an active loan for this ISBN.')
            issue_date=timezone.localdate()
            loan=Issue_Book.objects.create(book=copy.book,borrower=user,library_number=copy_number,
                    issuedate=issue_date,returndate=issue_date+timedelta(days=LOAN_DAYS),issued_by=request.user)
            if kind=='staff':
                helper_ids=request.data.get('helper_student_ids',[])
                helper_regs=request.data.get('helper_student_reg_numbers',[])
                if not isinstance(helper_ids,list) or not isinstance(helper_regs,list):
                    raise ValidationError('Helpers must be supplied as lists.')
                helpers=User.objects.filter(
                    Q(pk__in=helper_ids)|Q(reg_number__in=helper_regs),
                    student_profile__status='ongoing',is_active=True).distinct()
                if helpers.count()!=len(set(map(str,helper_ids)))+len(set(map(str,helper_regs))):
                    raise ValidationError('One or more student helpers could not be matched uniquely.')
                if helpers.exists(): loan.helper_students.set(helpers)
    except BookCopy.MultipleObjectsReturned:
        raise ValidationError('Select a book before choosing its library number.')
    except (User.DoesNotExist,BookCopy.DoesNotExist):
        return Response({'detail':'Borrower or physical copy not found.'},status=404)
    except IntegrityError:
        raise ValidationError('This physical copy was issued in another transaction. Refresh availability.')
    return Response({'message':'Book issued successfully.','loan':_loan_payload(loan)},status=201)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def staff_bulk_issue(request):
    """Issue multiple ISBNs/quantities to one staff member, atomically.

    Each actual physical copy remains a distinct Issue_Book row.  Locks and
    the active-copy unique constraint prevent double-issuing under concurrency.
    """
    _guard(request)
    borrower_id = request.data.get('borrower_id')
    raw_items = request.data.get('items')
    helper_ids = request.data.get('helper_student_ids', [])
    helper_regs = request.data.get('helper_student_reg_numbers', [])
    if not borrower_id:
        raise ValidationError({'borrower_id': 'Verify a staff account first.'})
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 30:
        raise ValidationError({'items': 'Provide between 1 and 30 book-title rows.'})
    if not isinstance(helper_ids, list) or not isinstance(helper_regs, list):
        raise ValidationError({'helpers': 'Helpers must be provided as arrays.'})
    if len(helper_ids) > 50 or len(helper_regs) > 50:
        raise ValidationError({'helpers': 'Too many student helpers.'})

    # Normalize and combine repeated ISBN rows to avoid duplicate allocations.
    wanted = {}
    for i, row in enumerate(raw_items, 1):
        if not isinstance(row, dict):
            raise ValidationError({'items': f'Row {i} is invalid.'})
        isbn = str(row.get('isbn') or row.get('isbnumber') or '').strip()
        quantity = row.get('quantity')
        if not isbn or len(isbn) > 100:
            raise ValidationError({'items': f'Row {i}: enter a valid ISBN / book identifier.'})
        if isinstance(quantity, bool) or not str(quantity).isdigit() or int(quantity) < 1:
            raise ValidationError({'items': f'Row {i}: quantity must be a positive whole number.'})
        key = isbn.casefold()
        if key in wanted:
            wanted[key]['quantity'] += int(quantity)
        else:
            wanted[key] = {'isbn': isbn, 'quantity': int(quantity)}
    if sum(v['quantity'] for v in wanted.values()) > 100:
        raise ValidationError({'items': 'At most 100 physical copies can be issued in one transaction.'})

    User = get_user_model()
    from registry.models import StaffAssignment
    try:
        with transaction.atomic():
            staff = User.objects.select_for_update().get(pk=borrower_id, is_active=True)
            if not (staff.is_superuser or StaffAssignment.objects.filter(user=staff).exists()):
                raise ValidationError({'borrower_id': 'This user is not registered as staff.'})

            # Resolve student helpers before creating any loans.
            normalized_ids = set()
            normalized_regs = set()
            for value in helper_ids:
                if isinstance(value, bool) or not str(value).isdigit():
                    raise ValidationError({'helpers': 'Invalid helper ID.'})
                normalized_ids.add(int(value))
            for value in helper_regs:
                reg = str(value).strip()
                if reg:
                    normalized_regs.add(reg)
            helpers = list(User.objects.filter(
                Q(pk__in=normalized_ids) | Q(reg_number__in=normalized_regs),
                student_profile__status='ongoing', is_active=True).distinct())
            matched_ids = {u.pk for u in helpers}
            matched_regs = {u.reg_number for u in helpers}
            if not normalized_ids.issubset(matched_ids) or not normalized_regs.issubset(matched_regs):
                raise ValidationError({'helpers': 'One or more helpers are not current students.'})

            # Lock every relevant physical copy in a consistent order.
            books = list(Book.objects.filter(isbnumber__in=[v['isbn'] for v in wanted.values()]))
            by_isbn = {book.isbnumber.casefold(): book for book in books}
            if len(by_isbn) != len(wanted):
                missing = [v['isbn'] for k,v in wanted.items() if k not in by_isbn]
                raise ValidationError({'items': 'ISBN not found: ' + ', '.join(missing)})
            book_ids = [b.pk for b in by_isbn.values()]
            copies = list(BookCopy.objects.select_for_update().filter(
                book_id__in=book_ids, is_active=True).order_by('pk'))
            occupied = set(Issue_Book.objects.filter(
                actual_return_date__isnull=True, book_id__in=book_ids
            ).values_list('book_id', 'library_number'))
            available = {}
            for copy in copies:
                if (copy.book_id, copy.library_number) not in occupied:
                    available.setdefault(copy.book_id, []).append(copy)
            chosen = []
            for key, entry in wanted.items():
                book = by_isbn[key]
                free = available.get(book.pk, [])
                if len(free) < entry['quantity']:
                    raise ValidationError({'items': (
                        f'{book.book_name} ({book.isbnumber}): requested {entry["quantity"]}, '
                        f'but only {len(free)} physical copies are available. No books were issued.'
                    )})
                chosen.extend(free[:entry['quantity']])

            issue_date = timezone.localdate()
            due_date = issue_date + timedelta(days=LOAN_DAYS)
            issued = []
            for copy in chosen:
                loan = Issue_Book.objects.create(
                    book=copy.book, borrower=staff, library_number=copy.library_number,
                    issuedate=issue_date, returndate=due_date, issued_by=request.user,
                )
                if helpers:
                    loan.helper_students.set(helpers)
                issued.append({'id': loan.pk, 'book_name': copy.book.book_name,
                               'isbn': copy.book.isbnumber, 'library_number': copy.library_number})
    except User.DoesNotExist:
        return Response({'detail': 'Staff borrower not found.'}, status=404)
    except IntegrityError:
        raise ValidationError({'items': 'A physical copy was issued concurrently; no books were issued. Refresh availability.'})

    return Response({'message': f'{len(issued)} physical copies issued successfully.',
                     'borrower': _profile(staff), 'count': len(issued),
                     'issuedate': issue_date.isoformat(), 'due_date': due_date.isoformat(),
                     'loans': issued}, status=201)

# ASYV_LIBRARY_PICKER_V1
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def circulation_search(request):
    _guard(request)
    kind = request.query_params.get('kind', 'student')
    term = request.query_params.get('search', '').strip()[:200]
    try:
        page = max(1, int(request.query_params.get('page', 1)))
    except ValueError:
        raise ValidationError('Invalid page.')
    if not term:
        return Response({'results': [], 'count': 0})
    start = (page - 1) * 30
    if kind == 'book':
        qs = Book.objects.filter(Q(book_name__icontains=term) | Q(isbnumber__icontains=term)).select_related('author', 'category').order_by('book_name', 'pk')
        count = qs.count()
        rows = [{'id': b.pk, 'title': b.book_name, 'isbn': b.isbnumber,
                 'author': b.author.author_name, 'category': b.category.category_name} for b in qs[start:start+30]]
    elif kind in ('student', 'staff'):
        from registry.models import StaffAssignment
        from academics.models import ClassEnrollment
        qs = get_user_model().objects.filter(is_active=True).filter(Q(names__icontains=term) | Q(reg_number__icontains=term) | Q(email__icontains=term))
        if kind == 'student':
            qs = qs.filter(student_profile__status='ongoing').select_related('student_profile__family__grade')
        else:
            qs = qs.filter(Q(staff_assignments__isnull=False) | Q(is_superuser=True)).distinct()
        qs = qs.order_by('names', 'pk')
        count = qs.count()
        rows = []
        for u in qs[start:start+30]:
            row = {'id': u.pk, 'name': u.names, 'reg_number': u.reg_number, 'email': u.email}
            if kind == 'student':
                p = u.student_profile
                e = ClassEnrollment.objects.filter(student_id=p.pk).select_related('academic_class__level_combination__level', 'academic_class__level_combination__combination').order_by('-academic_class__academic_year__start_date', '-enrolled_on', '-pk').first()
                row.update(family=p.family.name if p.family_id else '', grade=p.family.grade.name if p.family_id and p.family.grade_id else '', class_name=e.academic_class.name if e else '')
            else:
                assignments = StaffAssignment.objects.filter(user=u).filter(Q(start_date__isnull=True)|Q(start_date__lte=timezone.localdate())).filter(Q(end_date__isnull=True)|Q(end_date__gte=timezone.localdate())).select_related('position','department').order_by('-is_primary','pk')
                row.update(position=', '.join(dict.fromkeys(a.position.name for a in assignments)), department=', '.join(dict.fromkeys(a.department.name for a in assignments)))
            rows.append(row)
    else:
        raise ValidationError('Invalid search type.')
    return Response({'results': rows, 'count': count})
