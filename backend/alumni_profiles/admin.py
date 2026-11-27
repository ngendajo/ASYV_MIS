from django.contrib import admin
from .models import University, Employer, EducationLevel, StudyProgram, Qualification, EducationReference, EmploymentReference

for model in (University, Employer, EducationLevel, StudyProgram, Qualification, EducationReference, EmploymentReference):
    admin.site.register(model)
