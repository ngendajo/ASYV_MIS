from django.contrib import admin
from . import models as m
for model in (m.Author,m.Category,m.Book,m.BookCopy,m.Issue_Book,m.LFHSSubDepartment,m.LFHSDepartmentMember,m.LFHSDepartmentLeader,m.HomeroomAssignment,m.WeeklyTeacherReport,m.TeacherReportItem,m.WeeklyHoDReport,m.ProgramWeeklyReport,m.ProgramWeeklyAbsence,m.WeeklyCRCReport,m.WeeklyCRCItem):
    admin.site.register(model)
