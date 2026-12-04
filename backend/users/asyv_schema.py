"""Developer-only schema metadata. Never executes user-supplied SQL or reads row values."""
from collections import Counter
import re

CONCEPTS = {'students': ('registry_studentprofile',
              'academics_academicclass',
              'academics_levelcombination',
              'registry_level',
              'registry_combination',
              'registry_academicyear',
              'academics_classenrollment',
              'registry_family',
              'registry_grade'),
 'teachers': ('academics_teachingassignment',
              'academics_subsubjectassignment',
              'lfhs_reports_lfhsdepartmentmember',
              'lfhs_reports_lfhsdepartmentleader'),
 'academic_calendar': ('registry_academicyear', 'registry_term'),
 'classes_subjects': ('academics_academicclass',
                      'academics_levelcombination',
                      'registry_level',
                      'registry_combination',
                      'academics_classsubject',
                      'academics_subject',
                      'academics_classsubsubject',
                      'academics_subsubject'),
 'teacher_reports': ('lfhs_reports_weeklyteacherreport',
                     'lfhs_reports_teacherreportitem',
                     'lfhs_reports_teacherreportitem_assessment_class_subjects'),
 'homeroom': ('lfhs_reports_homeroomassignment',
              'lfhs_reports_teacherreportitem',
              'lfhs_reports_weeklyteacherreport'),
 'hod_reports': ('lfhs_reports_weeklyhodreport',
                 'lfhs_reports_lfhssubdepartment',
                 'lfhs_reports_lfhsdepartmentleader'),
 'projects': ('lfhs_reports_projectlist', 'lfhs_reports_projectreport'),
 'attendance': ('family_attendance_attendanceentry', 'academics_academicclass'),
 'curriculum': ('academics_curriculum',
                'academics_curriculumunit',
                'academics_curriculumtopic',
                'academics_topicprogress',
                'academics_classsubject'),
 'department': ('registry_department', 'program_performance_departmentaction'),
 'clinic': ('program_performance_operationalevent',),
 'public_health': ('program_performance_operationalevent',),
 'family': ('family_attendance_attendanceentry', 'registry_family'),
 'leap': ('registry_epprogram', 'registry_studentepenrollment'),
 'leap_attendance': ('program_performance_leapattendance',
                     'registry_epprogram'),
 'alumni': ('registry_alumniemployment', 'registry_alumnieducation'),
 'crc': ('lfhs_reports_weeklycrcitem', 'lfhs_reports_weeklycrcreport'),
 'library': ('lfhs_reports_book',
             'lfhs_reports_bookcopy',
             'lfhs_reports_issue_book'),
 'gender': ('registry_studentprofile',)}
ALIASES = {
    'students': 'student population pupils enrollment enrolment grade cohort',
    'teachers': 'teacher staff teaching assignments faculty membership',
    'academic_calendar': 'academic year term dates calendar',
    'classes_subjects': 'class classes subject subsubject sub-subject combination level',
    'teacher_reports': 'teacher weekly report assessment assessments homework quiz test notebook checks reflections incidents',
    'homeroom': 'homeroom meetings class mentor',
    'hod_reports': 'hod head department teamwork collaboration departmental reflections',
    'projects': 'project projects assigned in progress completed progress history',
    'attendance': 'school classroom attendance absences absenteeism',
    'curriculum': 'curriculum syllabus topics coverage completion',
    'department': 'departmental actions management targets',
    'clinic': 'clinic visits hospital referrals clinical severity',
    'public_health': 'public health hygiene meals life skills',
    'family': 'family residential parental wholeness attendance',
    'leap': 'leap enrichment clubs registration',
    'leap_attendance': 'leap attendance enrichment session presence',
    'alumni': 'alumni graduates employment jobs education',
    'crc': 'crc career resource center guidance',
    'library': 'library books borrowing loans overdue',
    'gender': 'gender boys girls male female',
}
# Existing live routes only. Other concepts are catalogued, not executable.
LIVE_INTENTS = frozenset(('attendance','gender','curriculum','department','clinic','leap','alumni','family','public_health','crc','leap_attendance'))

def build_catalog(connection):
    allowed = set(t for tables in CONCEPTS.values() for t in tables)
    output = {}
    with connection.cursor() as cursor:
        available = set(connection.introspection.table_names(cursor))
        for table in sorted(allowed & available):
            cols = connection.introspection.get_table_description(cursor, table)
            constraints = connection.introspection.get_constraints(cursor, table)
            links = []
            for info in constraints.values():
                fk = info.get('foreign_key')
                if fk and fk[0] in allowed and fk[0] in available:
                    links.append({'columns': info['columns'], 'target_table': fk[0], 'target_column': fk[1]})
            output[table] = {'columns': [c.name for c in cols], 'relationships': links}
    return {'version': 1, 'tables': output, 'concepts': {k: {'tables': [t for t in v if t in output], 'missing_tables': [t for t in v if t not in output], 'existing_live_intent': k in LIVE_INTENTS} for k,v in CONCEPTS.items()}}

def search_concepts(question):
    # Metadata search only; no authorization decision or query execution.
    words = set(re.findall(r'[a-z0-9]+', question.casefold()))
    scores = [(k,len(words & set(re.findall(r'[a-z0-9]+', aliases)))) for k,aliases in ALIASES.items()]
    return [k for k,n in sorted(scores,key=lambda x:(-x[1],x[0])) if n][:5]
