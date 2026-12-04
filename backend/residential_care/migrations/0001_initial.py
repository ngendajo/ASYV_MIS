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
        migrations.CreateModel(
            name='ResidentialActivity',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('activity_date', models.DateField(db_index=True)),
                ('area', models.CharField(choices=[('wellbeing', 'Student Wellbeing & Support'), ('engagement', 'Family & Guardian Engagement'), ('dna', 'Behavioural Support & DNA'), ('home', 'Residential Care & Home Routines'), ('tbri', 'TBRI Implementation')], db_index=True, max_length=20)),
                ('activity_type', models.CharField(max_length=80)),
                ('description', models.TextField(max_length=2000)),
                ('participants', models.PositiveIntegerField(default=1)),
                ('status', models.CharField(choices=[('completed', 'Completed'), ('in_progress', 'In progress'), ('follow_up', 'Follow-up required')], default='completed', max_length=20)),
                ('follow_up_date', models.DateField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('family', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='registry.family')),
                ('student', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='registry.studentprofile')),
                ('recorded_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-activity_date', '-created_at']},
        ),
        migrations.AddIndex(model_name='residentialactivity', index=models.Index(fields=['area', 'activity_date'], name='res_care_area_day_idx')),
    ]
