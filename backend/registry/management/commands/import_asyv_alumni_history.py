"""ASYV 17-cohort alumni histories (legacy text model + typed LEAP links).

Dry-run by default. Never creates people, family or normalized reference catalogues.
Source alumni EP, education, employment are staged separately with full originals.
"""
import csv
import re
import unicodedata
from collections import Counter,defaultdict
from pathlib import Path
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from registry.models import StudentProfile,EPProgram,StudentEPEnrollment


def norm(v):
    return ' '.join(sorted(re.findall(r'\w+',unicodedata.normalize('NFKD',str(v or '')).casefold())))

def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def unique(query):
    objects=list(query[:2]);return objects[0] if len(objects)==1 else None

class Command(BaseCommand):
    help='Preview/apply alumni typed LEAP, further education and employment (never create catalogues).'
    def add_arguments(self,p):
        p.add_argument('--data-dir',required=True)
        p.add_argument('--report',default='asyv_alumni_history_audit.csv')
        p.add_argument('--apply',action='store_true')
    def handle(self,*args,**opts):
        root=Path(opts['data_dir']);names=['17_people_enriched_all_cohorts.csv','26_alumni_leaps_typed.csv','27_alumni_education_merged.csv','28_alumni_employment_merged.csv']
        for n in names:
            if not (root/n).exists():raise CommandError('Missing '+n)
        people=read(root/names[0]);leaps=read(root/names[1]);education=read(root/names[2]);employment=read(root/names[3]); User=get_user_model()
        # Every alias is mapped to a single source person only when no collision exists.
        aliases=defaultdict(set);bykey={}
        for row in people:
            key=(row['grade'].casefold(),row['report_registration'])
            bykey[key]=row
            for v in (row.get('report_registration'),row.get('alumni_alias_registration'),row.get('current_registration')):
                if v and v.strip():aliases[v.strip()].add(key)
        audit=[];counts=Counter()
        def log(group,r,decision,info=''):
            audit.append([group,r.get('grade',''),r.get('admission_no',''),r.get('full_name',''),decision,str(info)[:400]])
            counts[group+':'+decision]+=1
        def person(r):
            reg=(r.get('admission_no') or '').strip(); candidate=aliases.get(reg,set());g=(r.get('grade') or '').casefold()
            candidate=[key for key in candidate if key in bykey and key[0]==g]
            if len(candidate)!=1:return None,'Ambiguous or absent cohort + registration match'
            src=bykey[candidate[0]]
            if not norm(src['report_name'])==norm(r.get('full_name')) and not norm(src.get('alumni_alias_name'))==norm(r.get('full_name')):
                return None,'Name differs from canonical report identity; review alias before joining'
            matched=[]
            for reg2 in {src['report_registration'],src.get('alumni_alias_registration',''),src.get('current_registration','')}:
                if reg2:matched.extend(User.objects.filter(reg_number=reg2))
            if len({u.pk for u in matched})!=1:return None,'User not found uniquely in database'
            u=matched[0]
            if norm(u.names)!=norm(src['report_name']) and norm(u.names)!=norm(src.get('alumni_alias_name')):
                return None,'Database user identity differs'
            profile=unique(StudentProfile.objects.filter(user=u))
            if not profile:return None,'StudentProfile not found'
            if profile.status!='graduated':return None,'Education, employment and alumni LEAP require graduated academic status'
            return profile,''
        for r in leaps:
            p,reason=person(r)
            if not p:log('LEAP',r,'REVIEW',reason);continue
            prog=unique(EPProgram.objects.filter(name__iexact=r['program_name'],program_type=r['program_type']))
            if not prog:log('LEAP',r,'REVIEW','Existing typed EPProgram not found uniquely');continue
            if StudentEPEnrollment.objects.filter(student=p,program=prog).exists():log('LEAP',r,'EXISTS',prog.name);continue
            if opts['apply']:
                try:
                    with transaction.atomic():
                        x=StudentEPEnrollment(student=p,program=prog,status=r['program_type'],priority_order=1);x.full_clean();x.save()
                except Exception as e:log('LEAP',r,'ERROR',repr(e));continue
            log('LEAP',r,'APPLIED' if opts['apply'] else 'READY',prog.name)
        try:E=apps.get_model('registry','AlumniEducation');J=apps.get_model('registry','AlumniEmployment')
        except LookupError:E=J=None
        for category,rows,Model in [('EDUCATION',education,E),('EMPLOYMENT',employment,J)]:
            for r in rows:
                p,reason=person(r)
                if not p:log(category,r,'REVIEW',reason);continue
                if Model is None:log(category,r,'REVIEW','Target Django model missing');continue
                fields={f.name for f in Model._meta.concrete_fields}
                if category=='EDUCATION':
                    # Only write to the compatible legacy TEXT history model, never a FK with raw string.
                    if not all(k in fields and Model._meta.get_field(k).get_internal_type() in ('CharField','TextField') for k in ('institution','program')):
                        log(category,r,'REVIEW','Schema uses normalized FKs; map existing reference IDs before adding history');continue
                    attrs={'student':p,'institution':r['university'].strip(),'program':r['study_program'].strip()}
                    if 'scholarship' in fields:attrs['scholarship']=r['scholarship'][:200]
                    if not attrs['institution']:log(category,r,'REVIEW','Institution blank');continue
                    identity={k:attrs[k] for k in ('student','institution','program')}
                else:
                    if not all(k in fields and Model._meta.get_field(k).get_internal_type() in ('CharField','TextField') for k in ('employer','job_title')):
                        log(category,r,'REVIEW','Employer fields not text; map existing reference IDs');continue
                    attrs={'student':p,'employer':r['employer'].strip(),'job_title':r['job_title'].strip()}
                    if 'sector' in fields:attrs['sector']=r['sector'][:120]
                    if not attrs['employer'] and not attrs['job_title']:continue
                    identity={k:attrs[k] for k in ('student','employer','job_title')}
                if Model.objects.filter(**identity).exists():log(category,r,'EXISTS',str(identity));continue
                if opts['apply']:
                    try:
                        with transaction.atomic():
                            obj=Model(**attrs);obj.full_clean();obj.save()
                    except Exception as e:log(category,r,'ERROR',repr(e));continue
                log(category,r,'APPLIED' if opts['apply'] else 'READY',str(identity))
        out=Path(opts['report']);out.parent.mkdir(parents=True,exist_ok=True)
        with out.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(['category','grade','admission_no','full_name','decision','details']);w.writerows(audit)
        self.stdout.write(str(dict(counts))+'; audit: '+str(out))
