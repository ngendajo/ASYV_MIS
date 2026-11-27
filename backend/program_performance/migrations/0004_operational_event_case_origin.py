from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('program_performance', '0003_departmentaction_owner_user')]
    operations = [migrations.AddField(
        model_name='operationalevent',name='case_origin',
        field=models.CharField(max_length=12,default='unknown',choices=[('new','New case'),('existing','Existing case'),('unknown','Unclassified')]),
    )]
