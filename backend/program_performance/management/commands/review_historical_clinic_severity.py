"""Conservative, auditable historical clinical-severity backfill. Dry-run by default."""
import csv
import re
from pathlib import Path
from collections import Counter
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from program_performance.models import OperationalEvent

CLINIC_KINDS = ('clinic_visit','hospital_referral','emergency','referral_followup')
# Only explicit categorical statements, not diagnosis names or subjective adjectives.
EXPLICIT = re.compile(r'\b(?:on|at|classified\s+as|assessed\s+as|severity\s*[:=])\s+(?:a\s+)?(mild|moderate|severe|critical)\s+(?:level|severity|case)?\b',re.I)

class Command(BaseCommand):
    help = 'Review historical severity: explicit grades retained; undocumented records provisionally grouped as Mild, clearly unverified.'
    def add_arguments(self, parser):
        parser.add_argument('--apply',action='store_true')
        parser.add_argument('--report',default='clinic_severity_review.csv')
    def handle(self,*args,**options):
        report=Path(options['report'])
        if not report.parent.exists(): raise CommandError('CSV output directory does not exist')
        rows=[]; updates=[]
        for o in OperationalEvent.objects.filter(kind__in=CLINIC_KINDS).order_by('day','id').iterator():
            found=EXPLICIT.findall(o.details or '')
            value=found[0].lower() if len(set(map(str.lower,found)))==1 and found else 'mild'
            if o.severity!='pending':action='preserve_existing'
            elif found and len(set(map(str.lower,found)))==1:
                action='documented_assessment';updates.append((o.id,value,'historical_note'))
            else:
                action='provisional_mild_HIGH_PRIORITY_REVIEW' if o.kind in ('emergency','hospital_referral') else 'provisional_mild_needs_clinician_confirmation'
                updates.append((o.id,'mild','provisional_default'))
            rows.append({'event_id':o.id,'date':o.day.isoformat(),'kind':o.kind,
                         'student_id':o.student_id or '', 'health_problem':o.title,
                         'original_note':o.details,'existing_severity':o.severity,
                         'proposed_severity':value,'action':action})
        with report.open('w',newline='',encoding='utf-8-sig') as handle:
            writer=csv.DictWriter(handle,fieldnames=list(rows[0]) if rows else ['event_id','date','kind','student_id','health_problem','original_note','existing_severity','proposed_severity','action'])
            writer.writeheader();writer.writerows(rows)
        self.stdout.write(f'Reviewed {len(rows)} records: {dict(Counter(row["action"] for row in rows))}; CSV: {report.resolve()}')
        if not options['apply']:
            self.stdout.write('DRY RUN. No database writes; review original notes and classifications before --apply.')
            return
        with transaction.atomic():
            for pk,value,source in updates:
                OperationalEvent.objects.filter(id=pk,severity='pending').update(severity=value,severity_source=source)
        self.stdout.write(f'Applied {len(updates)} historical classifications; unverified Mild records remain tagged provisional_default and REQUIRE clinical confirmation.')
