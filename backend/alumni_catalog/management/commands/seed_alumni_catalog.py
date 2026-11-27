from django.core.management.base import BaseCommand
from alumni_catalog.models import Country,CountryAlias,CatalogTerm,canonical

class Command(BaseCommand):
    help='Load a small curated starter catalog without sample alumni data'
    def handle(self,*args,**kwargs):
        for code,name,aliases in [('RW','Rwanda',['rwandan']),('UG','Uganda',[]),('KE','Kenya',[]),('TZ','Tanzania',[]),('BI','Burundi',[]),('US','United States',['USA','United States of America']),('GB','United Kingdom',['UK'])]:
            c,_=Country.objects.get_or_create(code=code,defaults={'name':name})
            for alias in aliases:CountryAlias.objects.get_or_create(normalized_name=canonical(alias),defaults={'country':c,'name':alias})
        for kind,names in {
          'education_level':['Certificate','Diploma',"Bachelor's degree","Master's degree",'PhD'],
          'field':['Agriculture','Computer Science','Education','Business Administration','Medicine'],
          'qualification':['BA','BSc','MA','MSc','MBA','PhD'],
          'sector':['Education','ICT','Agriculture','Finance','Healthcare'],
          'occupation':['Teacher','Software Developer','Accountant']}.items():
            for name in names:CatalogTerm.objects.get_or_create(kind=kind,normalized_name=canonical(name),defaults={'name':name})
        self.stdout.write(self.style.SUCCESS('Alumni reference catalog seeded.'))
