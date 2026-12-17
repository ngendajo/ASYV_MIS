from datetime import date, timedelta
from django.db import transaction, IntegrityError
from django.db.models import Prefetch, Q
from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from . import models as m, serializers as s
from .permissions import OperationalPermission, management, librarian, crc_staff, hod_departments, is_hod, teacher

class Base(viewsets.ModelViewSet):
    permission_classes=[IsAuthenticated,OperationalPermission]
    def perform_create(self,serializer):
        if self.area in ('staffing',) and not management(self.request.user): raise PermissionDenied()
        serializer.save()
    def perform_update(self,serializer):
        if self.area == 'staffing' and not management(self.request.user): raise PermissionDenied()
        serializer.save()
    def perform_destroy(self,obj):
        if self.area == 'staffing' and not management(self.request.user): raise PermissionDenied()
        # Avoid destroying appointment and report history.
        if self.area in ('staffing','teacher','department','school'): raise PermissionDenied('Historical records must not be deleted; close the appointment or amend the report.')
        obj.delete()

from rest_framework.pagination import PageNumberPagination

class LibraryThirtyPagination(PageNumberPagination):
    page_size = 30
    page_size_query_param = None

class LibrarySearchMixin:
    pagination_class = LibraryThirtyPagination
    library_search_fields = ()

    def get_queryset(self):
        qs = super().get_queryset().order_by('pk')
        term = self.request.query_params.get('search', '').strip()
        if term and self.library_search_fields:
            condition = Q()
            for name in self.library_search_fields:
                condition |= Q(**{name + '__icontains': term})
            qs = qs.filter(condition)
        return qs

class Authors(LibrarySearchMixin, Base): area='library'; queryset=m.Author.objects.all(); serializer_class=s.AuthorSerializer; library_search_fields=('author_name',)
class Categories(LibrarySearchMixin, Base): area='library'; queryset=m.Category.objects.all(); serializer_class=s.CategorySerializer; library_search_fields=('category_name',)
class Books(LibrarySearchMixin, Base): area='library'; queryset=m.Book.objects.select_related('author','category'); serializer_class=s.BookSerializer; library_search_fields=('book_name','isbnumber','author__author_name','category__category_name')
class Copies(LibrarySearchMixin, Base): area='library'; queryset=m.BookCopy.objects.select_related('book'); serializer_class=s.CopySerializer; library_search_fields=('library_number','condition','book__book_name','book__isbnumber')
class Issues(Base):
    pagination_class = LibraryThirtyPagination
    area='library'; queryset=m.Issue_Book.objects.select_related('borrower','book'); serializer_class=s.IssueSerializer
    def get_queryset(self):
        qs=super().get_queryset()
        if self.action == 'list':
            from academics.models import ClassEnrollment
            placements = ClassEnrollment.objects.filter(
                status='active', enrolled_on__lte=timezone.localdate()
            ).select_related(
                'academic_class__level_combination__level',
                'academic_class__level_combination__combination',
            ).order_by('-enrolled_on', '-pk')
            qs = qs.select_related('borrower__student_profile__family__grade').prefetch_related(
                Prefetch('borrower__student_profile__class_enrollments',
                         queryset=placements, to_attr='current_placements')
            )
        search=self.request.query_params.get('search','').strip()
        if search:
            qs=qs.filter(Q(borrower__names__icontains=search)|Q(borrower__reg_number__icontains=search)|Q(borrower__email__icontains=search)|Q(book__book_name__icontains=search)|Q(book__isbnumber__icontains=search)|Q(library_number__icontains=search))
        status=self.request.query_params.get('status','')
        if status=='active': qs=qs.filter(actual_return_date__isnull=True)
        elif status=='returned': qs=qs.filter(actual_return_date__isnull=False)
        elif status=='overdue': qs=qs.filter(actual_return_date__isnull=True,issuedate__lt=timezone.localdate()-timedelta(days=30))
        return qs
    def perform_create(self,serializer):
        # Preserve compatibility, but enforce exactly the same policy as checked issue endpoint.
        from .library_workflow import STUDENT_MAX_ACTIVE
        with transaction.atomic():
            user=serializer.validated_data['borrower']
            type(user).objects.select_for_update().get(pk=user.pk)
            n=serializer.validated_data['library_number']
            copy=m.BookCopy.objects.select_for_update().filter(book=serializer.validated_data['book'],library_number=n,is_active=True).first()
            if not copy:
                raise ValidationError('Choose a registered physical copy of the selected book.')
            if m.Issue_Book.objects.filter(book_id=copy.book_id,library_number=n,actual_return_date__isnull=True).exists():
                raise ValidationError('This physical copy is currently unavailable.')
            from registry.models import StudentProfile
            if StudentProfile.objects.filter(user=user,status='ongoing').exists():
                loans=m.Issue_Book.objects.filter(borrower=user,actual_return_date__isnull=True)
                if loans.count()>=STUDENT_MAX_ACTIVE or loans.filter(issuedate__lt=timezone.localdate()-timedelta(days=30)).exists():
                    raise ValidationError('Student has reached the loan limit or has overdue books.')
                if loans.filter(book__isbnumber__iexact=copy.book.isbnumber).exists():
                    raise ValidationError('Student already has this ISBN on loan.')
            serializer.save(issued_by=self.request.user, issuedate=timezone.localdate(), returndate=timezone.localdate()+timedelta(days=30))
    def perform_update(self,serializer):
        raise PermissionDenied('Loan transactions are immutable. Use Return to complete a loan.')
    def perform_destroy(self,obj):
        raise PermissionDenied('Historical loan transactions cannot be deleted.')
    @action(detail=True,methods=['post'])
    def return_book(self,request,pk=None):
        with transaction.atomic():
            loan=m.Issue_Book.objects.select_for_update().get(pk=self.get_object().pk)
            if loan.actual_return_date: raise ValidationError('This loan was already returned.')
            # A migrated loan can outlive its active catalog copy. Only close
            # the locked loan. Issuing a new loan still requires an active copy.
            returned_on = timezone.localdate()
            if returned_on < loan.issuedate:
                raise ValidationError('Return date cannot precede issue date.')
            loan.actual_return_date = returned_on
            loan.returned_by = request.user
            loan.save(update_fields=['actual_return_date', 'returned_by'])
        return Response(s.IssueSerializer(loan).data)

class Departments(Base): area='staffing'; queryset=m.LFHSSubDepartment.objects.all(); serializer_class=s.DepartmentSerializer
class Members(Base):
    area='staffing'; serializer_class=s.MemberSerializer
    def get_queryset(self):
        q=m.LFHSDepartmentMember.objects.select_related('teacher','department')
        return q if management(self.request.user) else q.filter(department_id__in=hod_departments(self.request.user))
class Leaders(Base):
    area='staffing'; serializer_class=s.LeaderSerializer
    def get_queryset(self):
        q=m.LFHSDepartmentLeader.objects.select_related('teacher','department')
        return q if management(self.request.user) else q.filter(department_id__in=hod_departments(self.request.user))
class Homerooms(Base):
    area='staffing'; serializer_class=s.HomeroomSerializer
    def get_queryset(self):
        q=m.HomeroomAssignment.objects.select_related('teacher','academic_class__academic_year','academic_class__level_combination__level','academic_class__level_combination__combination')
        year=self.request.query_params.get('academic_year')
        if year:
            if not year.isdecimal(): raise ValidationError('Invalid academic year.')
            q=q.filter(academic_class__academic_year_id=year)
        if management(self.request.user): return q
        members=m.LFHSDepartmentMember.objects.filter(department_id__in=hod_departments(self.request.user)).values('teacher_id')
        return q.filter(teacher_id__in=members)


class TeacherReports(Base):
    area='teacher';serializer_class=s.TeacherReportSerializer
    def get_queryset(self):
        q=m.WeeklyTeacherReport.objects.select_related('teacher','academic_year').prefetch_related('items')
        year_id = self.request.query_params.get('academic_year')
        if year_id:
            if not year_id.isdecimal(): raise ValidationError({'academic_year': 'Invalid academic year ID.'})
            q = q.filter(academic_year_id=int(year_id))
        if management(self.request.user):return q
        ids=list(hod_departments(self.request.user))
        member_ids=m.LFHSDepartmentMember.objects.filter(department_id__in=ids,end_date__isnull=True).values_list('teacher_id',flat=True)
        return q.filter(Q(teacher=self.request.user)|Q(teacher_id__in=member_ids)).distinct()
    def perform_create(self,serializer):
        if not teacher(self.request.user): raise PermissionDenied('Only a teacher may create their report.')
        serializer.save(teacher=self.request.user)
    def perform_update(self,serializer):
        if serializer.instance.teacher_id != self.request.user.pk and not management(self.request.user): raise PermissionDenied('Only the report author can edit their report.')
        if serializer.instance.status == 'submitted': raise PermissionDenied('Submitted reports are locked.')
        serializer.save()
    @action(detail=True,methods=['post'])
    def submit(self,request,pk=None):
        obj=self.get_object()
        if obj.teacher_id!=request.user.id and not management(request.user): raise PermissionDenied()
        obj.status='submitted';obj.submitted_at=timezone.now();obj.save(update_fields=['status','submitted_at'])
        return Response(s.TeacherReportSerializer(obj).data)

class TeacherItems(Base):
    area='teacher';serializer_class=s.TeacherReportItemSerializer
    def get_queryset(self):
        if management(self.request.user): return m.TeacherReportItem.objects.all()
        member_ids=m.LFHSDepartmentMember.objects.filter(department_id__in=hod_departments(self.request.user),end_date__isnull=True).values('teacher_id')
        return m.TeacherReportItem.objects.filter(Q(report__teacher=self.request.user)|Q(report__teacher_id__in=member_ids)).distinct()
    def perform_create(self,serializer):
        report=serializer.validated_data['report']
        if report.teacher_id != self.request.user.pk and not management(self.request.user):raise PermissionDenied()
        if report.status == 'submitted':raise ValidationError('Submitted reports cannot be changed.')
        serializer.save()
    def perform_update(self,serializer):
        if not management(self.request.user):
            if serializer.instance.report.teacher_id != self.request.user.pk:raise PermissionDenied()
            target=serializer.validated_data.get('report',serializer.instance.report)
            if target.teacher_id != self.request.user.pk:raise PermissionDenied('Cannot move an item to another teacher report.')
        if serializer.instance.report.status == 'submitted': raise ValidationError('Submitted reports cannot be changed.')
        serializer.save()

class HoDReports(Base):
    area='department';serializer_class=s.HoDReportSerializer
    def get_queryset(self):
        q=m.WeeklyHoDReport.objects.all()
        year_id = self.request.query_params.get('academic_year')
        if year_id:
            if not year_id.isdecimal(): raise ValidationError({'academic_year': 'Invalid academic year ID.'})
            q = q.filter(academic_year_id=int(year_id))
        return q if management(self.request.user) else q.filter(department_id__in=hod_departments(self.request.user))
    def perform_create(self,serializer):
        dep=serializer.validated_data['department']
        if not management(self.request.user) and dep.id not in hod_departments(self.request.user):raise PermissionDenied()
        serializer.save(submitted_by=self.request.user)
    def perform_update(self,serializer):
        dep=serializer.validated_data.get('department',serializer.instance.department)
        if not management(self.request.user) and dep.id not in hod_departments(self.request.user):raise PermissionDenied()
        serializer.save()

class SchoolReports(Base):
    area='school';queryset=m.ProgramWeeklyReport.objects.all();serializer_class=s.ProgramReportSerializer
    def get_queryset(self):
        q = super().get_queryset()
        year_id = self.request.query_params.get('academic_year')
        if year_id:
            if not year_id.isdecimal(): raise ValidationError({'academic_year': 'Invalid academic year ID.'})
            q = q.filter(academic_year_id=int(year_id))
        return q
    def perform_create(self,serializer):serializer.save(submitted_by=self.request.user)
class SchoolAbsences(Base):
    area='school';queryset=m.ProgramWeeklyAbsence.objects.all();serializer_class=s.ProgramAbsenceSerializer

class CRCReports(Base):
    area='crc';queryset=m.WeeklyCRCReport.objects.prefetch_related('items').all();serializer_class=s.CRCReportSerializer
    @action(detail=False,methods=['get'],url_path='by-date')
    def by_date(self,request):
        raw=request.query_params.get('reference_date')
        try:d=date.fromisoformat(raw)
        except (ValueError,TypeError):raise ValidationError({'reference_date':'Use YYYY-MM-DD.'})
        ws=d-timedelta(days=d.weekday())
        report=self.get_queryset().filter(week_start=ws).first()
        if report:return Response(self.get_serializer(report).data)
        # Legacy editor expects a week object for a week with no entries.
        return Response({'id':None,'reference_date':str(d),'week_start':str(ws),'week_end':str(ws+timedelta(days=6)),'items':[],'created_by_name':''})

class CRCItems(Base):
    area='crc';serializer_class=s.CRCItemSerializer
    def get_queryset(self):return m.WeeklyCRCItem.objects.filter(is_deleted=False).select_related('report')
    def perform_create(self,serializer):
        raw=self.request.data.get('reference_date')
        try:d=date.fromisoformat(raw)
        except (ValueError,TypeError):raise ValidationError({'reference_date':'Use YYYY-MM-DD.'})
        ws=d-timedelta(days=d.weekday())
        with transaction.atomic():
            report=m.WeeklyCRCReport.objects.filter(week_start=ws).first()
            if report is None:
                try:report=m.WeeklyCRCReport.objects.create(reference_date=d,created_by=self.request.user)
                except IntegrityError:report=m.WeeklyCRCReport.objects.get(week_start=ws)
            serializer.save(report=report)
    def perform_destroy(self,obj):
        obj.is_deleted=True;obj.save(update_fields=['is_deleted','updated_at'])

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def capabilities(request):
    u=request.user
    return Response({'library':librarian(u),'crc':crc_staff(u),'teacher':teacher(u),'hod':is_hod(u),'school':management(u),'staffing_write':management(u)})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def overview(request):
    u=request.user
    if not management(u) and not is_hod(u): raise PermissionDenied()
    reports=m.WeeklyTeacherReport.objects.all()
    if not management(u):
        member_ids=m.LFHSDepartmentMember.objects.filter(department_id__in=hod_departments(u),end_date__isnull=True).values('teacher_id')
        reports=reports.filter(teacher_id__in=member_ids)
    return Response({'teacher_reports':reports.count(),'hod_reports':m.WeeklyHoDReport.objects.count() if management(u) else m.WeeklyHoDReport.objects.filter(department_id__in=hod_departments(u)).count(),'crc_reports':m.WeeklyCRCReport.objects.count() if management(u) else None,'school_reports':m.ProgramWeeklyReport.objects.count() if management(u) else None,'library_active_loans':m.Issue_Book.objects.filter(actual_return_date__isnull=True).count() if management(u) else None})


# Read-only HoD teaching overview: reuses existing academic assignments, not a
# duplicate department-subject catalog. Only current department staff are shown.
def _fk_field(model, names):
    """Detect a supported FK on the installed academics schema."""
    return next((n for n in names if any(f.name == n and f.is_relation for f in model._meta.fields)), None)


def _display(value):
    if value is None:
        return "—"
    for field in ('name', 'title', 'subject_name', 'class_name', 'level_name', 'combination_name'):
        v = getattr(value, field, None)
        if v and not callable(v):
            return str(v)
    return str(value)


def _class_label(cls):
    if not cls:
        return 'Unspecified class'
    # Actual academic-class reference includes level/combination in level_combination.
    level_combination = getattr(cls, 'level_combination', None)
    level = getattr(level_combination, 'level', None)
    combination = getattr(level_combination, 'combination', None)
    bits = [_display(x) for x in (level, combination) if x is not None]
    if getattr(cls, 'section', None):
        bits.append(str(cls.section))
    return ' '.join(bits) if bits else _display(cls)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def hod_workload(request):
    """HoD sees department members' assignments and weekly report status.

    Accepts department (optional) and academic_year (optional). Counts and lists
    are filtered by BOTH membership and the selected year. No student PII leaks.
    The installed TeachingAssignment relations are introspected instead of
    assuming a new SubDepartmentSubject table.
    """
    user = request.user
    if not (management(user) or is_hod(user)):
        raise PermissionDenied('Only an HoD or school administrator can view this dashboard.')
    dep_param = request.query_params.get('department')
    year_param = request.query_params.get('academic_year')
    if dep_param and not dep_param.isdigit():
        raise ValidationError({'department': 'Choose a valid sub-department.'})
    if year_param and not year_param.isdigit():
        raise ValidationError({'academic_year': 'Choose a valid academic year.'})
    departments = m.LFHSSubDepartment.objects.filter(is_active=True)
    if not management(user):
        departments = departments.filter(id__in=hod_departments(user))
    if dep_param:
        departments = departments.filter(pk=int(dep_param))
    from academics.models import TeachingAssignment
    teacher_fk = _fk_field(TeachingAssignment, ('teacher', 'staff', 'user'))
    class_subject_fk = _fk_field(TeachingAssignment, ('class_subject', 'academic_class_subject'))
    combination_subject_fk = _fk_field(TeachingAssignment, ('combination_subject', 'subject_combination'))
    class_fk = _fk_field(TeachingAssignment, ('academic_class', 'school_class'))
    subject_fk = _fk_field(TeachingAssignment, ('subject',))
    if not teacher_fk:
        return Response({'detail': 'TeachingAssignment has no recognized teacher FK; map its schema before using the HoD teaching overview.'},status=501)
    report_filter = {'academic_year_id': int(year_param)} if year_param else {}
    result = []
    for dept in departments:
        # Include past appointments only if membership covered some of selected year.
        members = m.LFHSDepartmentMember.objects.filter(department=dept).select_related('teacher')
        if year_param:
            from registry.models import AcademicYear
            ay = AcademicYear.objects.filter(pk=int(year_param)).first()
            if ay:
                members = members.filter(start_date__lte=ay.end_date).filter(Q(end_date__isnull=True)|Q(end_date__gte=ay.start_date))
            else:
                raise ValidationError({'academic_year': 'No such academic year.'})
        else:
            members = members.filter(end_date__isnull=True)
        staff_ids = list(members.values_list('teacher_id',flat=True))
        leaders = m.LFHSDepartmentLeader.objects.filter(department=dept,end_date__isnull=True).select_related('teacher')
        assignment_qs = TeachingAssignment.objects.filter(**{teacher_fk+'__in':staff_ids})
        teacher_payload = []
        for member in members:
            teacher_id = member.teacher_id
            teacher_assignments = assignment_qs.filter(**{teacher_fk+'_id':teacher_id})
            assignments = []
            for record in teacher_assignments:
                cs = getattr(record,class_subject_fk,None) if class_subject_fk else None
                combo = getattr(record,combination_subject_fk,None) if combination_subject_fk else None
                cls = getattr(cs, 'academic_class', None) if cs else (getattr(record,class_fk,None) if class_fk else None)
                subject = getattr(cs,'subject',None) if cs else None
                if subject is None and combo is not None: subject=getattr(combo,'subject',None)
                if subject is None and subject_fk: subject=getattr(record,subject_fk,None)
                sub_subject = getattr(record,'sub_subject',None) or getattr(record,'subsubject',None)
                if sub_subject is None and cs is not None: sub_subject=getattr(cs,'sub_subject',None)
                if sub_subject is None and combo is not None: sub_subject=getattr(combo,'sub_subject',None)
                # Academic year belongs to class; some assignments have own AY.
                record_ay = getattr(record,'academic_year_id',None) or getattr(cls,'academic_year_id',None)
                if year_param and record_ay is not None and int(record_ay)!=int(year_param):continue
                assignments.append({'assignment_id':record.pk,'class_name':_class_label(cls),'class_id':cls.pk if cls else None,'subject_name':_display(subject),'sub_subject_name':_display(sub_subject) if sub_subject else None,'role':str(getattr(record,'role',None) or getattr(record,'assignment_role',None) or 'Teacher'),'academic_year_id':record_ay})
            # ASYV_HOD_SUBSUBJECT_ASSIGNMENTS_V1
            # Sub-subject assignments are separate from parent-subject assignments.
            # Only show actual assignments for this teacher, not all configured sub-subjects.
            from academics.models import SubSubjectAssignment
            sub_assignments = SubSubjectAssignment.objects.filter(
                teacher_id=teacher_id,
            ).select_related(
                'class_sub_subject__sub_subject',
                'class_sub_subject__class_subject__subject',
                'class_sub_subject__class_subject__academic_class__level_combination__level',
                'class_sub_subject__class_subject__academic_class__level_combination__combination',
            )
            if year_param:
                sub_assignments = sub_assignments.filter(
                    class_sub_subject__class_subject__academic_class__academic_year_id=int(year_param),
                    start_date__lte=ay.end_date,
                ).filter(Q(end_date__isnull=True) | Q(end_date__gte=ay.start_date))
            else:
                today = timezone.localdate()
                sub_assignments = sub_assignments.filter(start_date__lte=today).filter(
                    Q(end_date__isnull=True) | Q(end_date__gte=today))
            for sub_assignment in sub_assignments.order_by('class_sub_subject__class_subject__academic_class_id', 'class_sub_subject__sub_subject__name', 'pk'):
                css = sub_assignment.class_sub_subject
                parent = css.class_subject
                cls = parent.academic_class
                assignments.append({
                    'assignment_id': f'sub-{sub_assignment.pk}',
                    'class_name': _class_label(cls),
                    'class_id': cls.pk,
                    'subject_name': _display(parent.subject),
                    'sub_subject_name': _display(css.sub_subject),
                    'role': str(sub_assignment.role),
                    'academic_year_id': cls.academic_year_id,
                })
            assignments.sort(key=lambda row: (
                str(row.get('class_name') or '').casefold(),
                str(row.get('subject_name') or '').casefold(),
                str(row.get('sub_subject_name') or '').casefold(),
                str(row.get('assignment_id') or ''),
            ))
            reports = m.WeeklyTeacherReport.objects.filter(teacher_id=teacher_id,**report_filter)
            submitted = reports.filter(status='submitted').count()
            teacher_payload.append({'teacher_id':teacher_id,'teacher_name':member.teacher.get_full_name() or str(member.teacher),'assignments':assignments,'assignment_count':len(assignments),'report_count':reports.count(),'submitted_reports':submitted,'draft_reports':reports.count()-submitted})
        result.append({'department_id':dept.pk,'department_name':dept.name,'leaders':[{'name':r.teacher.get_full_name() or str(r.teacher),'role':r.role} for r in leaders], 'teachers':teacher_payload,'teacher_count':len(teacher_payload),'assignment_count':sum(x['assignment_count'] for x in teacher_payload),'report_count':sum(x['report_count'] for x in teacher_payload)})
    return Response({'departments': result,'academic_year':int(year_param) if year_param else None,'scope':'Assigned teachers and their teaching records; membership does not assign departmental ownership of a subject.'})
