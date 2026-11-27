from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, F

class AcademicYear(models.Model):
    name = models.CharField(max_length=25, unique=True)  # 2026-2027
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=False)
    def clean(self):
        if self.start_date and self.end_date and self.start_date >= self.end_date:
            raise ValidationError({'end_date':'End date must follow start date.'})
        if self.pk and self.start_date and self.end_date:
            if self.terms.filter(Q(start_date__lt=self.start_date) | Q(end_date__gt=self.end_date)).exists():
                raise ValidationError('Existing terms must remain inside academic year dates.')
    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
    def __str__(self): return self.name
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(end_date__gt=F('start_date')),name='academic_year_valid_dates')]

class Term(models.Model):
    class Number(models.IntegerChoices):
        TERM_1=1,'Term 1'
        TERM_2=2,'Term 2'
        TERM_3=3,'Term 3'
    academic_year = models.ForeignKey(AcademicYear,on_delete=models.PROTECT,related_name='terms')
    number = models.PositiveSmallIntegerField(choices=Number.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    class Meta:
        constraints=[models.UniqueConstraint(fields=['academic_year','number'],name='unique_term_per_year'),models.CheckConstraint(condition=Q(end_date__gt=F('start_date')),name='term_valid_dates')]
        ordering=['academic_year','number']
    def clean(self):
        if self.start_date and self.end_date and self.start_date >= self.end_date:
            raise ValidationError({'end_date':'Term end must follow term start.'})
        if self.academic_year_id and self.start_date and self.end_date:
            if not (self.academic_year.start_date <= self.start_date and self.end_date <= self.academic_year.end_date):
                raise ValidationError('Term dates must be within the academic year.')
            overlap=Term.objects.filter(academic_year_id=self.academic_year_id,start_date__lte=self.end_date,end_date__gte=self.start_date).exclude(pk=self.pk)
            if overlap.exists(): raise ValidationError('Term dates cannot overlap another term in this academic year.')
    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
    def __str__(self): return f'{self.academic_year} - {self.get_number_display()}'

class Grade(models.Model):
    # These are family grade/cohort labels, not school levels like S4/S5.
    name = models.CharField(max_length=100)
    start_academic_year = models.ForeignKey(AcademicYear,on_delete=models.PROTECT,related_name='grades_started')
    end_academic_year = models.ForeignKey(AcademicYear,on_delete=models.PROTECT,related_name='grades_ended',null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['name','start_academic_year'],name='unique_grade_cohort')]
    def clean(self):
        if self.start_academic_year_id and self.end_academic_year_id and self.end_academic_year.start_date < self.start_academic_year.start_date:
            raise ValidationError({'end_academic_year':'End year cannot precede the start year.'})
    def __str__(self):return self.name

class Family(models.Model):
    name = models.CharField(max_length=120)
    grade = models.ForeignKey(Grade,on_delete=models.PROTECT,related_name='families')
    mama = models.ForeignKey('StaffAssignment', on_delete=models.PROTECT, related_name='families_as_mama', null=True, blank=True)
    is_active = models.BooleanField(default=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['grade','name'],name='unique_family_name_per_grade')]
    def clean(self):
        super().clean()
        if not self.mama_id:
            raise ValidationError({'mama': 'Select a Family Mother (Mama) from Student Life / Parental Form.'})
        if not eligible_family_mama(self.mama):
            raise ValidationError({'mama': 'The assigned staff member must be a current Mama in Student Life / Parental Form.'})

    def __str__(self):return f'{self.name} ({self.grade.name})'

class StudentProfile(models.Model):
    class Status(models.TextChoices):
        ONGOING='ongoing','Ongoing'
        DROPPED='dropped','Dropped'
        GRADUATED='graduated','Graduated (Alumni)'
        DIED='died','Died'
    user = models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='student_profile')
    family = models.ForeignKey(Family,on_delete=models.PROTECT,related_name='students')
    status = models.CharField(max_length=15,choices=Status.choices,default=Status.ONGOING)
    admission_date = models.DateField(null=True,blank=True)
    exit_date = models.DateField(null=True,blank=True)
    def clean(self):
        if self.status==self.Status.DIED and self.user_id and self.user.life_status != 'died':
            raise ValidationError({'status':'Set the common user life_status to died before saving deceased student status.'})
    def __str__(self):return self.user.names

class Level(models.Model):
    name=models.CharField(max_length=30,unique=True)
    def __str__(self):return self.name

class Combination(models.Model):
    name=models.CharField(max_length=50,unique=True)
    def __str__(self):return self.name

class StudentAcademicRecord(models.Model):
    student=models.ForeignKey(StudentProfile,on_delete=models.PROTECT,related_name='academic_records')
    academic_year=models.ForeignKey(AcademicYear,on_delete=models.PROTECT)
    level=models.ForeignKey(Level,on_delete=models.PROTECT)
    combination=models.ForeignKey(Combination,on_delete=models.PROTECT,null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['student','academic_year'],name='unique_student_academic_year')]
    def __str__(self):return f'{self.student} / {self.academic_year}'

class EPProgram(models.Model):
    class ProgramType(models.TextChoices):
        SPORT = "sport", "Sport"
        CLUB = "club", "Club"
        PROFESSIONAL = "professional", "Professional"
        PROFESSIONAL_SKILLS = "professional_skills", "Professional Skills"
        EP_ART = "ep_art", "EP Art"
        EP_SCIENCE = "ep_science", "EP Science"

    program_type = models.CharField(
        max_length=20,
        choices=ProgramType.choices,
        default=ProgramType.CLUB,
    )

    name = models.CharField(max_length=120)

    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["program_type", "name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    program_type__in=[
                        "sport",
                        "club",
                        "professional",
                        "ep_art",
                        "ep_science", 'professional_skills']
                ),
                name="valid_leap_program_type",
            ),
            models.UniqueConstraint(
                fields=["program_type", "name"],
                name="unique_leap_type_name",
            ),
        ]

    def clean(self):
        super().clean()

        self.name = (self.name or "").strip()

        if not self.name:
            raise ValidationError({
                "name": "Program name is required."
            })

        # Prevent duplicate names regardless of capitalization.
        duplicates = EPProgram.objects.filter(
            name__iexact=self.name
        ).exclude(pk=self.pk)

        if duplicates.exists():
            raise ValidationError({
                "name": "A program with this name already exists."
            })

        if self.pk:
            old_type = (
                EPProgram.objects.filter(pk=self.pk)
                .values_list("program_type", flat=True)
                .first()
            )

            if (
                old_type != self.program_type
                and self.enrollments.exists()
            ):
                raise ValidationError({
                    "program_type": (
                        "This program already has student enrollments. "
                        "Resolve existing enrollments before changing "
                        "its program type."
                    )
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.get_program_type_display()})"


class StudentEPEnrollment(models.Model):
    class ProgramType(models.TextChoices):
        SPORT = "sport", "Sport"
        CLUB = "club", "Club"
        EP_ART = "ep_art", "EP Art"
        EP_SCIENCE = "ep_science", "EP Science"

    student = models.ForeignKey(
        "StudentProfile",
        on_delete=models.PROTECT,
        related_name="ep_enrollments",
    )

    program = models.ForeignKey(
        EPProgram,
        on_delete=models.PROTECT,
        related_name="enrollments",
    )

    # Retain the existing database field name for compatibility.
    # This represents program type, NOT attendance/completion status.
    status = models.CharField(
        max_length=20,
        choices=ProgramType.choices,
    )

    priority_order = models.PositiveSmallIntegerField(
        default=1,
    )

    class Meta:
        ordering = ["student_id", "priority_order", "program_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "program"],
                name="unique_student_leap_program",
            ),
            models.CheckConstraint(
                condition=Q(priority_order__gte=1),
                name="ep_priority_positive",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "sport",
                        "club",
                        "ep_art",
                        "ep_science",
                    ]
                ),
                name="valid_leap_enrollment_type",
            ),
        ]

    def clean(self):
        super().clean()

        if self.priority_order is None or self.priority_order < 1:
            raise ValidationError({
                "priority_order": "Priority must be at least 1."
            })

        if self.program_id:
            program_type = self.program.program_type

            if self.status != program_type:
                raise ValidationError({
                    "status": (
                        f"The selected program belongs to "
                        f"{self.program.get_program_type_display()}. "
                        f"Select the matching LEAP type."
                    )
                })

            if not self.program.is_active:
                # Allow preserving existing enrollments if a program
                # was subsequently deactivated.
                existing = (
                    self.pk is not None
                    and StudentEPEnrollment.objects.filter(
                        pk=self.pk,
                        program_id=self.program_id,
                    ).exists()
                )

                if not existing:
                    raise ValidationError({
                        "program": "The selected LEAP program is inactive."
                    })

    def save(self, *args, **kwargs):
        # Automatically use the type of the selected program.
        if self.program_id:
            self.status = self.program.program_type

        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def program_type(self):
        return self.program.program_type

    def __str__(self):
        return (
            f"{self.student} / "
            f"{self.program.name} "
            f"({self.program.get_program_type_display()})"
        )


class Department(models.Model):
    name = models.CharField(max_length=120)
    parent = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='children')
    is_active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['name', 'parent'], name='unique_department_under_parent')]
    def clean(self):
        if self.parent_id and self.parent_id == self.pk:
            raise ValidationError({'parent': 'A department cannot be its own parent.'})
        seen = set()
        ancestor = self.parent
        while ancestor and ancestor.pk and ancestor.pk not in seen:
            if ancestor.pk == self.pk:
                raise ValidationError({'parent': 'Circular department hierarchy is not allowed.'})
            seen.add(ancestor.pk)
            ancestor = ancestor.parent
    def __str__(self): return self.name

class Position(models.Model):
    name = models.CharField(max_length=120, unique=True)
    def __str__(self): return self.name

class StaffAssignment(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='staff_assignments')
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    position = models.ForeignKey(Position, on_delete=models.PROTECT)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_primary = models.BooleanField(default=False)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','department','position'],name='unique_staff_department_position')]
    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError('End date must not precede start date.')
    def __str__(self): return f'{self.user} - {self.position} / {self.department}'

def eligible_family_mama(assignment):
    """Only an active user's current Mama assignment in an approved care department."""
    from django.utils import timezone
    if not assignment or not assignment.position_id or not assignment.department_id or not assignment.user_id:
        return False
    if not assignment.user.is_active or assignment.user.life_status == 'died':
        return False
    if assignment.position.name.strip().casefold() not in ('mama', 'family mother'):
        return False
    today = timezone.localdate()
    if assignment.start_date and assignment.start_date > today:
        return False
    if assignment.end_date and assignment.end_date < today:
        return False
    department = assignment.department
    dept_name = department.name.strip().casefold()
    if dept_name in ('parental & wellness', 'parental and wellness'):
        return True  # Valid legacy ASYV department for Mamas
    if dept_name != 'parental form':
        return False
    seen = set()
    parent = department.parent
    while parent and parent.pk not in seen:
        if parent.name.strip().casefold() in ('student life', 'student life department'):
            return True
        seen.add(parent.pk)
        parent = parent.parent
    return False


class GuardianRelationship(models.Model):
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='guardians')
    guardian = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='guardian_relationships')
    relationship_type = models.CharField(max_length=80, default='guardian')
    is_primary = models.BooleanField(default=False)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['student','guardian'], name='unique_guardian_student')]
    def clean(self):
        if self.student_id and self.guardian_id and self.student.user_id == self.guardian_id:
            raise ValidationError('A person cannot be their own guardian.')
    def __str__(self): return f'{self.guardian} -> {self.student}'


class AlumniEducation(models.Model):
    """Longitudinal post-secondary education record for a graduate."""
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='further_education')
    institution = models.CharField(max_length=200)
    education_level = models.CharField(max_length=100, blank=True)
    program = models.CharField(max_length=200, blank=True)
    qualification = models.CharField(max_length=200, blank=True)
    scholarship = models.CharField(max_length=200, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=[('enrolled','Enrolled'),('completed','Completed'),('withdrawn','Withdrawn'),('deferred','Deferred')], default='enrolled')
    class Meta:
        ordering = ['-start_date', '-id']
    def clean(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValidationError({'end_date': 'End date cannot precede start date.'})
    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
    def __str__(self):
        return f'{self.student}: {self.institution}'


class AlumniEmployment(models.Model):
    """Employment and self-employment history, including current status."""
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='employment_history')
    employer = models.CharField(max_length=200, blank=True)
    job_title = models.CharField(max_length=150, blank=True)
    employment_type = models.CharField(max_length=30, choices=[('employed','Employed'),('self_employed','Self-employed'),('internship','Internship'),('unemployed','Unemployed'),('other','Other')], default='employed')
    sector = models.CharField(max_length=120, blank=True)
    location = models.CharField(max_length=200, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    class Meta:
        ordering = ['-is_current', '-start_date', '-id']
    def clean(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValidationError({'end_date': 'End date cannot precede start date.'})
        if self.is_current and self.end_date:
            raise ValidationError({'end_date': 'A current job cannot have an end date.'})
        if self.is_current and self.student_id:
            existing = AlumniEmployment.objects.filter(student_id=self.student_id, is_current=True).exclude(pk=self.pk)
            if existing.exists():
                raise ValidationError({'is_current': 'Only one current employment record is allowed per alumnus.'})
    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
    def __str__(self):
        return f'{self.student}: {self.job_title or self.employment_type}'
