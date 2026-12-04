from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('program_performance', '0006_leapattendance_reason'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AddField('operationalevent', 'severity', models.CharField(max_length=12, db_index=True, default='pending', choices=[('pending','Pending clinical review'),('mild','Mild'),('moderate','Moderate'),('severe','Severe'),('critical','Critical')])),
        migrations.AddField('operationalevent', 'severity_source', models.CharField(max_length=24, default='', blank=True, choices=[('','Not assessed'),('historical_note','Explicit historical note'),('staff_entered','Entered by authorized staff'),('provisional_default','Provisional Mild — not clinically assessed')])),
        migrations.AddField('operationalevent', 'severity_assessed_by', models.ForeignKey(null=True, blank=True, to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.PROTECT, related_name='clinic_severity_assessments')),
        migrations.AddField('operationalevent', 'severity_assessed_at', models.DateTimeField(null=True, blank=True)),
    ]
