from django.contrib import admin
from .models import HealthProblem


@admin.register(HealthProblem)
class HealthProblemAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active', 'created_at')
    search_fields = ('name',)
    list_filter = ('is_active',)
