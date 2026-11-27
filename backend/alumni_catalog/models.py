import unicodedata
from django.core.exceptions import ValidationError
from django.db import models
from registry.models import AlumniEducation, AlumniEmployment


def canonical(value):
    return ' '.join(unicodedata.normalize('NFKC', str(value or '')).casefold().split())


class Country(models.Model):
    code = models.CharField(max_length=2, unique=True, help_text='ISO 3166-1 alpha-2, e.g. RW')
    name = models.CharField(max_length=120, unique=True)
    active = models.BooleanField(default=True)
    def clean(self):
        self.code = (self.code or '').strip().upper()
        self.name = ' '.join((self.name or '').split())
        if len(self.code) != 2 or not self.code.isalpha():
            raise ValidationError({'code': 'Use a two-letter country code.'})
    def save(self,*args,**kwargs):
        self.full_clean();return super().save(*args,**kwargs)
    def __str__(self):return self.name
    class Meta: ordering=['name']


class CountryAlias(models.Model):
    country = models.ForeignKey(Country,on_delete=models.PROTECT,related_name='aliases')
    name = models.CharField(max_length=120)
    normalized_name = models.CharField(max_length=120,unique=True,editable=False)
    def save(self,*args,**kwargs):
        self.name = ' '.join(self.name.split())
        self.normalized_name=canonical(self.name)
        self.full_clean();return super().save(*args,**kwargs)
    def __str__(self):return self.name


class CatalogTerm(models.Model):
    class Kind(models.TextChoices):
        INSTITUTION='institution','Education institution'
        LEVEL='education_level','Education level'
        FIELD='field','Field of study'
        QUALIFICATION='qualification','Qualification'
        EMPLOYER='employer','Employer / company'
        SECTOR='sector','Industry sector'
        OCCUPATION='occupation','Occupation / job title'
    kind = models.CharField(max_length=30,choices=Kind.choices)
    name = models.CharField(max_length=200)
    normalized_name = models.CharField(max_length=200,editable=False)
    country = models.ForeignKey(Country,on_delete=models.PROTECT,null=True,blank=True,related_name='catalog_terms')
    active = models.BooleanField(default=True)
    class Meta:
        ordering=['kind','name']
        constraints=[models.UniqueConstraint(fields=['kind','normalized_name'],name='unique_catalog_kind_normalized_name')]
    def clean(self):
        self.name=' '.join((self.name or '').strip().split())
        self.normalized_name=canonical(self.name)
        if not self.normalized_name:raise ValidationError({'name':'Enter a name.'})
        if self.country_id and self.kind not in (self.Kind.INSTITUTION,self.Kind.EMPLOYER):
            raise ValidationError({'country':'Country is only associated with institutions and employers.'})
    def save(self,*args,**kwargs):self.full_clean();return super().save(*args,**kwargs)
    def __str__(self):return self.name


class CatalogAlias(models.Model):
    term=models.ForeignKey(CatalogTerm,on_delete=models.CASCADE,related_name='aliases')
    name=models.CharField(max_length=200)
    normalized_name=models.CharField(max_length=200)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['term','normalized_name'],name='unique_alias_per_term')]
    def save(self,*args,**kwargs):
        self.name=' '.join(self.name.split());self.normalized_name=canonical(self.name)
        self.full_clean();return super().save(*args,**kwargs)
    def __str__(self):return self.name


class EducationAnalytics(models.Model):
    education=models.OneToOneField(AlumniEducation,on_delete=models.CASCADE,related_name='analytics_tags')
    country=models.ForeignKey(Country,on_delete=models.PROTECT,null=True,blank=True)
    institution=models.ForeignKey(CatalogTerm,on_delete=models.PROTECT,null=True,blank=True,related_name='education_institutions')
    level=models.ForeignKey(CatalogTerm,on_delete=models.PROTECT,null=True,blank=True,related_name='education_levels')
    field=models.ForeignKey(CatalogTerm,on_delete=models.PROTECT,null=True,blank=True,related_name='education_fields')
    qualification=models.ForeignKey(CatalogTerm,on_delete=models.PROTECT,null=True,blank=True,related_name='education_qualifications')
    def clean(self):
        for attr,kind in [('institution','institution'),('level','education_level'),('field','field'),('qualification','qualification')]:
            v=getattr(self,attr,None)
            if v and v.kind!=kind:raise ValidationError({attr:'Wrong catalog category.'})
        if self.institution_id and self.country_id and self.institution.country_id and self.institution.country_id!=self.country_id:
            raise ValidationError({'country':'The institution belongs to another country.'})
    def save(self,*args,**kwargs):self.full_clean();return super().save(*args,**kwargs)


class EmploymentAnalytics(models.Model):
    employment=models.OneToOneField(AlumniEmployment,on_delete=models.CASCADE,related_name='analytics_tags')
    country=models.ForeignKey(Country,on_delete=models.PROTECT,null=True,blank=True)
    employer=models.ForeignKey(CatalogTerm,on_delete=models.PROTECT,null=True,blank=True,related_name='employment_employers')
    sector=models.ForeignKey(CatalogTerm,on_delete=models.PROTECT,null=True,blank=True,related_name='employment_sectors')
    occupation=models.ForeignKey(CatalogTerm,on_delete=models.PROTECT,null=True,blank=True,related_name='employment_occupations')
    def clean(self):
        for attr,kind in [('employer','employer'),('sector','sector'),('occupation','occupation')]:
            v=getattr(self,attr,None)
            if v and v.kind!=kind:raise ValidationError({attr:'Wrong catalog category.'})
        if self.employer_id and self.country_id and self.employer.country_id and self.employer.country_id!=self.country_id:
            raise ValidationError({'country':'The employer belongs to another country.'})
    def save(self,*args,**kwargs):self.full_clean();return super().save(*args,**kwargs)
