"""Dry-run-first bridge from registry.StudentAcademicRecord to academics.ClassEnrollment.

Usage:
 python manage.py import_legacy_placements --report legacy_placement_review.csv
 python manage.py import_legacy_placements --apply --report legacy_placement_review.csv

No registry records are deleted, updated, or hidden. Unclear class sections are
reported for human correction, not guessed. Imports start at AcademicYear.start_date.
"""
import csv
from datetime import date
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from registry.models import StudentAcademicRecord, StudentProfile
from academics.models import AcademicClass, ClassEnrollment, ClassEnrollmentEvent


class Command(BaseCommand):
    help = 'Preview or safely import unambiguous legacy annual placements; retain all legacy records.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Actually create unambiguous placements')
        parser.add_argument('--report', default='legacy_placements_review.csv')
        parser.add_argument('--academic-year', type=int)

    def handle(self, *args, **opts):
        records = StudentAcademicRecord.objects.select_related('academic_year', 'student').order_by('pk')
        if opts['academic_year']:
            records = records.filter(academic_year_id=opts['academic_year'])
        report = []
        created = 0
        for record in records.iterator():
            classes = AcademicClass.objects.filter(
                academic_year_id=record.academic_year_id,
                level_combination__level_id=record.level_id,
            )
            if record.combination_id:
                classes = classes.filter(level_combination__combination_id=record.combination_id)
            else:
                classes = classes.filter(level_combination__combination__name__iexact='')
            matches = list(classes.values('pk', 'section', 'grade_id')[:3])
            existing = ClassEnrollment.objects.filter(
                student_id=record.student_id,
                academic_class__academic_year_id=record.academic_year_id,
            )
            status = 'review'; details = ''
            if existing.exists():
                status, details = 'already_enrolled', 'Existing class enrollment preserved'
            elif not record.combination_id:
                status, details = 'review', 'Legacy combination missing: choose class manually'
            elif len(matches) != 1:
                status, details = 'review', f'{len(matches) if len(matches)<3 else "3+"} matching classes; section requires confirmation'
            else:
                cls = AcademicClass.objects.select_related('academic_year').get(pk=matches[0]['pk'])
                # A cohort, if known in both places, should be reviewed rather than inferred.
                student_grade_id = getattr(record.student, 'grade_id', None)
                if student_grade_id and cls.grade_id and student_grade_id != cls.grade_id:
                    status, details = 'review', 'Class cohort differs from student cohort'
                else:
                    status, details = ('will_import' if not opts['apply'] else 'imported'), f'AcademicClass {cls.pk}'
                    if opts['apply']:
                        with transaction.atomic():
                            StudentProfile.objects.select_for_update().get(pk=record.student_id)
                            # Re-check after lock. Avoid duplicating on repeat runs.
                            if ClassEnrollment.objects.filter(student_id=record.student_id, academic_class__academic_year_id=record.academic_year_id).exists():
                                status, details = 'already_enrolled', 'Created previously; skipped'
                            else:
                                obj = ClassEnrollment.objects.create(
                                    student_id=record.student_id, academic_class=cls,
                                    enrolled_on=record.academic_year.start_date,
                                    status='completed' if record.academic_year.end_date < date.today() else 'active',
                                    exited_on=record.academic_year.end_date if record.academic_year.end_date < date.today() else None,
                                )
                                ClassEnrollmentEvent.objects.create(
                                    enrollment=obj, event_type='legacy_import',
                                    event_date=obj.enrolled_on,
                                    note=f'Imported from registry.StudentAcademicRecord #{record.pk}; original retained',
                                )
                                created += 1
            report.append([record.pk, record.student_id, record.academic_year.name,
                           record.level_id, record.combination_id or '', status, details])
        try:
            with open(opts['report'], 'w', newline='', encoding='utf-8-sig') as handle:
                writer = csv.writer(handle)
                writer.writerow(['legacy_record_id', 'student_id', 'academic_year', 'level_id', 'combination_id', 'result', 'detail'])
                writer.writerows(report)
        except OSError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Legacy rows reviewed: {len(report)}; imported: {created}; report: {opts['report']}"))
        if not opts['apply']:
            self.stdout.write('DRY RUN ONLY. Add --apply after reviewing missing/ambiguous class sections.')
