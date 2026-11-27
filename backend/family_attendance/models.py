from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

class AttendanceEntry(models.Model):
    class Mode(models.TextChoices):
        FAMILY = 'family', 'Family attendance'
        CLASS = 'class', 'Academic class attendance'

    class Status(models.TextChoices):
        PRESENT = 'present', 'Present'
        ABSENT = 'absent', 'Absent'
        EXCUSED = 'excused', 'Excused'

    mode = models.CharField(max_length=10, choices=Mode.choices)
    attendance_date = models.DateField(db_index=True)
    student = models.ForeignKey('registry.StudentProfile', on_delete=models.PROTECT)
    family = models.ForeignKey('registry.Family', null=True, blank=True, on_delete=models.PROTECT)
    academic_class = models.ForeignKey('academics.AcademicClass', null=True, blank=True, on_delete=models.PROTECT)
    status = models.CharField(max_length=10, choices=Status.choices)
    reason = models.TextField(blank=True, default='')
    absent_periods = models.JSONField(default=list, blank=True)  # P1-P6; [] means not specified
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='attendance_entries_recorded')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='attendance_entries_updated')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['student', 'attendance_date', 'mode'], name='asyv_one_attendance_per_mode_day'),
            models.CheckConstraint(condition=(Q(mode='family', family__isnull=False, academic_class__isnull=True) |
                                              Q(mode='class', academic_class__isnull=False, family__isnull=True)),
                                   name='asyv_attendance_valid_scope'),
        ]
        indexes = [models.Index(fields=['mode', 'attendance_date'])]

    def clean(self):
        if self.mode == self.Mode.FAMILY and (not self.family_id or self.academic_class_id):
            raise ValidationError('Family attendance requires a family and no academic class.')
        if self.mode == self.Mode.CLASS and (not self.academic_class_id or self.family_id):
            raise ValidationError('School attendance requires an academic class and no family.')
