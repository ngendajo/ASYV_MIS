import uuid
from django.conf import settings
from django.db import models

class SupervisorAssignment(models.Model):
    employee = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='hr_supervision')
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='hr_direct_reports')

class LeaveType(models.Model):
    name = models.CharField(max_length=100, unique=True)
    calendar_days = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

class PublicHoliday(models.Model):
    date = models.DateField(unique=True)
    name = models.CharField(max_length=120)

class LeaveRequest(models.Model):
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    employee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='hr_leave_requests')
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='hr_leave_approvals')
    handover = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='hr_handovers', null=True, blank=True)
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    start_date = models.DateField()
    end_date = models.DateField()
    days = models.DecimalField(max_digits=7, decimal_places=2)
    fraction = models.CharField(max_length=10, choices=[('full','Full day'),('am','Morning'),('pm','Afternoon')], default='full')
    reason = models.TextField(blank=True)
    handover_note = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=[(s,s.title()) for s in ('pending','approved','declined','cancelled')], default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=['status','start_date','end_date']), models.Index(fields=['employee','status'])]
        constraints = [models.CheckConstraint(condition=models.Q(end_date__gte=models.F('start_date')), name='hr_valid_leave_dates')]

class LeaveDecision(models.Model):
    request = models.ForeignKey(LeaveRequest, on_delete=models.PROTECT, related_name='decisions')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=12)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
