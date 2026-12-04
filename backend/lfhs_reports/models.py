from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, F
from django.utils import timezone

U = settings.AUTH_USER_MODEL

class Author(models.Model):
    author_name = models.CharField(max_length=500, unique=True)
    def __str__(self): return self.author_name

class Category(models.Model):
    category_name = models.CharField(max_length=500, unique=True)
    def __str__(self): return self.category_name

class Book(models.Model):
    book_name = models.CharField(max_length=500)
    isbnumber = models.CharField(max_length=100, blank=True)
    number_of_books = models.PositiveIntegerField(default=0)  # legacy catalog quantity
    category = models.ForeignKey(Category,on_delete=models.PROTECT,related_name='books')
    author = models.ForeignKey(Author,on_delete=models.PROTECT,related_name='books')
    price = models.DecimalField(max_digits=10,decimal_places=2,default=0)
    class Meta: ordering = ['book_name']
    def __str__(self): return self.book_name

class BookCopy(models.Model):
    book = models.ForeignKey(Book,on_delete=models.PROTECT,related_name='copies')
    library_number = models.CharField(max_length=30)
    is_active = models.BooleanField(default=True)
    condition = models.CharField(max_length=40,default='good')
    class Meta:
        ordering = ['book__book_name','library_number']
        constraints = [models.UniqueConstraint(fields=['book','library_number'],name='ops_unique_book_copy_per_book')]
    def __str__(self): return f'{self.book.book_name} #{self.library_number}'

class Issue_Book(models.Model):
    # Preserves the original name and borrower / helper-student semantics.
    book = models.ForeignKey(Book,on_delete=models.PROTECT,related_name='issues')
    borrower = models.ForeignKey(U,on_delete=models.PROTECT,related_name='borrow')
    library_number = models.CharField(max_length=30)
    issuedate = models.DateField(default=timezone.localdate)
    returndate = models.DateField(null=True,blank=True)  # expected due date, unknown for migrated historical loans
    actual_return_date = models.DateField(null=True,blank=True)
    helper_students = models.ManyToManyField(U,related_name='helped_borrows',blank=True)
    issued_by = models.ForeignKey(
                U,
                on_delete=models.PROTECT,
                null=True,
                blank=True,
                related_name='library_issued'
            )
    returned_by = models.ForeignKey(U,on_delete=models.PROTECT,null=True,blank=True,related_name='library_received')
    class Meta:
        constraints = [models.UniqueConstraint(fields=['book','library_number'],condition=Q(actual_return_date__isnull=True),name='ops_one_active_book_copy_loan')]
        ordering = ['-issuedate','-id']
    def clean(self):
        if self.returndate and self.issuedate and self.returndate < self.issuedate: raise ValidationError('Due date cannot precede issue date.')
        if self.actual_return_date and self.issuedate and self.actual_return_date < self.issuedate: raise ValidationError('Return date cannot precede issue date.')
        if self.library_number:
            copy = BookCopy.objects.filter(book_id=self.book_id,library_number=self.library_number).first()
            if not copy or not copy.is_active or (self.book_id and copy.book_id != self.book_id):
                raise ValidationError('Choose an active registered copy belonging to this book.')
    def __str__(self): return f'{self.book.book_name} - {self.borrower} - #{self.library_number}'

class LFHSSubDepartment(models.Model):
    name = models.CharField(max_length=150,unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name

class LFHSDepartmentMember(models.Model):
    department = models.ForeignKey(LFHSSubDepartment,on_delete=models.PROTECT,related_name='members')
    teacher = models.ForeignKey(U,on_delete=models.PROTECT,related_name='lfhs_department_memberships')
    start_date = models.DateField()
    end_date = models.DateField(null=True,blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['department','teacher'],condition=Q(end_date__isnull=True),name='ops_unique_active_dept_member')]
    def clean(self):
        if self.end_date and self.end_date < self.start_date: raise ValidationError('End date precedes start date.')

class LFHSDepartmentLeader(models.Model):
    ROLES = [('hod','Head of Department'),('deputy','Deputy Head of Department')]
    department = models.ForeignKey(LFHSSubDepartment,on_delete=models.PROTECT,related_name='leaders')
    teacher = models.ForeignKey(U,on_delete=models.PROTECT,related_name='lfhs_department_leadership')
    role = models.CharField(max_length=12,choices=ROLES)
    start_date = models.DateField()
    end_date = models.DateField(null=True,blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['department','role'],condition=Q(end_date__isnull=True),name='ops_unique_active_dept_leader')]
    def clean(self):
        if self.end_date and self.end_date < self.start_date: raise ValidationError('End date precedes start date.')

class HomeroomAssignment(models.Model):
    ROLES = [('lead','Homeroom Teacher'),('assistant','Assistant Homeroom Teacher')]
    academic_class = models.ForeignKey('academics.AcademicClass',on_delete=models.PROTECT,related_name='ops_homeroom_assignments')
    teacher = models.ForeignKey(U,on_delete=models.PROTECT,related_name='ops_homerooms')
    role = models.CharField(max_length=12,choices=ROLES)
    start_date = models.DateField()
    end_date = models.DateField(null=True,blank=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['academic_class'],condition=Q(role='lead',end_date__isnull=True),name='ops_one_active_homeroom_lead'),
            models.UniqueConstraint(fields=['academic_class','teacher','role'],condition=Q(end_date__isnull=True),name='ops_one_active_homeroom_role'),
        ]
    def clean(self):
        if self.end_date and self.end_date < self.start_date: raise ValidationError('End date precedes start date.')

class WeeklyTeacherReport(models.Model):
    academic_year = models.ForeignKey('registry.AcademicYear',on_delete=models.PROTECT)
    teacher = models.ForeignKey(U,on_delete=models.PROTECT,related_name='ops_weekly_teacher_reports')
    week_start = models.DateField()
    week_end = models.DateField()
    week_number = models.PositiveIntegerField(null=True,blank=True)
    other_notes = models.TextField(blank=True)
    status = models.CharField(max_length=12,choices=[('draft','Draft'),('submitted','Submitted')],default='draft')
    submitted_at = models.DateTimeField(null=True,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['academic_year','week_start','teacher'],name='ops_unique_weekly_teacher')]
        ordering = ['-week_start','-id']
    def clean(self):
        if self.week_start and (self.week_start.weekday()!=0 or self.week_end != self.week_start+timedelta(days=4)): raise ValidationError('Teacher report must run Monday to Friday.')

class TeacherReportItem(models.Model):
    # ASYV_MULTICLASS_ASSESSMENTS_V1
    assessment_class_subjects = models.ManyToManyField('academics.ClassSubject', blank=True, related_name='multi_class_assessments')
    # ASYV_REPORT_SUBSUBJECT_V1
    class_sub_subject = models.ForeignKey('academics.ClassSubSubject', on_delete=models.PROTECT, null=True, blank=True, related_name='teacher_report_items')
    homeroom_class = models.ForeignKey('academics.AcademicClass', on_delete=models.PROTECT, null=True, blank=True, related_name='homeroom_report_items')
    TYPES = [('homeroom','Homeroom'),('assessment','Assessment'),('notebook','Notebook'),('incident','Incident / mentorship'),('reflection','Reflection'),('project','Project')]
    report = models.ForeignKey(WeeklyTeacherReport,on_delete=models.CASCADE,related_name='items')
    kind = models.CharField(max_length=20,choices=TYPES)
    title = models.CharField(max_length=250,blank=True)
    description = models.TextField(blank=True)
    count = models.PositiveIntegerField(default=0)
    priority = models.PositiveSmallIntegerField(default=3)
    is_resolved = models.BooleanField(default=False)
    class_subject = models.ForeignKey('academics.ClassSubject',on_delete=models.PROTECT,null=True,blank=True)

class WeeklyHoDReport(models.Model):
    academic_year = models.ForeignKey('registry.AcademicYear',on_delete=models.PROTECT)
    department = models.ForeignKey(LFHSSubDepartment,on_delete=models.PROTECT,related_name='weekly_reports')
    week_start = models.DateField()
    week_end = models.DateField()
    collaboration_teamwork = models.TextField(blank=True)
    hod_notes_reflections = models.TextField(blank=True)
    submitted_by = models.ForeignKey(U,on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['academic_year','week_start','department'],name='ops_unique_hod_week')]
    def clean(self):
        if self.week_start and (self.week_start.weekday()!=0 or self.week_end != self.week_start+timedelta(days=4)): raise ValidationError('HoD report must run Monday to Friday.')

class ProgramWeeklyReport(models.Model):
    academic_year = models.ForeignKey('registry.AcademicYear',on_delete=models.PROTECT)
    week_start = models.DateField()
    week_end = models.DateField()
    term = models.PositiveSmallIntegerField(null=True,blank=True)
    submitted_by = models.ForeignKey(U,on_delete=models.PROTECT)
    planned_activities = models.TextField(blank=True)
    additional_events = models.TextField(blank=True)
    successes = models.TextField(blank=True)
    challenges = models.TextField(blank=True)
    reflections = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['academic_year','week_start'],name='ops_unique_program_week')]
    def clean(self):
        if self.week_start and (self.week_start.weekday()!=0 or self.week_end != self.week_start+timedelta(days=4)): raise ValidationError('School report must run Monday to Friday.')

class ProgramWeeklyAbsence(models.Model):
    report = models.ForeignKey(ProgramWeeklyReport,on_delete=models.CASCADE,related_name='absences')
    student = models.ForeignKey(U,on_delete=models.PROTECT)
    reason = models.CharField(max_length=200,blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['report','student'],name='ops_unique_school_absence')]

class WeeklyCRCReport(models.Model):
    # Same one-report-per-Monday convention and Monday-Sunday range as old system.
    reference_date = models.DateField()
    week_start = models.DateField(db_index=True)
    week_end = models.DateField(db_index=True)
    created_by = models.ForeignKey(U,on_delete=models.SET_NULL,null=True,related_name='ops_crc_reports_created')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['week_start'],name='ops_unique_crc_week')]
        ordering = ['-week_start','-created_at']
    def compute_week(self):
        start=self.reference_date-timedelta(days=self.reference_date.weekday())
        return start,start+timedelta(days=6)
    def save(self,*args,**kwargs):
        if self.reference_date: self.week_start,self.week_end=self.compute_week()
        self.full_clean()
        return super().save(*args,**kwargs)

class WeeklyCRCItem(models.Model):
    SECTIONS = [('CRC_SUCCESS','Success'),('CRC_CHALLENGE','Challenges & Actions Taken'),('CRC_RECOMMENDATION','Recommendations'),('ALUMNI','Alumni Activities Done'),('PARTNERSHIP','Partnership Updates')]
    report = models.ForeignKey(WeeklyCRCReport,on_delete=models.CASCADE,related_name='items')
    section = models.CharField(max_length=50,choices=SECTIONS)
    description = models.TextField(blank=True,default='')
    order = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)
    class Meta: ordering = ['section','order','id']


# ASYV legacy project migration: historical projects may not yet have an AcademicClass.
# When historical ClassSubject records are created, attach them to the preserved projects.
class ProjectList(models.Model):
    academic_year = models.ForeignKey('registry.AcademicYear', on_delete=models.PROTECT, related_name='lfhs_projects')
    class_subject = models.ForeignKey('academics.ClassSubject', on_delete=models.PROTECT,
                                      null=True, blank=True, related_name='lfhs_projects')
    class_sub_subject = models.ForeignKey('academics.ClassSubSubject', on_delete=models.PROTECT,
                                          null=True, blank=True, related_name='lfhs_projects')
    title = models.CharField(max_length=500)
    description = models.TextField(blank=True, default='')
    term = models.CharField(max_length=50, blank=True, default='')
    created_at = models.DateTimeField(default=timezone.now)
    # ASYV_WEEKLY_PROJECT_V1
    assigned_on = models.DateField(null=True, blank=True)
    due_on = models.DateField(null=True, blank=True)
    expected_count = models.PositiveIntegerField(null=True, blank=True)
    count_unit = models.CharField(max_length=10, choices=[('students','Students'),('groups','Groups')], default='students')
    registered_by = models.ForeignKey(U, on_delete=models.PROTECT, null=True, blank=True, related_name='registered_lfhs_projects')
    legacy_project_id = models.BigIntegerField(unique=True, null=True, blank=True, editable=False)
    legacy_combination_subject_id = models.BigIntegerField(null=True, blank=True, editable=False)
    legacy_level = models.CharField(max_length=30, blank=True, default='')
    legacy_combination = models.CharField(max_length=120, blank=True, default='')
    legacy_subject = models.CharField(max_length=120, blank=True, default='')
    class_mapping_status = models.CharField(max_length=40, default='pending_historical_class')

    class Meta:
        ordering = ['-created_at', '-id']

    def clean(self):
        super().clean()
        if self.class_subject_id and self.academic_year_id:
            if self.class_subject.academic_class.academic_year_id != self.academic_year_id:
                raise ValidationError({'class_subject': 'Project class must belong to its academic year.'})
        if self.class_sub_subject_id:
            if not self.class_subject_id or self.class_sub_subject.class_subject_id != self.class_subject_id:
                raise ValidationError({'class_sub_subject': 'Subsubject must belong to project class subject.'})

    def __str__(self):
        return self.title


class ProjectReport(models.Model):
    project_list = models.ForeignKey(ProjectList, on_delete=models.CASCADE, related_name='reports')
    description = models.TextField(blank=True, default='')
    status = models.CharField(max_length=50)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    weekly_report = models.ForeignKey(WeeklyTeacherReport, on_delete=models.PROTECT, null=True, blank=True, related_name='project_updates')
    expected_count = models.PositiveIntegerField(null=True, blank=True)
    completed_count = models.PositiveIntegerField(null=True, blank=True)
    challenges = models.TextField(blank=True, default='')
    next_steps = models.TextField(blank=True, default='')
    legacy_report_id = models.BigIntegerField(unique=True, null=True, blank=True, editable=False)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [models.UniqueConstraint(fields=['project_list','weekly_report'], name='ops_project_weekly_teacher_unique')]
