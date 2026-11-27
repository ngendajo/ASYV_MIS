from django.db import migrations

PROBLEMS = [
    'Other Specified Disorders Of Eye',
    'Acute Pharyngitis, Unspecified',
    'Acute Tonsillitis, Unspecified',
    'Acute Upper Respiratory Infection, Unspecified',
    'Influenza With Other Manifestations,',
    'Allergic Rhinitis, Unspecified',
    'Chronic Sinusitis, Unspecified',
    'Teething Syndrome',
    'Mouth sores',
    'Other Specified Disorders Of Pigmentation',
    'Dysmenorrhea, Unspecified',
    'Pain Localized To Upper Abdomen',
    'Other And Unspecified Abdominal Pain',
    'Dysphagia',
    'Headache',
]


def seed(apps, schema_editor):
    Model = apps.get_model('health_catalog', 'HealthProblem')
    for name in PROBLEMS:
        normalized = ' '.join(name.split())
        Model.objects.get_or_create(name_key=normalized.casefold(), defaults={'name': normalized})


class Migration(migrations.Migration):
    dependencies = [('health_catalog', '0001_initial')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
