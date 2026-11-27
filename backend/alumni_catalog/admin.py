from django.contrib import admin
from .models import Country,CountryAlias,CatalogTerm,CatalogAlias,EducationAnalytics,EmploymentAnalytics

@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display=('code','name','active');search_fields=('code','name')
@admin.register(CatalogTerm)
class CatalogTermAdmin(admin.ModelAdmin):
    list_display=('name','kind','country','active');list_filter=('kind','active','country');search_fields=('name','aliases__name')
admin.site.register([CountryAlias,CatalogAlias,EducationAnalytics,EmploymentAnalytics])
