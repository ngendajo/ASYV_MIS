from django.conf import settings
from django.db import models
from django.db.models import Q


class DepartmentTarget(models.Model):
    """One configurable target for every dashboard indicator, per department."""
    key = models.SlugField(max_length=90, unique=True)
    department = models.CharField(max_length=32, db_index=True)
    label = models.CharField(max_length=130)
    target = models.DecimalField(max_digits=12, decimal_places=2)
    direction = models.CharField(max_length=4, choices=[('min', 'At least'), ('max', 'At most')], default='min')
    unit = models.CharField(max_length=15, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now=True)


class OperationalEvent(models.Model):
    """Dated operational events; clinic details are restricted at API level."""
    # Severity is independent of new/existing case origin.
    severity = models.CharField(max_length=12, choices=[
        ('pending', 'Pending clinical review'), ('mild', 'Mild'),
        ('moderate', 'Moderate'), ('severe', 'Severe'), ('critical', 'Critical'),
    ], default='pending', db_index=True)
    severity_source = models.CharField(max_length=24, choices=[
        ('', 'Not assessed'), ('historical_note', 'Explicit historical note'),
        ('staff_entered', 'Entered by authorized staff'),
        ('provisional_default', 'Provisional Mild — not clinically assessed'),
    ], blank=True, default='')
    severity_assessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name='clinic_severity_assessments')
    severity_assessed_at = models.DateTimeField(null=True, blank=True)

    KIND = [
        ('clinic_visit', 'Clinic visit'),
        ('hospital_referral', 'Hospital referral'),
        ('emergency', 'Emergency case'),
        ('referral_followup', 'Referral follow-up'),
        ('public_health_activity', 'Public health activity'),
        ('life_skills', 'Life Skills session'),
        ('missed_meal', 'Student missed meal'),
        ('hygiene_inspection', 'Hygiene inspection'),
    ]
    kind = models.CharField(max_length=40, choices=KIND, db_index=True)
    case_origin = models.CharField(max_length=12, choices=[('new','New case'),('existing','Existing case'),('unknown','Unclassified')], default='unknown')
    day = models.DateField(db_index=True)
    student = models.ForeignKey('registry.StudentProfile', on_delete=models.PROTECT, null=True, blank=True)
    family = models.ForeignKey('registry.Family', on_delete=models.PROTECT, null=True, blank=True)
    title = models.CharField(max_length=180)
    health_problem = models.ForeignKey('health_catalog.HealthProblem', on_delete=models.PROTECT, null=True, blank=True, related_name='events')
    details = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=[('open','Open'),('ongoing','In progress'),('completed','Completed')], default='open')
    meal = models.CharField(max_length=10, choices=[('breakfast','Breakfast'),('lunch','Lunch'),('dinner','Dinner')], blank=True)
    followup_due = models.DateField(null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='program_events_recorded')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=['kind', 'day'])]


class LEAPAttendance(models.Model):
    day = models.DateField(db_index=True)
    program = models.ForeignKey('registry.EPProgram', on_delete=models.PROTECT)
    student = models.ForeignKey('registry.StudentProfile', on_delete=models.PROTECT)
    status = models.CharField(max_length=10, choices=[('present','Present'),('absent','Absent'),('excused','Excused')])
    reason = models.TextField(blank=True, default="")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='leap_attendance_recorded')
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['day', 'program', 'student'], name='asyv_leap_attendance_per_program_day')]


class DepartmentAction(models.Model):
    owner_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='assigned_program_actions')
    department = models.CharField(max_length=32, db_index=True)
    title = models.CharField(max_length=220)
    owner = models.CharField(max_length=150, blank=True)
    priority = models.CharField(max_length=10, choices=[('high','High'),('medium','Medium'),('low','Low')], default='medium')
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=[('open','Not started'),('ongoing','In progress'),('blocked','Blocked'),('completed','Completed')], default='open')
    support_needed = models.TextField(blank=True)
    reflection = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class CRCAlumniEvent(models.Model):
    """Photo-backed CRC alumni event showcase entries for dashboard cards."""
    title = models.CharField(max_length=180)
    event_date = models.DateField(db_index=True)
    location = models.CharField(max_length=220, blank=True)
    description = models.TextField(blank=True)
    photo = models.ImageField(upload_to='crc_alumni_events/', null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='crc_alumni_events_recorded')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-event_date', '-id']

    def __str__(self):
        return f'{self.title} ({self.event_date})'
