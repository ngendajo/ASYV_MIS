from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('registry', '0001_initial'),
    ]
    operations = [
        migrations.CreateModel(name='DepartmentTarget', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('key', models.SlugField(max_length=90, unique=True)), ('department', models.CharField(db_index=True, max_length=32)),
            ('label', models.CharField(max_length=130)), ('target', models.DecimalField(decimal_places=2, max_digits=12)),
            ('direction', models.CharField(choices=[('min','At least'),('max','At most')], default='min', max_length=4)),
            ('unit', models.CharField(blank=True, max_length=15)), ('updated_at', models.DateTimeField(auto_now=True)),
            ('updated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name='OperationalEvent', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('kind', models.CharField(choices=[('clinic_visit','Clinic visit'),('hospital_referral','Hospital referral'),('emergency','Emergency case'),('referral_followup','Referral follow-up'),('public_health_activity','Public health activity'),('life_skills','Life Skills session'),('missed_meal','Student missed meal'),('hygiene_inspection','Hygiene inspection')], db_index=True, max_length=40)),
            ('day', models.DateField(db_index=True)), ('title', models.CharField(max_length=180)),
            ('details', models.TextField(blank=True)), ('status', models.CharField(choices=[('open','Open'),('ongoing','In progress'),('completed','Completed')],default='open',max_length=16)),
            ('meal', models.CharField(blank=True, choices=[('breakfast','Breakfast'),('lunch','Lunch'),('dinner','Dinner')], max_length=10)),
            ('followup_due', models.DateField(blank=True, null=True)), ('created_at', models.DateTimeField(auto_now_add=True)),
            ('family', models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to='registry.family')),
            ('student', models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to='registry.studentprofile')),
            ('recorded_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='program_events_recorded',to=settings.AUTH_USER_MODEL)),
        ], options={'indexes':[models.Index(fields=['kind','day'],name='pp_event_kind_day_idx')]}),
        migrations.CreateModel(name='LEAPAttendance', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('day',models.DateField(db_index=True)),
            ('status',models.CharField(choices=[('present','Present'),('absent','Absent'),('excused','Excused')],max_length=10)),
            ('updated_at',models.DateTimeField(auto_now=True)),
            ('program',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='registry.epprogram')),
            ('student',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='registry.studentprofile')),
            ('recorded_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='leap_attendance_recorded',to=settings.AUTH_USER_MODEL)),
        ], options={'constraints':[models.UniqueConstraint(fields=('day','program','student'),name='asyv_leap_attendance_per_program_day')]}),
        migrations.CreateModel(name='DepartmentAction', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('department',models.CharField(db_index=True,max_length=32)),('title',models.CharField(max_length=220)),('owner',models.CharField(blank=True,max_length=150)),
            ('priority',models.CharField(choices=[('high','High'),('medium','Medium'),('low','Low')],default='medium',max_length=10)),
            ('due_date',models.DateField(blank=True,null=True)),('status',models.CharField(choices=[('open','Not started'),('ongoing','In progress'),('blocked','Blocked'),('completed','Completed')],default='open',max_length=16)),
            ('support_needed',models.TextField(blank=True)),('reflection',models.TextField(blank=True)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('recorded_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
        ]),
    ]
