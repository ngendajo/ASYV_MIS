"""Delete 17-cohort StudentProfile rows and ORM cascading dependents, preserving User and reference tables.

Default is read-only. --apply requires exact database name and explicit confirmation.
Never uses TRUNCATE or deletes User, Family, Grade, EPProgram, AcademicClass, etc.
"""
import csv
import datetime
from pathlib import Path
from collections import Counter
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, connections
from django.db.models.deletion import Collector, ProtectedError, RestrictedError
from django.contrib.auth import get_user_model
from registry.models import Grade, Family, StudentProfile

class Command(BaseCommand):
    help = 'Preview or transactionally delete 17-cohort student/alumni profiles and related student-owned records.'

    def add_arguments(self, parser):
        parser.add_argument('--data-dir', required=True, help='Directory holding 17_people_enriched_all_cohorts.csv')
        parser.add_argument('--report', required=True)
        parser.add_argument('--apply', action='store_true')
        parser.add_argument('--confirm', default='', help='Must exactly equal DELETE_17_STUDENT_PROFILES')
        parser.add_argument('--expect-db', required=True, help='Required exact database name (asyv_db)')

    def handle(self, *args, **opts):
        db = 'default'
        db_name = connections[db].settings_dict['NAME']
        if db_name != opts['expect_db']:
            raise CommandError(f'Database mismatch: connected to {db_name!r}, expected {opts["expect_db"]!r}')
        path = Path(opts['data_dir']) / '17_people_enriched_all_cohorts.csv'
        if not path.is_file():
            raise CommandError(f'Source not found: {path}')
        with path.open(encoding='utf-8-sig', newline='') as fh:
            source = list(csv.DictReader(fh))
        if len(source) != 2182:
            raise CommandError(f'Expected 2182 source rows, got {len(source)}; refusing operation')
        names = {r['grade'].strip() for r in source}
        if len(names) != 17:
            raise CommandError(f'Expected 17 grades, found {len(names)}')
        resolved = {}
        for name in sorted(names):
            qs = Grade.objects.using(db).filter(name__iexact=name)
            found = list(qs.values_list('pk',flat=True)[:2])
            if len(found) != 1:
                raise CommandError(f'Grade {name!r} ambiguous or missing: {found}. Correct Grade names before reset.')
            resolved[name]=found[0]
        grade_ids = set(resolved.values())
        qs = StudentProfile.objects.using(db).filter(family__grade_id__in=grade_ids)
        profile_ids = list(qs.values_list('pk',flat=True))
        total_users = qs.values('user_id').distinct().count()
        family_counts = Counter(qs.values_list('family__grade__name',flat=True))
        collector=Collector(using=db)
        try:
            collector.collect(qs)
        except (ProtectedError,RestrictedError) as ex:
            raise CommandError(f'Protected related records prevent safe reset: {ex}')
        cascade_counts={model._meta.label: len(objects) for model,objects in collector.data.items()}
        fast_counts={q.model._meta.label: q.count() for q in collector.fast_deletes}
        # Critical: never allow a reverse cascading relationship to delete identities or catalogues.
        protected_labels={'users.User','registry.Grade','registry.Family','registry.AcademicYear','registry.EPProgram',
                          'academics.AcademicClass','registry.Level','registry.Combination'}
        if any(x in protected_labels or x.lower().endswith('.user') for x in cascade_counts):
            raise CommandError(f'Unsafe ORM cascade detected into reference/user model: {cascade_counts}')
        summary = [
            {'scope':'source','table':'source cohort entries','rows':len(source)},
            {'scope':'target','table':'StudentProfile','rows':len(profile_ids)},
            {'scope':'target','table':'distinct associated User accounts (PRESERVED)','rows':total_users},
        ]
        summary.extend({'scope':'cascade','table':label,'rows':count} for label,count in sorted(cascade_counts.items()))
        summary.extend({'scope':'fast_cascade','table':label,'rows':count} for label,count in sorted(fast_counts.items()))
        summary.extend({'scope':'grade','table':name,'rows':count} for name,count in sorted(family_counts.items()))
        dest = Path(opts['report']); dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('w',encoding='utf-8-sig',newline='') as fh:
            writer=csv.DictWriter(fh,fieldnames=['scope','table','rows']);writer.writeheader();writer.writerows(summary)
        self.stdout.write(f'DATABASE={db_name}; 17 cohort grades; candidate StudentProfiles={len(profile_ids)}; associated User accounts={total_users} (preserved). Report: {dest}')
        for label,count in sorted(cascade_counts.items()):
            self.stdout.write(f'  CASCADE {label}: {count}')
        if not opts['apply']:
            self.stdout.write('PREVIEW ONLY: no changes made. Inspect report and dependent tables.'); return
        if opts['confirm'] != 'DELETE_17_STUDENT_PROFILES':
            raise CommandError('To delete, supply --confirm DELETE_17_STUDENT_PROFILES')
        # Django cascades dependent FKs under an atomic transaction; no TRUNCATE or User deletion.
        with transaction.atomic(using=db):
            deleted_total, by_table=qs.delete()
        self.stdout.write(self.style.SUCCESS(f'DELETED {deleted_total} rows across Django dependent tables; details={by_table}. User accounts and reference tables preserved.'))
