from django.conf import settings
from django.db import models


class ResidentialActivity(models.Model):
    class Area(models.TextChoices):
        WELLBEING = 'wellbeing', 'Student Wellbeing & Support'
        ENGAGEMENT = 'engagement', 'Family & Guardian Engagement'
        DNA = 'dna', 'Behavioural Support & DNA'
        HOME = 'home', 'Residential Care & Home Routines'
        TBRI = 'tbri', 'TBRI Implementation'

    class Status(models.TextChoices):
        COMPLETED = 'completed', 'Completed'
        IN_PROGRESS = 'in_progress', 'In progress'
        FOLLOW_UP = 'follow_up', 'Follow-up required'

    activity_date = models.DateField(db_index=True)
    area = models.CharField(max_length=20, choices=Area.choices, db_index=True)
    activity_type = models.CharField(max_length=80)
    family = models.ForeignKey('registry.Family', on_delete=models.PROTECT, null=True, blank=True)
    student = models.ForeignKey('registry.StudentProfile', on_delete=models.PROTECT, null=True, blank=True)
    # ASYV_RC_MULTI_PARTICIPANTS_V2: optional identified participants; keep legacy FK.
    students = models.ManyToManyField('registry.StudentProfile', blank=True, related_name='residential_activities')
    description = models.TextField(max_length=2000)
    participants = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMPLETED)
    follow_up_date = models.DateField(null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-activity_date', '-created_at']
        indexes = [models.Index(fields=['area', 'activity_date'])]


# ASYV_RESIDENTIAL_EDITABLE_TARGETS_V1
class ResidentialAreaTarget(models.Model):
    area = models.CharField(max_length=20, choices=ResidentialActivity.Area.choices, unique=True)
    target = models.DecimalField(max_digits=8, decimal_places=2)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['area']
