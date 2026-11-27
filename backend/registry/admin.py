from django.contrib import admin
from .models import AcademicYear,Term,Grade,Family,StudentProfile,Level,Combination,StudentAcademicRecord,EPProgram,StudentEPEnrollment

class TermInline(admin.TabularInline):
    model=Term
    extra=3
    max_num=3
@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display=('name','start_date','end_date','is_active')
    inlines=[TermInline]
@admin.register(Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display=('name','start_academic_year','end_academic_year')
@admin.register(Family)
class FamilyAdmin(admin.ModelAdmin):
    list_display=('name','grade','is_active')
    list_filter=('grade',)
@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display=('user','family','status','admission_date')
    search_fields=('user__names','user__reg_number')
    list_filter=('status','family__grade')
@admin.register(StudentAcademicRecord)
class StudentAcademicRecordAdmin(admin.ModelAdmin):
    list_display=('student','academic_year','level','combination')
    list_filter=('academic_year','level')
@admin.register(StudentEPEnrollment)
class StudentEPEnrollmentAdmin(admin.ModelAdmin):
    list_display=('student','program','status','priority_order')
    list_filter=('status',)
admin.site.register(Level)
admin.site.register(Combination)
@admin.register(EPProgram)
class EPProgramAdmin(admin.ModelAdmin):
    list_display=('name','program_type','is_active')
    list_filter=('program_type','is_active')


from .models import Department, Position, StaffAssignment, GuardianRelationship
admin.site.register(Department)
admin.site.register(Position)
admin.site.register(StaffAssignment)
admin.site.register(GuardianRelationship)

from .models import AlumniEducation, AlumniEmployment

@admin.register(AlumniEducation)
class AlumniEducationAdmin(admin.ModelAdmin):
    list_display = ('student', 'institution', 'program', 'status', 'start_date')
    search_fields = ('student__user__names', 'student__user__reg_number', 'institution', 'program')
    list_filter = ('status',)

@admin.register(AlumniEmployment)
class AlumniEmploymentAdmin(admin.ModelAdmin):
    list_display = ('student', 'employer', 'job_title', 'employment_type', 'is_current')
    search_fields = ('student__user__names', 'student__user__reg_number', 'employer', 'job_title')
    list_filter = ('employment_type', 'is_current')
