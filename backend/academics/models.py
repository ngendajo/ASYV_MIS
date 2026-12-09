from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, F

# Additive module: the existing registry tables are NOT recreated.
class Validated(models.Model):
    class Meta:
        abstract = True
    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

class LevelCombination(Validated):
    level = models.ForeignKey('registry.Level', on_delete=models.PROTECT)
    combination = models.ForeignKey('registry.Combination', on_delete=models.PROTECT, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['level', 'combination'], name='acad_unique_level_comb'), models.UniqueConstraint(fields=['level'], condition=Q(combination__isnull=True), name='acad_unique_level_without_comb')]
    def __str__(self): return f'{self.level} {self.combination}' if self.combination_id else str(self.level)

class AcademicClass(Validated):
    academic_year = models.ForeignKey('registry.AcademicYear', on_delete=models.PROTECT)
    level_combination = models.ForeignKey(LevelCombination, on_delete=models.PROTECT)
    section = models.CharField(max_length=20, blank=True, default='')
    grade = models.ForeignKey('registry.Grade', null=True, blank=True, on_delete=models.PROTECT)
    is_active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['academic_year', 'level_combination', 'section'], name='acad_unique_class')]
    @property
    def name(self):
        return f'{self.level_combination}{(" " + self.section) if self.section else ""}'
    def clean(self):
        self.section = (self.section or '').strip().upper()
        if self.grade_id and self.academic_year_id:
            y = self.academic_year
            g = self.grade
            if y.start_date < g.start_academic_year.start_date or (g.end_academic_year_id and y.start_date > g.end_academic_year.end_date):
                raise ValidationError({'grade': 'Cohort does not span this academic year.'})
    def __str__(self): return f'{self.academic_year} · {self.name}'

class Subject(Validated):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=30, unique=True)
    department = models.ForeignKey('registry.Department', on_delete=models.PROTECT, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name

class SubSubject(Validated):
    """Reusable child subject; its parent owns the official curriculum."""
    parent_subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='sub_subjects')
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30, blank=True, default='')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['parent_subject__name', 'name']
        constraints = [models.UniqueConstraint(fields=['parent_subject', 'name'], name='acad_unique_parent_subsubject')]

    def __str__(self):
        return f'{self.parent_subject.name} / {self.name}'


class Curriculum(Validated):
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    level = models.ForeignKey('registry.Level', on_delete=models.PROTECT)
    version = models.CharField(max_length=60)
    title = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['subject', 'level', 'version'], name='acad_unique_curriculum_version')]
    def __str__(self): return f'{self.subject} · {self.level} · {self.version}'

class CombinationSubject(Validated):
    level_combination = models.ForeignKey(LevelCombination, on_delete=models.PROTECT, related_name='subject_links')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    curriculum = models.ForeignKey(Curriculum, on_delete=models.PROTECT, null=True,blank=True)
    planned_periods = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['level_combination', 'subject'], name='acad_unique_comb_subject')]
    def clean(self):
        if self.curriculum_id:
            c = self.curriculum
            if c.subject_id != self.subject_id or (self.level_combination_id and c.level_id != self.level_combination.level_id):
                raise ValidationError('Curriculum must match this subject and level.')

class ClassSubject(Validated):
    academic_class = models.ForeignKey(AcademicClass, on_delete=models.PROTECT, related_name='class_subjects')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    curriculum = models.ForeignKey(Curriculum, on_delete=models.PROTECT , null=True,blank=True)
    planned_periods = models.PositiveIntegerField(default=0)
    credits = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['academic_class', 'subject'], name='acad_unique_class_subject'), models.CheckConstraint(condition=Q(credits__isnull=True) | Q(credits__gte=0), name='acad_cs_credits_nonnegative')]
    def clean(self):
        if self.curriculum_id and (self.curriculum.subject_id != self.subject_id or (self.academic_class_id and self.curriculum.level_id != self.academic_class.level_combination.level_id)):
            raise ValidationError('Curriculum must match the class level and subject.')
    def __str__(self): return f'{self.academic_class} · {self.subject}'
class ClassSubSubject(Validated):
    """A sub-subject configured for one class subject; coverage is derived, not duplicated."""
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='sub_subjects')
    sub_subject = models.ForeignKey(SubSubject, on_delete=models.PROTECT)
    is_active = models.BooleanField(default=True)
    credits = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['class_subject', 'sub_subject'], name='acad_unique_class_subsubject'), models.CheckConstraint(condition=Q(credits__isnull=True) | Q(credits__gte=0), name='acad_css_credits_nonnegative')]
    def clean(self):
        if self.class_subject_id and self.sub_subject_id and self.sub_subject.parent_subject_id != self.class_subject.subject_id:
            raise ValidationError({'sub_subject': 'Sub-subject must belong to the class parent subject.'})
    def __str__(self):
        return f'{self.class_subject} / {self.sub_subject.name}'



class CurriculumUnit(Validated):
    curriculum = models.ForeignKey(Curriculum, on_delete=models.PROTECT, related_name='units')
    number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=250)
    class Meta:
        ordering = ['number', 'id']
        constraints = [models.UniqueConstraint(fields=['curriculum', 'number'], name='acad_unique_unit_number')]
    def __str__(self): return f'{self.number}. {self.title}'

class CurriculumTopic(Validated):
    unit = models.ForeignKey(CurriculumUnit, on_delete=models.PROTECT, related_name='topics')
    number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=250)
    planned_periods = models.PositiveSmallIntegerField(default=0)
    class Meta:
        ordering = ['number', 'id']
        constraints = [models.UniqueConstraint(fields=['unit', 'number'], name='acad_unique_topic_number')]
    def __str__(self): return f'{self.unit}: {self.number}. {self.title}'
class SubSubjectTopicAllocation(Validated):
    """A topic has ONE primary owner in a class subject, preventing double-counting."""
    class_sub_subject = models.ForeignKey(ClassSubSubject, on_delete=models.PROTECT, related_name='topic_allocations')
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='sub_topic_allocations')
    topic = models.ForeignKey(CurriculumTopic, on_delete=models.PROTECT, related_name='sub_subject_allocations')
    allocated_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['class_subject', 'topic'], name='acad_one_sub_owner_per_topic')]
    def clean(self):
        if not self.class_sub_subject_id or not self.topic_id: return
        css = self.class_sub_subject
        if self.class_subject_id != css.class_subject_id:
            raise ValidationError({'class_subject': 'Class subject must match the assigned sub-subject.'})
        if self.topic.unit.curriculum_id != css.class_subject.curriculum_id:
            raise ValidationError({'topic': 'Topic is outside the parent class curriculum.'})
        other = type(self).objects.filter(topic_id=self.topic_id, class_sub_subject__class_subject_id=css.class_subject_id).exclude(pk=self.pk)
        if other.exists():
            raise ValidationError({'topic': 'Topic already allocated to another sub-subject in this class.'})
        if TopicProgress.objects.filter(class_subject=css.class_subject, topic_id=self.topic_id).exists() and not self.pk:
            raise ValidationError({'topic': 'Topic has existing progress. Review responsibility before allocation.'})


class SubSubjectAssignment(Validated):
    class Role(models.TextChoices):
        LEAD = 'lead', 'Lead teacher'
        CO = 'co', 'Co-teacher'
    class_sub_subject = models.ForeignKey(ClassSubSubject, on_delete=models.PROTECT, related_name='assignments')
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=4, choices=Role.choices, default=Role.LEAD)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    end_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['class_sub_subject'], condition=Q(role='lead', end_date__isnull=True), name='acad_one_sub_lead'),
            models.UniqueConstraint(fields=['class_sub_subject','teacher'], condition=Q(end_date__isnull=True), name='acad_one_sub_teacher'),
            models.CheckConstraint(condition=Q(end_date__isnull=True) | Q(end_date__gte=F('start_date')), name='acad_sub_assignment_dates'),
        ]
    def clean(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'End date cannot precede start date.'})
        if self.pk:
            old = type(self).objects.get(pk=self.pk)
            if any(getattr(self,f) != getattr(old,f) for f in ('class_sub_subject_id','teacher_id','role','start_date','created_by_id')):
                raise ValidationError('Historical teacher assignment identity cannot be overwritten.')
            if old.end_date and (self.end_date != old.end_date or self.end_reason != old.end_reason):
                raise ValidationError('Closed assignments are immutable.')


class TeachingAssignment(Validated):
    class Role(models.TextChoices):
        LEAD = 'lead', 'Lead'
        CO = 'co', 'Co-teacher'
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='assignments')
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=4, choices=Role.choices)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    end_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['class_subject'], condition=Q(role='lead', end_date__isnull=True), name='acad_one_current_lead'),
            models.UniqueConstraint(fields=['class_subject', 'teacher'], condition=Q(end_date__isnull=True), name='acad_one_active_teacher_subject'),
            models.CheckConstraint(condition=Q(end_date__isnull=True) | Q(end_date__gte=F('start_date')), name='acad_valid_assignment_dates'),
        ]
    def clean(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError('End date is before start date.')
        if self.pk:
            prior = type(self).objects.get(pk=self.pk)
            immutable = ('class_subject_id', 'teacher_id', 'role', 'start_date', 'created_by_id')
            if any(getattr(prior, x) != getattr(self, x) for x in immutable):
                raise ValidationError('Assignments are historical records: end the assignment and create a new one.')
            if prior.end_date and (self.end_date != prior.end_date or self.end_reason != prior.end_reason):
                raise ValidationError('A closed assignment is immutable.')
    def __str__(self): return f'{self.teacher} · {self.class_subject} · {self.role}'

class TeachingActivity(Validated):
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='activities')
    class_sub_subject = models.ForeignKey(ClassSubSubject, null=True, blank=True, on_delete=models.PROTECT, related_name='activities')
    teaching_date = models.DateField()
    term = models.ForeignKey('registry.Term', on_delete=models.PROTECT)
    periods_delivered = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=250)
    notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    def clean(self):
        if self.class_sub_subject_id and self.class_subject_id and self.class_sub_subject.class_subject_id != self.class_subject_id:
            raise ValidationError({'class_sub_subject':'Sub-subject is not part of this class subject.'})
                
        if self.term_id and not (self.term.start_date <= self.teaching_date <= self.term.end_date):
            raise ValidationError({'teaching_date': 'Date must fall within the selected term.'})
        if self.class_subject_id and self.term_id and self.term.academic_year_id != self.class_subject.academic_class.academic_year_id:
            raise ValidationError({'term': 'Term and academic class must belong to the same academic year.'})
        if self.periods_delivered < 1:
            raise ValidationError({'periods_delivered': 'Must be at least one.'})

class TeachingActivityParticipant(Validated):
    activity = models.ForeignKey(TeachingActivity, on_delete=models.PROTECT, related_name='participants')
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    periods_contributed = models.PositiveSmallIntegerField(default=1)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['activity', 'teacher'], name='acad_unique_activity_teacher')]

class TeachingActivityTopic(Validated):
    activity = models.ForeignKey(TeachingActivity, on_delete=models.PROTECT, related_name='topic_links')
    topic = models.ForeignKey(CurriculumTopic, on_delete=models.PROTECT)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['activity', 'topic'], name='acad_unique_activity_topic')]
    def clean(self):
        if self.activity_id and self.topic_id and self.topic.unit.curriculum_id != self.activity.class_subject.curriculum_id:
            raise ValidationError('Topic is not part of the class subject curriculum.')

class TopicProgress(Validated):
    class Status(models.TextChoices):
        NOT_STARTED = 'not_started', 'Not started'
        IN_PROGRESS = 'in_progress', 'In progress'
        COMPLETED = 'completed', 'Completed'
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='progress')
    topic = models.ForeignKey(CurriculumTopic, on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.NOT_STARTED)
    start_date = models.DateField(null=True, blank=True)
    completed_date = models.DateField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['class_subject', 'topic'], name='acad_unique_topic_progress')]
    def clean(self):
        if self.topic_id and self.class_subject_id and self.topic.unit.curriculum_id != self.class_subject.curriculum_id:
            raise ValidationError('Topic does not belong to this class subject curriculum.')
        if self.status == self.Status.COMPLETED and not self.completed_date:
            raise ValidationError({'completed_date': 'Completion date required.'})
        if self.status != self.Status.COMPLETED and self.completed_date:
            raise ValidationError({'completed_date': 'Only completed topics have completion dates.'})
        if self.completed_date and self.start_date and self.completed_date < self.start_date:
            raise ValidationError('Completion date cannot precede start date.')

class TopicProgressHistory(models.Model):
    progress = models.ForeignKey(TopicProgress, on_delete=models.PROTECT, related_name='history')
    status_before = models.CharField(max_length=16)
    status_after = models.CharField(max_length=16)
    start_date_before = models.DateField(null=True, blank=True)
    start_date_after = models.DateField(null=True, blank=True)
    completed_date_before = models.DateField(null=True, blank=True)
    completed_date_after = models.DateField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    changed_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-changed_at', '-id']

class ClassEnrollment(Validated):
    """Authoritative dated class placement. Registry StudentAcademicRecord stays archived."""
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        TRANSFERRED = 'transferred', 'Transferred'
        COMPLETED = 'completed', 'Completed'
        WITHDRAWN = 'withdrawn', 'Withdrawn'

    academic_class = models.ForeignKey(AcademicClass, on_delete=models.PROTECT, related_name='enrollments')
    student = models.ForeignKey('registry.StudentProfile', on_delete=models.PROTECT, related_name='class_enrollments')
    enrolled_on = models.DateField()
    exited_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.ACTIVE)
    exit_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-enrolled_on', '-id']
        constraints = [
            models.UniqueConstraint(fields=['student', 'academic_class'],
                condition=Q(status='active'), name='acad_one_active_student_in_class'),
            models.CheckConstraint(condition=Q(exited_on__isnull=True) | Q(exited_on__gte=F('enrolled_on')),
                name='acad_enrollment_dates_valid'),
            models.CheckConstraint(
                condition=(Q(status='active', exited_on__isnull=True) |
                           Q(status__in=['transferred', 'completed', 'withdrawn'], exited_on__isnull=False)),
                name='acad_enrollment_status_dates'),
        ]

    def clean(self):
        super().clean()
        if self.exited_on and self.exited_on < self.enrolled_on:
            raise ValidationError({'exited_on': 'Exit date cannot precede enrollment date.'})
        if self.status == self.Status.ACTIVE and self.exited_on is not None:
            raise ValidationError({'status': 'Active placement cannot have an exit date.'})
        if self.status != self.Status.ACTIVE and self.exited_on is None:
            raise ValidationError({'exited_on': 'Closed placement requires an exit date.'})
        if not self.student_id or not self.academic_class_id:
            return
        ac = self.academic_class
        ay = ac.academic_year
        if not ay.start_date <= self.enrolled_on <= ay.end_date:
            raise ValidationError({'enrolled_on': 'Enrollment date must be within the academic year.'})
        if self.exited_on and not ay.start_date <= self.exited_on <= ay.end_date:
            raise ValidationError({'exited_on': 'Exit date must be within the academic year.'})
        # Date intervals are inclusive. Prevent overlap in the same academic year,
        # including transfers back into a previously attended section.
        others = type(self).objects.filter(
            student_id=self.student_id,
            academic_class__academic_year_id=ac.academic_year_id,
            enrolled_on__lte=self.exited_on or ay.end_date,
        ).filter(Q(exited_on__isnull=True) | Q(exited_on__gte=self.enrolled_on)).exclude(pk=self.pk)
        if others.exists():
            raise ValidationError('The student has another overlapping class enrollment in this academic year.')
        # Never modify the identity of a recorded placement; create a transfer instead.
        if self.pk:
            original = type(self).objects.get(pk=self.pk)
            if (original.student_id, original.academic_class_id, original.enrolled_on) != (
                self.student_id, self.academic_class_id, self.enrolled_on
            ):
                raise ValidationError('Historical placement identity is immutable. Use the transfer workflow.')
            if original.status != self.Status.ACTIVE and (
                original.status != self.status or original.exited_on != self.exited_on or original.exit_reason != self.exit_reason
            ):
                raise ValidationError('Closed historical placements cannot be rewritten.')

    def __str__(self):
        return f'{self.student} · {self.academic_class} · {self.status}'


class ClassEnrollmentEvent(models.Model):
    """Append-only audit of placements, transfers, and closure."""
    enrollment = models.ForeignKey(ClassEnrollment, on_delete=models.PROTECT, related_name='events')
    event_type = models.CharField(max_length=20, choices=[
        ('enrolled', 'Enrolled'), ('transferred', 'Transferred'),
        ('completed', 'Completed'), ('withdrawn', 'Withdrawn'),
        ('legacy_import', 'Historical import'),
    ])
    event_date = models.DateField()
    note = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'{self.enrollment_id} · {self.event_type} · {self.event_date}'


from django.core.validators import MinValueValidator as _HistoricalMinValueValidator, MaxValueValidator as _HistoricalMaxValueValidator

class HistoricalSubjectMark(Validated):
    """Annual school marks; derived results are never persisted."""
    enrollment = models.ForeignKey(ClassEnrollment, on_delete=models.PROTECT, related_name='historical_marks')
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='historical_marks')
    class_sub_subject = models.ForeignKey(ClassSubSubject, on_delete=models.PROTECT, null=True, blank=True, related_name='historical_marks')
    term1 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    term2 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    term3 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    # Source assessment components; NULL means unavailable, not zero.
    term1_classwork = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(50)])
    term1_class_culture = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(10)])
    term1_final_exam = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(50)])
    term1_grade = models.CharField(max_length=1, choices=[(g, g) for g in ('A', 'B', 'C', 'D', 'E', 'F', 'S')], null=True, blank=True)
    term2_classwork = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(50)])
    term2_class_culture = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(10)])
    term2_final_exam = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(50)])
    term2_grade = models.CharField(max_length=1, choices=[(g, g) for g in ('A', 'B', 'C', 'D', 'E', 'F', 'S')], null=True, blank=True)
    term3_classwork = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(50)])
    term3_class_culture = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(10)])
    term3_final_exam = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(50)])
    term3_grade = models.CharField(max_length=1, choices=[(g, g) for g in ('A', 'B', 'C', 'D', 'E', 'F', 'S')], null=True, blank=True)
    source_annual_mark = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(100)])
    source_annual_grade = models.CharField(max_length=1, choices=[(g, g) for g in ('A', 'B', 'C', 'D', 'E', 'F', 'S')], null=True, blank=True)
    teacher = models.CharField(max_length=255, blank=True, default='')
    release_date = models.DateField(null=True, blank=True)
    comment = models.TextField(blank=True, default='')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['enrollment', 'class_subject'], condition=Q(class_sub_subject__isnull=True), name='acad_hist_unique_subject'),
            models.UniqueConstraint(fields=['enrollment', 'class_sub_subject'], condition=Q(class_sub_subject__isnull=False), name='acad_hist_unique_subsubject'),
            *[models.CheckConstraint(condition=Q(**{f'{field}__isnull': True}) | Q(**{f'{field}__gte': 0, f'{field}__lte': 100}), name=f'acad_hist_{field}_range') for field in ('term1', 'term2', 'term3')],
        ]

    def clean(self):
        super().clean()        # ASYV_HISTORICAL_FORMAT_VALIDATION_V2
        # Legacy progressive reports without metadata retain the /40 limit.
        if self.enrollment_id and any(getattr(self, f'term{i}_{component}') is not None for i in (1, 2, 3) for component in ('classwork', 'class_culture', 'final_exam')):
            fmt = HistoricalReportMetadata.objects.filter(enrollment_id=self.enrollment_id).values_list('assessment_format', flat=True).first()
            cap = 50 if fmt == 'progressive_50_50' else 40
            errors = {}
            for i in (1, 2, 3):
                cw = f'term{i}_classwork'
                culture = f'term{i}_class_culture'
                if getattr(self, cw) is not None and not 0 <= getattr(self, cw) <= cap:
                    errors[cw] = f'Classwork must be between 0 and {cap} for this report format.'
                if fmt == 'progressive_50_50' and getattr(self, culture) is not None:
                    errors[culture] = 'Class culture is not applicable to the 50/50 format.'
                if fmt == 'standard':
                    for component in ('classwork', 'class_culture', 'final_exam'):
                        field = f'term{i}_{component}'
                        if getattr(self, field) is not None:
                            errors[field] = 'Progressive components are not applicable to standard reports.'
            if errors:
                raise ValidationError(errors)

        for field in ('term1', 'term2', 'term3'):
            value = getattr(self, field)
            if value is not None and not 0 <= value <= 100:
                raise ValidationError({field: 'Mark must be between 0 and 100.'})
        if not self.enrollment_id or not self.class_subject_id:
            return
        if self.enrollment.academic_class_id != self.class_subject.academic_class_id:
            raise ValidationError('Enrollment and subject must belong to the same class.')
        if self.class_sub_subject_id and self.class_sub_subject.class_subject_id != self.class_subject_id:
            raise ValidationError('Subsubject must belong to the selected class subject.')
        others = type(self).objects.filter(enrollment_id=self.enrollment_id, class_subject_id=self.class_subject_id).exclude(pk=self.pk)
        if others.filter(class_sub_subject__isnull=bool(self.class_sub_subject_id)).exists():
            raise ValidationError('Do not record both parent subject and subsubject marks for the same enrollment.')

    @property
    def final_mark(self):
        from decimal import Decimal
        marks = (self.term1, self.term2, self.term3)
        return None if any(v is None for v in marks) else sum(marks) / Decimal(3)

    @property
    def credits(self):
        return self.class_sub_subject.credits if self.class_sub_subject_id else self.class_subject.credits

# ASYV_PHASE8_NATIONAL_EXAMS_V1
class NationalExamResult(Validated):
    enrollment = models.ForeignKey(ClassEnrollment, on_delete=models.PROTECT, related_name='national_exam_results')
    exam_year = models.PositiveIntegerField()
    candidate_number = models.CharField(max_length=80)
    weighted_aggregate = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)    maximum_aggregate = models.PositiveIntegerField(null=True, blank=True)

    result = models.CharField(max_length=80)
    release_date = models.DateField(null=True, blank=True)
    source_name = models.CharField(max_length=255, blank=True)
    source_sheet = models.CharField(max_length=80, blank=True)
    source_row = models.PositiveIntegerField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['enrollment','exam_year'], name='acad_unique_national_exam')]
    def clean(self):
        super().clean()
        if self.enrollment_id and self.enrollment.academic_class.level_combination.level.name.upper() != 'S6':
            raise ValidationError('National examination requires an S6 enrollment.')

class NationalExamSubjectResult(Validated):
    exam_result = models.ForeignKey(NationalExamResult, on_delete=models.CASCADE, related_name='subject_results')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    grade = models.CharField(max_length=20)    percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    source_column = models.CharField(max_length=80, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['exam_result','subject'], name='acad_unique_national_subject')]
        constraints += [models.CheckConstraint(condition=Q(percentage__isnull=True) | Q(percentage__gte=0, percentage__lte=100), name='acad_national_percentage_valid')]

class HistoricalReportMetadata(Validated):
    """Original report-level observations; not reconstructed daily attendance."""
    class AssessmentFormat(models.TextChoices):
        STANDARD = 'standard', 'Standard /100'
        PROGRESSIVE_40 = 'progressive_40_10_50', 'Classwork /40, culture /10, exam /50'
        PROGRESSIVE_50 = 'progressive_50_50', 'Classwork /50, exam /50'

    enrollment = models.OneToOneField(ClassEnrollment, on_delete=models.PROTECT, related_name='historical_report_metadata')
    assessment_format = models.CharField(max_length=24, choices=AssessmentFormat.choices)
    source_name = models.CharField(max_length=255, blank=True, default='')
    source_page = models.PositiveIntegerField(null=True, blank=True)
    source_release_date = models.DateField(null=True, blank=True)
    term1_attendance = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(100)])
    term2_attendance = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(100)])
    term3_attendance = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(100)])
    source_term1_average = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(100)])
    source_term2_average = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(100)])
    source_term3_average = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(100)])
    source_annual_average = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, validators=[_HistoricalMinValueValidator(0), _HistoricalMaxValueValidator(100)])

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(assessment_format__in=['standard', 'progressive_40_10_50', 'progressive_50_50']), name='acad_hist_report_format_valid'),
            models.CheckConstraint(condition=Q(term1_attendance__isnull=True) | Q(term1_attendance__gte=0, term1_attendance__lte=100), name='acad_hist_report_pct_1'),
            models.CheckConstraint(condition=Q(term2_attendance__isnull=True) | Q(term2_attendance__gte=0, term2_attendance__lte=100), name='acad_hist_report_pct_2'),
            models.CheckConstraint(condition=Q(term3_attendance__isnull=True) | Q(term3_attendance__gte=0, term3_attendance__lte=100), name='acad_hist_report_pct_3'),
            models.CheckConstraint(condition=Q(source_term1_average__isnull=True) | Q(source_term1_average__gte=0, source_term1_average__lte=100), name='acad_hist_report_pct_4'),
            models.CheckConstraint(condition=Q(source_term2_average__isnull=True) | Q(source_term2_average__gte=0, source_term2_average__lte=100), name='acad_hist_report_pct_5'),
            models.CheckConstraint(condition=Q(source_term3_average__isnull=True) | Q(source_term3_average__gte=0, source_term3_average__lte=100), name='acad_hist_report_pct_6'),
            models.CheckConstraint(condition=Q(source_annual_average__isnull=True) | Q(source_annual_average__gte=0, source_annual_average__lte=100), name='acad_hist_report_pct_7'),
        ]

    def clean(self):
        super().clean()
        if not self.enrollment_id:
            return
        marks = HistoricalSubjectMark.objects.filter(enrollment_id=self.enrollment_id)
        if self.assessment_format == self.AssessmentFormat.PROGRESSIVE_50:
            for i in (1, 2, 3):
                if marks.filter(**{f'term{i}_class_culture__isnull': False}).exists():
                    raise ValidationError({'assessment_format': '50/50 format cannot contain class culture marks.'})
        else:
            for i in (1, 2, 3):
                if marks.filter(**{f'term{i}_classwork__gt': 40}).exists():
                    raise ValidationError({'assessment_format': 'Existing classwork marks exceed 40.'})
        if self.assessment_format == self.AssessmentFormat.STANDARD:
            for i in (1, 2, 3):
                for component in ('classwork', 'class_culture', 'final_exam'):
                    if marks.filter(**{f'term{i}_{component}__isnull': False}).exists():
                        raise ValidationError({'assessment_format': 'Standard format cannot contain progressive components.'})

