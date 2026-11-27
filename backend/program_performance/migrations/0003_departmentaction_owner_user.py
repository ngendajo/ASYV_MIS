from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [
        ('program_performance', '0002_rename_pp_event_kind_day_idx_program_per_kind_603f62_idx'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AddField(
            model_name='departmentaction', name='owner_user',
            field=models.ForeignKey(to=settings.AUTH_USER_MODEL, related_name='assigned_program_actions', null=True, blank=True, on_delete=django.db.models.deletion.PROTECT),
        ),
    ]
