"""ASYV MIS 17-cohort data import, deliberately conservative and repeatable.

Reads staged source CSV data from the ZIP package. Defaults to preview. Only updates
existing reference records and never creates Grades/Families/Levels/LEAPs/Mamas.
No existing academic, family, or death statuses are overwritten on disagreement.
"""
import csv
import datetime
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from django.contrib.auth import get_user_model
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from registry.models import Grade, Family, StudentProfile, EPProgram, StudentEPEnrollment


def norm(v):
    return ' '.join(sorted(re.findall(r'\w+', unicodedata.normalize('NFKD', str(v or '')).casefold())))


def load(path):
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def only(q):
    vals=list(q[:2]); return vals[0] if len(vals)==1 else None


def names_match(a,b):
    return norm(a)==norm(b)


def fields(model):
    return {f.name for f in model._meta.concrete_fields}


def date_or_none(value):
    try: return datetime.date.fromisoformat(str(value).strip()[:10]) if value else None
    except ValueError:return None


class Command(BaseCommand):
    help='Preview/import 17 cohort identity, profiles, current classes, typed LEAPs and alumni histories.'

    def add_arguments(self,p):
        p.add_argument('--data-dir',required=True)
        p.add_argument('--report',default='asyv_import_audit.csv')
        p.add_argument('--apply',action='store_true')
        p.add_argument('--allow-new-people',action='store_true')
        p.add_argument('--apply-capacity-families',action='store_true', help='Use capacity proposals only after DB occupancy verified; requires --apply')
        p.add_argument('--allow-inferred-dropouts',action='store_true')
        p.add_argument('--confirm-s6-candidates',action='store_true',help='Explicitly classify S6 graduation candidates as graduated (otherwise hold for review)')
        p.add_argument('--accept-distributed-families',action='store_true',help='Allow previously proposed family distributions only after DB verification')
        p.add_argument('--include-alumni-history',action='store_true', help='Add historical education and employment only for unambiguous matched people and compatible models')

    def handle(self,*args,**opts):
        path=Path(opts['data_dir']); required=['17_people_enriched_all_cohorts.csv','04_current_386.csv','05_leaps.csv','06_alumni_education.csv','07_alumni_employment.csv']
        for fn in required:
            if not (path/fn).is_file(): raise CommandError(f'Missing: {path/fn}')
        rows=load(path/required[0]); roster=load(path/required[1]); leaps=load(path/required[2]); education=load(path/required[3]);employment=load(path/required[4]); class_candidates=load(path/'09_class_candidates.csv')
        if len(rows)!=2182 or len(roster)!=386 or len({r['grade'] for r in rows})!=17:
            raise CommandError('Source row/count mismatch; verify file version, no import performed')
        User=get_user_model();Ufields=fields(User); log=[];counts=Counter();resolved={};by_alias=defaultdict(set)
        for p in rows:
            for token in [p['report_registration'],p.get('alumni_alias_registration'),p.get('current_registration')]:
                if token:by_alias[token.strip()].add((p['grade'],p['report_registration']))
        def audit(category,p,decision,reason=''):
            log.append({'category':category,'grade':p.get('grade',''),'report_registration':p.get('report_registration',''),'name':p.get('report_name',''),'decision':decision,'reason':str(reason)[:700]})
            counts[category+':'+decision]+=1
        def apply_change(fn):
            if not opts['apply']:return
            with transaction.atomic():fn()
        reg_owners=Counter(p['report_registration'] for p in rows if p['report_registration'])
        for p in rows:
            k=(p['grade'],p['report_registration']);registration=p['report_registration'].strip()
            if norm(p.get('report_name')) == norm('Student Test'):
                audit('PERSON',p,'SKIP','Demo/test row excluded from production');continue
            if not registration or reg_owners[registration]>1:
                audit('PERSON',p,'REVIEW','Blank/duplicate registration number');continue
            g=only(Grade.objects.filter(name__iexact=p['grade']))
            if g is None:
                audit('PERSON',p,'REVIEW','Existing grade missing or ambiguous (cohort naming issue)');continue
            family=p['family_name'].strip()
            if not family:
                audit('PERSON',p,'REVIEW','Family missing; profile requires family, no invented assignments');continue
            fam=only(Family.objects.filter(grade=g,name__iexact=family))
            # Pelé was corrupted in some CSV encodings. Only resolve when exactly
            # one SAME-GRADE family carries the distinctive full-name phrase.
            if not fam and ('edson arantes do nascimento' in family.casefold()):
                fam=only(Family.objects.filter(grade=g,name__icontains='Edson Arantes'))
            if not fam:
                audit('PERSON',p,'REVIEW',f'Existing family missing in grade: {family}');continue
            # Guard actual occupancy even for approved family links. A same-grade family must not exceed 20 girls/24 boys.
            gender=p.get('gender','').lower()
            users=[]
            for reg in dict.fromkeys([registration,p.get('current_registration','').strip(),p.get('alumni_alias_registration','').strip()]):
                if reg:
                    u=only(User.objects.filter(reg_number=reg))
                    if u:users.append(u)
            if len({u.pk for u in users})>1:
                audit('PERSON',p,'REVIEW','Multiple database accounts for source ID and aliases');continue
            u=users[0] if users else None
            if u and not (names_match(u.names,p['report_name']) or names_match(u.names,p.get('alumni_alias_name')) or (p.get('current_registration') and names_match(u.names,p.get('source_name')))):
                audit('PERSON',p,'REVIEW',f'Database registration belongs to different name: {u.names}');continue
            # Verified current students with same-name historical people in OTHER
            # cohorts are distinct people. Allow only these exact grade/register/
            # family/gender/class combinations. All other name collisions remain
            # blocked for individual identity review.
            verified_distinct_current = {
                ('Ingabe','2029173049','mugisha fred','Archimedes','male','S4 ARH A'),
                ('Ingabo','2028161012','mutoni gloria','Niyitegeka Felestin','female','S5 MSII'),
                ('Ingabo','2028165103','uwase alice','Irena Sendler','female','S5 MSI'),
            }
            distinct_key = (p['grade'],registration,p['report_name'].strip().casefold(),family,gender,p.get('current_class','').strip())
            if not u and User.objects.filter(names__iexact=p['report_name']).exists() and distinct_key not in verified_distinct_current:
                audit('PERSON',p,'REVIEW','Existing same-name account requires registration review');continue
            if not u and not opts['allow_new_people']:
                audit('PERSON',p,'REVIEW','Creation disabled: use --allow-new-people after preview');continue
            if p.get('family_assignment_method') in ('capacity_proposed','allocation_proposed') and not opts['accept_distributed_families']:
                audit('PERSON',p,'REVIEW','Capacity family proposal requires separate approval');continue
            current_status=p['academic_status']
            if current_status=='graduated_candidate' and not opts['confirm_s6_candidates']:
                audit('PERSON',p,'REVIEW','S6 evidence is not confirmed graduation; enable --confirm-s6-candidates only after validating completion');continue
            proposed={'ongoing':'ongoing','graduated_candidate':'graduated','dropped_inferred':'dropped','dropped':'dropped','died':'died'}.get(current_status)
            if proposed is None:
                audit('PERSON',p,'REVIEW',f'Unknown status {current_status}');continue
            if current_status=='dropped_inferred' and not opts['allow_inferred_dropouts']:
                audit('PERSON',p,'REVIEW','Inferred dropout requires approval flag');continue
            profile=only(StudentProfile.objects.filter(user=u)) if u else None
            if profile and profile.family_id!=fam.id:
                audit('PERSON',p,'REVIEW','Existing profile family differs; do not overwrite');continue
            if profile and profile.status!=proposed:
                # Existing verified status protects against non-evidenced downgrades.
                audit('PERSON',p,'REVIEW',f'Status differs: DB={profile.status}, source={proposed}');continue
            # If family is already beyond capacity, link can still describe historical enrollment;
            # but allocation to a NEW family under capacity proposals is prohibited by recheck below.
            if p.get('family_assignment_method') in ('capacity_proposed','allocation_proposed','user_approved_distribution'):
                if gender not in ('male','female') or p.get('gender_source','').startswith('planning_suggestion'):
                    audit('PERSON',p,'REVIEW','Capacity allocation needs verified gender; planning suggestions alone are insufficient');continue
                same=StudentProfile.objects.filter(family=fam)
                db_count=same.count()
                if not profile and db_count >= ((21 if (p.get('family_assignment_method')=='user_approved_distribution' and gender=='female' and registration in ('2023126196','2023126213')) else (20 if gender=='female' else 24))):
                    audit('PERSON',p,'REVIEW',f'Family occupancy {db_count} at limit');continue
                other=list(same.exclude(pk=profile.pk if profile else None).values_list('user__gender',flat=True).distinct())
                if any(x not in (gender,'') for x in other):
                    audit('PERSON',p,'REVIEW','Family has students with different gender');continue
            def save_person():
                nonlocal u,profile
                if u is None:
                    email=(p.get('email') or '').strip().lower()
                    try:
                        validate_email(email)
                    except ValidationError:
                        email=''
                    if not email or User.objects.filter(email__iexact=email).exists():
                        email=f'asyv17-{registration}@example.invalid'
                    if User.objects.filter(email__iexact=email).exists():raise ValueError('Unique placeholder email collision')
                    u=User(reg_number=registration,names=p['report_name'],email=email,is_active=False)
                    u.set_unusable_password()
                changed=[]
                if p.get('gender') in ('male','female') and not getattr(u,'gender',None):u.gender=p['gender'];changed.append('gender')
                for target,source in [('birth_day','birth_date'),('place_of_birth','birth_place'),('residence','current_residence_district')]:
                    value=date_or_none(p.get(source)) if target=='birth_day' else (p.get(source) or '').strip()
                    if target in Ufields and value and not getattr(u,target,None):setattr(u,target,value);changed.append(target)
                # Life status: confirmed source death while enrolled, or explicit alumni death; do not invent death date.
                if p.get('life_status')=='died' and 'life_status' in Ufields and p.get('academic_status')=='died':u.life_status='died';changed.append('life_status')
                u.full_clean();u.save()
                if profile is None:
                    profile=StudentProfile(user=u,family=fam,status=proposed);profile.full_clean();profile.save()
                # Existing profile and family preserved when equal
            if opts['apply']:
                try:apply_change(save_person)
                except Exception as e:audit('PERSON',p,'ERROR',repr(e));continue
            resolved[k]=(u,profile,p)
            audit('PERSON',p,'IMPORTED' if opts['apply'] else 'READY',f'{family}; {current_status}; gender={gender}')
        # Current class placement: match by ACTUAL schema fields, not a guessed
        # AcademicClass.name. Never fabricate historical class enrollments.
        try:
            AcademicClass=apps.get_model('academics','AcademicClass')
            Enrollment=apps.get_model('academics','ClassEnrollment')
        except LookupError:
            AcademicClass=Enrollment=None
        def class_code(value):
            return ''.join(ch for ch in str(value or '').upper() if ch.isalnum())
        candidates=defaultdict(list)
        for item in class_candidates:
            candidates[(item['grade'].casefold(),class_code(item['class_name']))].append(item)
        for r in roster:
            keys=[k for k in by_alias.get(r['admission_no'].strip(),set()) if k in resolved]
            stub={'grade':r['grade'],'report_registration':r['admission_no'],'report_name':r['full_name']}
            if len(keys)!=1 or AcademicClass is None or Enrollment is None:
                audit('CLASS',stub,'REVIEW','Missing/ambiguous student identity or academics models');continue
            u,sp,p=resolved[keys[0]]
            if opts['apply'] and not sp:
                audit('CLASS',stub,'REVIEW','Class placement requires an imported StudentProfile');continue
            if not (names_match(r['full_name'],p['report_name']) or
                    names_match(r['full_name'],p.get('source_name')) or
                    (u and names_match(r['full_name'],u.names))):
                audit('CLASS',stub,'REVIEW','Roster name disagreement');continue
            want=candidates.get((r['grade'].casefold(),class_code(r['class_name'])),[])
            if len(want)!=1:
                audit('CLASS',stub,'REVIEW','Class candidate not uniquely identified in source catalogue');continue
            item=want[0]
            # Exactly one 2026-27 AcademicClass with same grade, level,
            # combination and section. An existing class must not be inferred
            # from name alone or taken from a different grade.
            matched=AcademicClass.objects.filter(
                academic_year__name=item['academic_year'],
                grade__name__iexact=item['grade'],
                level_combination__level__name__iexact=item['level'],
                level_combination__combination__name__iexact=item['combination'],
                section__iexact=item['section'] or ''
            )
            c=only(matched)
            if c is None:
                audit('CLASS',stub,'REVIEW','AcademicClass reference missing/ambiguous; run checked class creation SQL');continue
            if sp and Enrollment.objects.filter(student=sp,academic_class=c).exists():
                audit('CLASS',stub,'EXISTS',r['class_name']);continue
            if sp and Enrollment.objects.filter(student=sp,academic_class__academic_year=c.academic_year,exited_on__isnull=True).exists():
                audit('CLASS',stub,'REVIEW','Another active class exists; requires transfer record');continue
            if opts['apply']:
                try:
                    with transaction.atomic():
                        x=Enrollment(student=sp,academic_class=c,enrolled_on=c.academic_year.start_date)
                        x.full_clean();x.save()
                except Exception as e:
                    audit('CLASS',stub,'ERROR',repr(e));continue
            audit('CLASS',stub,'IMPORTED' if opts['apply'] else 'READY',r['class_name'])
        # LEAP: only exact typed catalog entries, never create an EPProgram.
        for r in leaps:
            keys=[k for k in by_alias.get(r['admission_no'].strip(),set()) if k in resolved]
            stub={'grade':r['grade'],'report_registration':r['admission_no'],'report_name':r['full_name']}
            if len(keys)!=1:
                audit('LEAP',stub,'REVIEW','Person identity unresolved or multiple matches');continue
            u,sp,p=resolved[keys[0]]
            if sp is None:
                audit('LEAP',stub,'REVIEW','Student profile not created');continue
            pf=fields(EPProgram)
            q=EPProgram.objects.filter(name__iexact=r['program_name'])
            if 'program_type' in pf:q=q.filter(program_type=r['program_type'])
            prog=only(q)
            if prog is None:
                audit('LEAP',stub,'REVIEW','Existing program + type not found uniquely');continue
            if StudentEPEnrollment.objects.filter(student=sp,program=prog).exists():
                audit('LEAP',stub,'EXISTS',prog.name);continue
            status=r.get('program_type',''); sf=StudentEPEnrollment._meta.get_field('status')
            if status and sf.choices and status not in {x[0] for x in sf.choices}:
                audit('LEAP',stub,'REVIEW',f'StudentEPEnrollment.status lacks {status}');continue
            if opts['apply']:
                try:
                    with transaction.atomic():
                        x=StudentEPEnrollment(student=sp,program=prog,status=status,priority_order=1);x.full_clean();x.save()
                except Exception as e:audit('LEAP',stub,'ERROR',repr(e));continue
            audit('LEAP',stub,'IMPORTED' if opts['apply'] else 'READY',prog.name)
        if opts['include_alumni_history']:
            self.import_histories(education,employment,by_alias,resolved,audit,opts['apply'])
        out=Path(opts['report']);out.parent.mkdir(parents=True,exist_ok=True)
        with out.open('w',newline='',encoding='utf-8-sig') as fh:
            w=csv.DictWriter(fh,fieldnames=['category','grade','report_registration','name','decision','reason']);w.writeheader();w.writerows(log)
        self.stdout.write(f"{'APPLIED' if opts['apply'] else 'PREVIEW'}: {dict(counts)}; audit={out}")

    def import_histories(self,education,employment,by_alias,resolved,audit,apply):
        try:E=apps.get_model('registry','AlumniEducation');J=apps.get_model('registry','AlumniEmployment')
        except LookupError:
            for r in education+employment:audit('HISTORY',{'grade':r['grade'],'report_registration':r['admission_no'],'report_name':r['full_name']},'REVIEW','Alumni history model missing')
            return
        for category,rows,model in [('EDUCATION',education,E),('EMPLOYMENT',employment,J)]:
            f=fields(model)
            for r in rows:
                stub={'grade':r['grade'],'report_registration':r['admission_no'],'report_name':r['full_name']}
                keys=[k for k in by_alias.get(r['admission_no'].strip(),set()) if k in resolved]
                if len(keys)!=1 or not names_match(r['full_name'],resolved[keys[0]][2]['report_name']):
                    audit(category,stub,'REVIEW','Unique student ID and name match required');continue
                u,sp,p=resolved[keys[0]]
                if sp is None or sp.status!='graduated' and p['academic_status']!='graduated_candidate':
                    audit(category,stub,'REVIEW','Graduation not verified');continue
                if category=='EDUCATION':
                    institution=r['university'].strip();program=r['study_program'].strip();qualification=r['qualification'].strip()
                    if not institution or not {'institution','program','qualification'}.issubset(f):
                        audit(category,stub,'REVIEW','Normalized education catalogue/schema requires separate FK mapping');continue
                    attrs={'student':sp,'institution':institution,'education_level':r['education_level'],'program':program,'qualification':qualification}
                    identity={'student':sp,'institution':institution,'program':program,'qualification':qualification}
                else:
                    employer=r['employer'].strip();title=r['job_title'].strip()
                    if not employer and not title:continue
                    if not {'employer','job_title'}.issubset(f):
                        audit(category,stub,'REVIEW','Normalized employer catalogue/schema requires FK mapping');continue
                    typ=r.get('employment_type','').lower().replace(' ','_')
                    valid={x[0] for x in model._meta.get_field('employment_type').choices} if 'employment_type' in f else set()
                    attrs={'student':sp,'employer':employer,'job_title':title}
                    if typ in valid:attrs['employment_type']=typ
                    identity={'student':sp,'employer':employer,'job_title':title}
                if model.objects.filter(**identity).exists():audit(category,stub,'EXISTS','Already recorded');continue
                if apply:
                    try:
                        with transaction.atomic():
                            obj=model(**attrs);obj.full_clean();obj.save()
                    except Exception as e:audit(category,stub,'ERROR',repr(e));continue
                audit(category,stub,'IMPORTED' if apply else 'READY',str(identity))
