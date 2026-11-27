from django.contrib import admin
from . import models as m
for model in (m.LevelCombination, m.AcademicClass, m.Subject, m.Curriculum,
              m.CombinationSubject, m.ClassSubject, m.CurriculumUnit,
              m.CurriculumTopic, m.ClassEnrollment):
    admin.site.register(model)
# History/progress/assignments/activity are intentionally not editable in Django admin:
# changes must go through audited API workflows.
