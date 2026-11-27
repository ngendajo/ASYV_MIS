"""Normalized post-school reference tables; existing registry histories are retained."""
import unicodedata
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from registry.models import AlumniEducation, AlumniEmployment


def normalized(value):
    text = unicodedata.normalize('NFKC', str(value or ''))
    return ' '.join(text.casefold().split())


class NamedReference(models.Model):
    name = models.CharField(max_length=200)
    normalized_name = models.CharField(max_length=200, editable=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        self.name = ' '.join((self.name or '').split())
        self.normalized_name = normalized(self.name)
        if not self.name:
            raise ValidationError({'name': 'Name is required.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class University(NamedReference):
    # Reuse ASYV's existing shared Country catalogue: avoid another Country table.
    country = models.ForeignKey('alumni_catalog.Country', on_delete=models.PROTECT, related_name='universities')
    city = models.CharField(max_length=120, blank=True)
    district = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=250, blank=True)
    website = models.URLField(blank=True)

    class Meta:
        ordering = ['name', 'country__name']
        constraints = [models.UniqueConstraint(fields=['country', 'normalized_name'], name='uniq_alumni_university_country_name')]


class Employer(NamedReference):
    country = models.ForeignKey('alumni_catalog.Country', on_delete=models.PROTECT, related_name='alumni_employers')
    city = models.CharField(max_length=120, blank=True)
    district = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=250, blank=True)
    industry = models.CharField(max_length=120, blank=True)
    website = models.URLField(blank=True)

    class Meta:
        ordering = ['name', 'country__name']
        constraints = [models.UniqueConstraint(fields=['country', 'normalized_name'], name='uniq_alumni_employer_country_name')]


class EducationLevel(NamedReference):
    rank = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['rank', 'name']
        constraints = [models.UniqueConstraint(fields=['normalized_name'], name='uniq_alumni_education_level')]


class Qualification(NamedReference):
    abbreviation = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ['name']
        constraints = [models.UniqueConstraint(fields=['normalized_name'], name='uniq_alumni_qualification')]


class StudyProgram(NamedReference):
    # Shared across universities. A university offering is represented by the history row.
    category = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ['name']
        constraints = [models.UniqueConstraint(fields=['normalized_name'], name='uniq_alumni_study_program')]


class EducationReference(models.Model):
    history = models.OneToOneField(AlumniEducation, on_delete=models.CASCADE, related_name='normalized_reference')
    university = models.ForeignKey(University, on_delete=models.PROTECT)
    education_level = models.ForeignKey(EducationLevel, on_delete=models.PROTECT)
    program = models.ForeignKey(StudyProgram, on_delete=models.PROTECT)
    qualification = models.ForeignKey(Qualification, on_delete=models.PROTECT, null=True, blank=True)

    def clean(self):
        super().clean()
        if self.history_id and self.history.student.status != 'graduated':
            raise ValidationError('Further education must be linked to an alumnus.')

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class EmploymentReference(models.Model):
    history = models.OneToOneField(AlumniEmployment, on_delete=models.CASCADE, related_name='normalized_reference')
    employer = models.ForeignKey(Employer, on_delete=models.PROTECT, null=True, blank=True)
    work_country = models.ForeignKey('alumni_catalog.Country', on_delete=models.PROTECT, null=True, blank=True)
    work_city = models.CharField(max_length=120, blank=True)
    work_address = models.CharField(max_length=250, blank=True)

    def clean(self):
        super().clean()
        if self.history_id and self.history.student.status != 'graduated':
            raise ValidationError('Employment history must be linked to an alumnus.')
        if self.employer_id and self.work_country_id and self.employer.country_id != self.work_country_id:
            # Different branch/working country is valid; no restriction.
            pass

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
