from django.conf import settings
from django.db import migrations, models
from django.db.models import Q
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ('registry', '0001_initial'),
        ('academics', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(name='AttendanceEntry', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('mode', models.CharField(choices=[('family', 'Family attendance'), ('class', 'Academic class attendance')], max_length=10)),
            ('attendance_date', models.DateField(db_index=True)),
            ('status', models.CharField(choices=[('present', 'Present'), ('absent', 'Absent'), ('excused', 'Excused')], max_length=10)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('updated_at', models.DateTimeField(auto_now=True)),
            ('family', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='registry.family')),
            ('academic_class', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='academics.academicclass')),
            ('student', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='registry.studentprofile')),
            ('recorded_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='attendance_entries_recorded', to=settings.AUTH_USER_MODEL)),
            ('updated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='attendance_entries_updated', to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.AddConstraint(model_name='attendanceentry', constraint=models.UniqueConstraint(fields=('student','attendance_date','mode'), name='asyv_one_attendance_per_mode_day')),
        migrations.AddConstraint(model_name='attendanceentry', constraint=models.CheckConstraint(condition=(Q(mode='family',family__isnull=False,academic_class__isnull=True)|Q(mode='class',academic_class__isnull=False,family__isnull=True)), name='asyv_attendance_valid_scope')),
        migrations.AddIndex(model_name='attendanceentry', index=models.Index(fields=['mode','attendance_date'], name='asyv_att_mode_date_idx')),
    ]
