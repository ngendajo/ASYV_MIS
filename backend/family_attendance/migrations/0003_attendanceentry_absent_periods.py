from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('family_attendance', '0002_rename_asyv_att_mode_date_idx_family_atte_mode_bcac95_idx_and_more')]
    operations = [migrations.AddField(model_name='attendanceentry', name='absent_periods',
        field=models.JSONField(blank=True, default=list))]
