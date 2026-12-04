from django.core.management.base import BaseCommand
from human_resources.models import LeaveType
class Command(BaseCommand):
    help='Create sample leave categories without overriding existing HR settings.'
    def handle(self,*args,**kwargs):
        for name,calendar in [('Annual leave',False),('Sick leave',True),('Maternity leave',True),('Paternity leave',True),('Emergency leave',False),('Incidental leave',False),('Compassionate leave',False),('Unpaid leave',True)]:
            LeaveType.objects.get_or_create(name=name,defaults={'calendar_days':calendar})
        self.stdout.write('Leave categories ready. HR must verify day modes and policies before operational use.')
