from django.db import migrations, models


def copy_existing_student_links(apps, schema_editor):
    Activity = apps.get_model('residential_care', 'ResidentialActivity')
    Through = Activity.students.through
    db = schema_editor.connection.alias
    batch = (Through(residentialactivity_id=row.pk, studentprofile_id=row.student_id)
             for row in Activity.objects.using(db).exclude(student_id__isnull=True).iterator())
    Through.objects.using(db).bulk_create(list(batch), ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [('residential_care', '0001_initial')]
    operations = [
        migrations.AddField(model_name='residentialactivity', name='students',
            field=models.ManyToManyField(blank=True, related_name='residential_activities', to='registry.studentprofile')),
        migrations.RunPython(copy_existing_student_links, migrations.RunPython.noop),
    ]
