from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User
@admin.register(User)
class UserAdmin(BaseUserAdmin):
    model=User
    list_display=('email','reg_number','names','life_status','is_active','is_staff')
    search_fields=('email','reg_number','names','residence')
    list_filter=('life_status','gender','is_active')
    ordering=('names',)
    fieldsets=((None,{'fields':('email','password','google_sub')}),
      ('Personal information',{'fields':('names','reg_number','profile_photo','gender','life_status','marital_status','birth_day','place_of_birth','residence')}),
      ('Access',{'fields':('school_code','is_active','is_staff','is_superuser','groups','user_permissions')}),
      ('Dates',{'fields':('last_login','date_joined','updated_at')}))
    readonly_fields=('last_login','date_joined','updated_at','google_sub')
    add_fieldsets=((None,{'classes':('wide',),'fields':('email','names','reg_number','password1','password2','is_active','is_staff')}),)
