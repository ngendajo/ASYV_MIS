
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views as v
from .bulk_members import add_department_members_bulk
from .lookups import lookup
from . import library_workflow as library
from .academic_years import academic_year_choices

router = DefaultRouter()

# Existing LFHS Reports API endpoints
for route, view, base in [
    ("authors", v.Authors, "lfhs-reports-authors"),
    ("categories", v.Categories, "lfhs-reports-categories"),
    ("books", v.Books, "lfhs-reports-books"),
    ("copies", v.Copies, "lfhs-reports-copies"),
    ("loans", v.Issues, "lfhs-reports-loans"),

    ("departments", v.Departments, "lfhs-reports-departments"),
    ("department-members", v.Members, "lfhs-reports-members"),
    ("department-leaders", v.Leaders, "lfhs-reports-leaders"),

    ("homerooms", v.Homerooms, "lfhs-reports-homerooms"),

    ("teacher-reports", v.TeacherReports, "lfhs-reports-teacher-reports"),
    ("teacher-items", v.TeacherItems, "lfhs-reports-teacher-items"),

    ("hod-reports", v.HoDReports, "lfhs-reports-hod-reports"),
    ("school-reports", v.SchoolReports, "lfhs-reports-school-reports"),
    ("school-absences", v.SchoolAbsences, "lfhs-reports-school-absences"),

    ("crc-weekly-reports", v.CRCReports, "lfhs-reports-crc-reports"),
    ("crc-weekly-items", v.CRCItems, "lfhs-reports-crc-items"),
]:
    router.register(route, view, basename=base)


urlpatterns = [
    path("library/borrower-check/", library.borrower_check),
    path("library/isbn/", library.find_isbn),
    path("library/issue/", library.issue_checked),
    path("library/staff-bulk-issue/", library.staff_bulk_issue),
    # General endpoints
    path("capabilities/", v.capabilities, name="lfhs-capabilities"),
    path("overview/", v.overview, name="lfhs-overview"),
    path("hod-workload/", v.hod_workload, name="lfhs-hod-workload"),

    # Bulk teacher assignment - must come before router.urls
    path(
        "department-members/bulk/",
        add_department_members_bulk,
        name="lfhs-department-members-bulk",
    ),
    path(
            "academic-years/",
            academic_year_choices,
            name="lfhs-academic-years",
        ),

    # Searchable lookup endpoints
    path(
        "lookups/departments/",
        lookup,
        {"kind": "departments"},
        name="lfhs-lookup-departments",
    ),
    path(
        "lookups/teachers/",
        lookup,
        {"kind": "teachers"},
        name="lfhs-lookup-teachers",
    ),

    # Generic lookup route for academic years, classes,
    # books, authors, categories, borrowers and copies
    path(
        "lookups/<str:kind>/",
        lookup,
        name="lfhs-lookup-generic",
    ),

    # Keep router LAST
    path("", include(router.urls)),
]
