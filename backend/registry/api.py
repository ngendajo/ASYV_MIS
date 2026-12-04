"""Phase 1 people categories, reference lists and bulk operations.
All records retain the single users.User identity model.
"""
import io
import re
import csv
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction, IntegrityError
from django.db.models import Q, Prefetch
from django.http import FileResponse
from rest_framework import serializers, status, permissions, parsers
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView
from users.models import User
from users.serializers import UserSerializer
from users.views import IsSystemAdministrator
from registry.position_dashboards import has_program_oversight

class IsDirectoryViewer(permissions.BasePermission):
    """Read-only directory for CEO/Program Director; all other operations admin-only."""
    def has_permission(self, request, view):
        return bool(request.method in permissions.SAFE_METHODS and
                    has_program_oversight(request.user))

from .placement_bridge import placement_rows, add_placements
from academics.models import AcademicClass
from .models import (StudentProfile, StudentEPEnrollment, GuardianRelationship,
                     StaffAssignment, AcademicYear, Term, Grade, Family, Level, Combination,
                     EPProgram, Department, Position, AlumniEducation, AlumniEmployment)

DEFAULT_INITIAL_PASSWORD = 'Amahoro@1'  # Mandatory password change on first password login.
TEMPLATE_DIR = Path(__file__).resolve().parent / 'templates'

class ThirtyPerPage(PageNumberPagination):
    page_size = 30
    page_size_query_param = None

class CategoryList(APIView):
    permission_classes = [IsDirectoryViewer]
    def get(self, request):
        category = request.query_params.get('category','all')
        q = request.query_params.get('search','').strip()
        qs = User.objects.all().select_related('student_profile__family__grade').prefetch_related(
            'staff_assignments__department', 'staff_assignments__position',
            'guardian_relationships__student__user', 'student_profile__class_enrollments__academic_class__academic_year',
            'student_profile__class_enrollments__academic_class__level_combination__level',
            'student_profile__class_enrollments__academic_class__level_combination__combination',
            'student_profile__ep_enrollments__program', 'student_profile__guardians__guardian',
            'student_profile__further_education', 'student_profile__employment_history')
        if category == 'students': qs = qs.filter(student_profile__status='ongoing')
        elif category == 'alumni': qs = qs.filter(student_profile__status='graduated')
        elif category == 'staff': qs = qs.filter(staff_assignments__isnull=False)
        elif category == 'guardians': qs = qs.filter(guardian_relationships__isnull=False)
        elif category != 'all': return Response({'detail':'Invalid category.'},status=400)
        if q:
            search = (Q(names__icontains=q) | Q(email__icontains=q) | Q(reg_number__icontains=q) |
                      Q(gender__icontains=q) | Q(life_status__icontains=q) |
                      Q(marital_status__icontains=q) | Q(place_of_birth__icontains=q) |
                      Q(residence__icontains=q) | Q(student_profile__status__icontains=q) |
                      Q(student_profile__family__name__icontains=q) |
                      Q(student_profile__family__grade__name__icontains=q) |
                      Q(student_profile__class_enrollments__academic_class__academic_year__name__icontains=q) |
                      Q(student_profile__class_enrollments__academic_class__level_combination__level__name__icontains=q) |
                      Q(student_profile__class_enrollments__academic_class__level_combination__combination__name__icontains=q) |
                      Q(student_profile__ep_enrollments__program__name__icontains=q) |
                      Q(staff_assignments__department__name__icontains=q) |
                      Q(staff_assignments__position__name__icontains=q) |
                      Q(guardian_relationships__student__user__names__icontains=q) |
                      Q(guardian_relationships__student__user__reg_number__icontains=q) |
                      Q(guardian_relationships__relationship_type__icontains=q) |
                      Q(student_profile__further_education__institution__icontains=q) |
                      Q(student_profile__further_education__program__icontains=q) |
                      Q(student_profile__further_education__qualification__icontains=q) |
                      Q(student_profile__employment_history__employer__icontains=q) |
                      Q(student_profile__employment_history__job_title__icontains=q) |
                      Q(student_profile__employment_history__sector__icontains=q))
            if re.fullmatch(r'\d{4}-\d{2}-\d{2}',q):
                search |= Q(birth_day=q) | Q(student_profile__admission_date=q) | Q(student_profile__exit_date=q)
            qs = qs.filter(search)
        qs = qs.distinct().order_by('names','pk')
        pagination = ThirtyPerPage();page=pagination.paginate_queryset(qs,request,view=self)
        data=[person_data(user,request) for user in page]
        return pagination.get_paginated_response(data)

def education_data(row):
    return {'id': row.id, 'institution': row.institution, 'education_level': row.education_level,
            'program': row.program, 'qualification': row.qualification, 'scholarship': row.scholarship,
            'start_date': row.start_date, 'end_date': row.end_date, 'status': row.status}


def employment_data(row):
    return {'id': row.id, 'employer': row.employer, 'job_title': row.job_title,
            'employment_type': row.employment_type, 'sector': row.sector,
            'location': row.location, 'start_date': row.start_date,
            'end_date': row.end_date, 'is_current': row.is_current}


def person_data(user, request=None):
    result = UserSerializer(user, context={'request':request}).data
    sp = getattr(user,'student_profile',None)
    result['student'] = None
    if sp:
        result['student'] = {
            'status':sp.status, 'family_id':sp.family_id, 'family':sp.family.name,
            'grade':sp.family.grade.name, 'admission_date':sp.admission_date,
            'exit_date':sp.exit_date,
            'placements': placement_rows(sp),
            'leap':[{'program_id':e.program_id,'program':e.program.name,'status':e.status,'priority_order':e.priority_order}
                    for e in sp.ep_enrollments.all()],
            'education':[education_data(e) for e in sp.further_education.all()],
            'employment':[employment_data(e) for e in sp.employment_history.all()],
            'guardians':[{'id':g.guardian_id,'names':g.guardian.names,'relationship_type':g.relationship_type}
                         for g in sp.guardians.all()]
        }
    result['alumni'] = None
    if sp and sp.status == StudentProfile.Status.GRADUATED:
        educations = result['student']['education']
        employments = result['student']['employment']
        current_job = next((j for j in employments if j['is_current']), None)
        result['alumni'] = {
            'education': educations, 'employment': employments,
            'latest_education': educations[0] if educations else None,
            'current_employment': current_job,
            'latest_employment': current_job or (employments[0] if employments else None),
        }
    result['staff_assignments']=[{'department_id':a.department_id,'department':a.department.name,
                                  'position_id':a.position_id,'position':a.position.name,
                                  'start_date':a.start_date,'end_date':a.end_date,'is_primary':a.is_primary}
                                 for a in user.staff_assignments.all()]
    result['wards']=[{'student_user_id':g.student.user_id,'student_names':g.student.user.names,
                       'student_reg_number':g.student.user.reg_number,'relationship_type':g.relationship_type}
                      for g in user.guardian_relationships.all()]
    result['categories'] = ([('Current student' if sp.status=='ongoing' else 'Alumni' if sp.status=='graduated' else sp.status) ] if sp else [])
    if result['staff_assignments']: result['categories'].append('Staff')
    if result['wards']: result['categories'].append('Guardian')
    return result

class ReferenceOptions(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self,request):
        def rows(model,**extra): return list(model.objects.order_by('id').values('id','name',**extra))
        return Response({
            'academic_years':rows(AcademicYear), 'terms':list(Term.objects.values('id','academic_year_id','number','start_date','end_date')),
            'grades':rows(Grade), 'families':[{'id':f.id,'name':f.name,'grade':f.grade.name} for f in Family.objects.select_related('grade')],
            'levels':rows(Level),'combinations':rows(Combination), 'programs':list(EPProgram.objects.order_by('name').values('id','name','program_type','is_active')) ,
            'departments':[{'id':d.id,'name':d.name,'parent_id':d.parent_id} for d in Department.objects.all()],
            'positions':rows(Position),
            'academic_classes':[{'id': c.id, 'name': str(c), 'academic_year_id':c.academic_year_id, 'year':c.academic_year.name} for c in AcademicClass.objects.select_related('academic_year', 'level_combination__level', 'level_combination__combination').order_by('-academic_year__start_date','level_combination__level__name','level_combination__combination__name','section')[:3000]],
            'students':list(User.objects.filter(student_profile__isnull=False).order_by('names').values('id','names','reg_number')[:2000]),
        })

class PersonPayload(serializers.Serializer):
    email=serializers.EmailField()
    reg_number=serializers.CharField(max_length=50)
    names=serializers.CharField(max_length=200)
    gender=serializers.ChoiceField(choices=User.Gender.choices,allow_blank=True,required=False)
    life_status=serializers.ChoiceField(choices=User.LifeStatus.choices,required=False)
    marital_status=serializers.ChoiceField(choices=User.MaritalStatus.choices,allow_blank=True,required=False)
    birth_day=serializers.DateField(required=False,allow_null=True)
    place_of_birth=serializers.CharField(max_length=255,allow_blank=True,required=False)
    residence=serializers.CharField(max_length=255,allow_blank=True,required=False)
    is_active=serializers.BooleanField(required=False)
    student=serializers.JSONField(required=False)
    staff_assignments=serializers.JSONField(required=False)
    wards=serializers.JSONField(required=False)
    def validate_email(self,value):return value.strip().lower()
    def validate_reg_number(self,value):return value.strip()


def positive_id(value, label):
    try:
        num=int(value)
        if num<1:raise ValueError()
        return num
    except (ValueError,TypeError):raise serializers.ValidationError({label:'A valid ID is required.'})

def persist_categories(user, payload, actor=None):
    if 'student' in payload:
        student=payload['student']
        if student is not None:
            if not isinstance(student,dict):raise serializers.ValidationError({'student':'Must be an object.'})
            family=Family.objects.filter(pk=positive_id(student.get('family_id'),'family_id')).first()
            if not family:raise serializers.ValidationError({'family_id':'Family does not exist.'})
            student_status=student.get('status','ongoing')
            if student_status not in StudentProfile.Status.values:raise serializers.ValidationError({'status':'Invalid student status.'})
            if student_status=='died' and user.life_status!='died':raise serializers.ValidationError({'status':'Set life status to died first.'})
            profile,created=StudentProfile.objects.get_or_create(user=user,defaults={'family':family,'status':student_status})
            profile.family=family;profile.status=student_status
            if 'admission_date' in student:profile.admission_date=student.get('admission_date') or None
            if 'exit_date' in student:profile.exit_date=student.get('exit_date') or None
            profile.full_clean();profile.save()
            if 'academics' in student:
                raise serializers.ValidationError({'academics':'Use placements with academic_class_id instead of legacy academic-year/level/combination records.'})
            if 'placements' in student:
                add_placements(profile, student['placements'], recorded_by=actor)
            if 'leap' in student:
                data=student['leap']
                if not isinstance(data,list):raise serializers.ValidationError({'leap':'Must be a list.'})
                ids=set()
                for item in data:
                    program_id=positive_id(item.get('program_id'),'program_id')
                    program=EPProgram.objects.filter(pk=program_id).first()
                    if not program:raise serializers.ValidationError({'leap':'Unknown LEAP program.'})
                    typ=program.program_type
                    order=positive_id(item.get('priority_order',1),'priority_order')
                    if (program_id,typ) in ids:raise serializers.ValidationError({'leap':'Duplicate program and type.'})
                    ids.add((program_id,typ))
                    StudentEPEnrollment.objects.update_or_create(student=profile,program_id=program_id,status=typ,
                        defaults={'priority_order':order})
                for enrollment in profile.ep_enrollments.all():
                    if (enrollment.program_id,enrollment.status) not in ids:enrollment.delete()
            # Edit alumni history by stable record IDs. Omission leaves history untouched;
            # an explicit list synchronizes the visible rows.
            if 'education' in student:
                entries = student['education']
                if not isinstance(entries, list):
                    raise serializers.ValidationError({'education': 'Must be a list.'})
                kept = []
                for entry in entries:
                    if not isinstance(entry, dict):
                        raise serializers.ValidationError({'education': 'Every row must be an object.'})
                    institution = str(entry.get('institution', '')).strip()
                    if not institution:
                        raise serializers.ValidationError({'institution': 'Institution is required.'})
                    row_id = entry.get('id')
                    row = AlumniEducation.objects.filter(pk=row_id, student=profile).first() if row_id else AlumniEducation(student=profile)
                    if row_id and row is None:
                        raise serializers.ValidationError({'education': 'Unknown education record.'})
                    for key in ('institution','education_level','program','qualification','scholarship','status'):
                        if key in entry: setattr(row, key, str(entry[key]).strip())
                    for key in ('start_date','end_date'):
                        if key in entry: setattr(row, key, entry[key] or None)
                    row.save()
                    kept.append(row.pk)
                profile.further_education.exclude(pk__in=kept).delete()
            if 'employment' in student:
                entries = student['employment']
                if not isinstance(entries, list):
                    raise serializers.ValidationError({'employment': 'Must be a list.'})
                kept = []
                current_count = sum(bool(e.get('is_current', False)) for e in entries if isinstance(e, dict))
                if current_count > 1:
                    raise serializers.ValidationError({'employment': 'Only one job can be current.'})
                # Clear previous current flags before writing the new set.
                profile.employment_history.update(is_current=False)
                for entry in entries:
                    if not isinstance(entry, dict):
                        raise serializers.ValidationError({'employment': 'Every row must be an object.'})
                    row_id = entry.get('id')
                    row = AlumniEmployment.objects.filter(pk=row_id, student=profile).first() if row_id else AlumniEmployment(student=profile)
                    if row_id and row is None:
                        raise serializers.ValidationError({'employment': 'Unknown employment record.'})
                    for key in ('employer','job_title','employment_type','sector','location'):
                        if key in entry: setattr(row, key, str(entry[key]).strip())
                    for key in ('start_date','end_date'):
                        if key in entry: setattr(row, key, entry[key] or None)
                    row.is_current = bool(entry.get('is_current', False))
                    row.save()
                    kept.append(row.pk)
                profile.employment_history.exclude(pk__in=kept).delete()
    if 'staff_assignments' in payload:
        items=payload['staff_assignments']
        if not isinstance(items,list):raise serializers.ValidationError({'staff_assignments':'Must be a list.'})
        keys=set()
        for item in items:
            d=positive_id(item.get('department_id'),'department_id');p=positive_id(item.get('position_id'),'position_id')
            if (d,p) in keys:raise serializers.ValidationError({'staff_assignments':'Duplicate department/position.'})
            keys.add((d,p))
            a,_=StaffAssignment.objects.update_or_create(user=user,department_id=d,position_id=p,
                 defaults={'start_date':item.get('start_date') or None,'end_date':item.get('end_date') or None,'is_primary':bool(item.get('is_primary',False))})
            a.full_clean()
        for a in user.staff_assignments.all():
            if (a.department_id,a.position_id) not in keys:a.delete()
    if 'wards' in payload:
        items=payload['wards']
        if not isinstance(items,list):raise serializers.ValidationError({'wards':'Must be a list.'})
        ids=set()
        for item in items:
            student_user_id=positive_id(item.get('student_user_id'),'student_user_id')
            if student_user_id in ids:raise serializers.ValidationError({'wards':'Duplicate student.'})
            ids.add(student_user_id)
            profile=StudentProfile.objects.filter(user_id=student_user_id).first()
            if not profile:raise serializers.ValidationError({'wards':f'User ID {student_user_id} is not a student.'})
            if profile.user_id==user.id:raise serializers.ValidationError({'wards':'Cannot be own guardian.'})
            GuardianRelationship.objects.update_or_create(student=profile,guardian=user,
                defaults={'relationship_type':item.get('relationship_type','guardian')})
        user.guardian_relationships.exclude(student__user_id__in=ids).delete()

class PersonRegistration(APIView):
    permission_classes=[IsSystemAdministrator]
    parser_classes=[parsers.MultiPartParser,parsers.FormParser,parsers.JSONParser]
    def post(self,request):return self._save(request,None)
    def patch(self,request,pk):return self._save(request,pk)
    def _save(self,request,pk):
        import json
        try:
            raw=request.data.copy()
            categories=raw.get('categories_payload')
            if categories:
                try:categories=json.loads(categories)
                except ValueError:raise serializers.ValidationError({'categories_payload':'Invalid JSON.'})
            else: categories={key:raw[key] for key in ('student','staff_assignments','wards') if key in raw}
            for field in ('student','staff_assignments','wards','categories_payload','profile_photo','password'):
                raw.pop(field,None)
            if raw.get('birth_day') == '': raw['birth_day']=None
            basic=PersonPayload(data=raw,partial=bool(pk));basic.is_valid(raise_exception=True)
            with transaction.atomic():
                if pk:
                    user=User.objects.select_for_update().get(pk=pk)
                    for k,v in basic.validated_data.items():setattr(user,k,v)
                    user.full_clean();user.save()
                else:
                    user=User.objects.create_user(**basic.validated_data,password=DEFAULT_INITIAL_PASSWORD)
                    user.must_change_password=True
                    user.save(update_fields=['must_change_password'])
                photo=request.FILES.get('profile_photo')
                if photo:
                    UserSerializer().validate_profile_photo(photo)
                    user.profile_photo=photo;user.save(update_fields=['profile_photo'])
                if not pk and 'staff_assignments' in categories and not categories['staff_assignments']:
                    raise serializers.ValidationError({'staff_assignments':'Add at least one position and department.'})
                if not pk and 'wards' in categories and not categories['wards']:
                    raise serializers.ValidationError({'wards':'Link at least one existing student.'})
                persist_categories(user,categories,actor=request.user)
                return Response(person_data(User.objects.get(pk=user.pk),request),status=200 if pk else 201)
        except User.DoesNotExist:return Response({'detail':'Person not found.'},status=404)
        except (IntegrityError,DjangoValidationError) as exc:return Response({'detail':str(exc)},status=400)

class InitialPasswordChange(APIView):
    permission_classes=[permissions.IsAuthenticated]
    def post(self,request):
        old=request.data.get('old_password','');new=request.data.get('new_password','')
        if not request.user.check_password(old):return Response({'detail':'Incorrect current password.'},status=400)
        if new == DEFAULT_INITIAL_PASSWORD:return Response({'detail':'Choose a new private password.'},status=400)
        try:validate_password(new,request.user)
        except DjangoValidationError as e:return Response({'detail':' '.join(e.messages)},status=400)
        request.user.set_password(new);request.user.must_change_password=False
        request.user.save(update_fields=['password', 'must_change_password'])
        return Response({'detail':'Password changed.'})

class BulkImport(APIView):
    permission_classes=[IsSystemAdministrator]
    parser_classes=[parsers.MultiPartParser]
    def post(self,request):
        category=request.data.get('category','students')
        mode=request.data.get('mode','create')
        file=request.FILES.get('file')
        if category not in ('students','alumni','staff','guardians') or mode not in ('create','update'):
            return Response({'detail':'Invalid category or operation.'},status=400)
        if not file or not file.name.lower().endswith(('.xlsx','.csv')):return Response({'detail':'Upload an XLSX or CSV file.'},status=400)
        if file.size>5*1024*1024:return Response({'detail':'File exceeds 5 MB.'},status=400)
        try:rows=read_spreadsheet(file)
        except Exception as e:return Response({'detail':f'Could not read file: {str(e)}'},status=400)
        if len(rows)>1000:return Response({'detail':'Use batches of at most 1000 rows.'},status=400)
        errors=[];created=0;updated=0
        for index,row in enumerate(rows,start=2):
            if not any(v for v in row.values()):continue
            try:
                with transaction.atomic():
                    person=apply_bulk_row(row,category,mode,actor=request.user)
                    if mode=='create':created+=1
                    else:updated+=1
            except Exception as e:
                msg=getattr(e,'detail',str(e))
                errors.append({'row':index,'error':str(msg)[:500]})
        return Response({'created':created,'updated':updated,'errors':errors,'processed':created+updated+len(errors)})

class DownloadTemplate(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self,request,category,mode):
        if category not in ('students','alumni','staff','guardians') or mode not in ('create','update'):
            return Response({'detail':'Unknown template.'},status=404)
        path=TEMPLATE_DIR/f'{category}_{mode}.xlsx'
        if not path.exists():return Response({'detail':'Template not installed.'},status=404)
        return FileResponse(open(path,'rb'),as_attachment=True,filename=path.name,content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

COMMON=['reg_number','names','email','gender','life_status','marital_status','birth_day','place_of_birth','residence']
EXTRA={'students':['student_status','family_name','grade_name','academic_class','enrolled_on','placement_status','exited_on','ep_programs'],
       'alumni':['student_status','family_name','grade_name','academic_class','enrolled_on','placement_status','exited_on','ep_programs'],
       'staff':['department','position','start_date','end_date'],
       'guardians':['student_reg_number','relationship_type']}

def find_name(model,name,label,**filter_kwargs):
    obj=model.objects.filter(name__iexact=name.strip(),**filter_kwargs).first()
    if not obj:raise serializers.ValidationError({label:f'Unknown {label}: {name!r}. Create the reference record first.'})
    return obj

def apply_bulk_row(row,category,mode,actor=None):
    if not row.get('reg_number'):raise serializers.ValidationError({'reg_number':'Required.'})
    reg=row['reg_number'].strip()
    user=User.objects.filter(reg_number=reg).first()
    if mode=='create' and user:raise serializers.ValidationError({'reg_number':'Already exists.'})
    if mode=='update' and not user:raise serializers.ValidationError({'reg_number':'Record does not exist.'})
    incoming={k:v.strip() for k,v in row.items() if k in COMMON and v is not None and str(v).strip()}
    if mode=='create':
        for key in ('names','email'):
            if not incoming.get(key):raise serializers.ValidationError({key:'Required.'})
        incoming.setdefault('life_status','alive')
    if incoming.get('gender') and incoming['gender'] not in ('male','female'):raise serializers.ValidationError({'gender':'Select male or female.'})
    validator=PersonPayload(data=incoming,partial=mode=='update');validator.is_valid(raise_exception=True)
    if mode=='create':
        user=User.objects.create_user(**validator.validated_data,password=DEFAULT_INITIAL_PASSWORD)
        user.must_change_password=True;user.save(update_fields=['must_change_password'])
    else:
        for k,v in validator.validated_data.items():setattr(user,k,v)
        user.full_clean();user.save()
    if category in ('students','alumni'):
        family_name=row.get('family_name','').strip();grade_name=row.get('grade_name','').strip()
        if family_name:
            family_query=Family.objects.filter(name__iexact=family_name)
            if grade_name:family_query=family_query.filter(grade__name__iexact=grade_name)
            if family_query.count()!=1:raise serializers.ValidationError({'family_name':'Family is missing or ambiguous; specify a valid grade.'})
            family=family_query.first()
        else:
            old=StudentProfile.objects.filter(user=user).first()
            if not old:raise serializers.ValidationError({'family_name':'Required for new student profile.'})
            family=old.family
        st='graduated' if category=='alumni' else 'ongoing'
        if row.get('student_status'):st=row['student_status'].strip()
        if st not in StudentProfile.Status.values:raise serializers.ValidationError({'student_status':'Invalid student status.'})
        persist_categories(user,{'student':{'family_id':family.pk,'status':st}})
        profile=user.student_profile
        if row.get('academic_year') or row.get('level') or row.get('combination'):
            raise serializers.ValidationError({'academic_class': 'Legacy academic_year / level / combination columns are no longer accepted. Use academic_class.'})
        if row.get('academic_class'):
            name = row['academic_class'].strip()
            matches = AcademicClass.objects.select_related('academic_year','level_combination__level','level_combination__combination').all()
            # Resolve by full displayed class including year to avoid cross-year ambiguity.
            choices = [cls for cls in matches if str(cls).casefold() == name.casefold()]
            if len(choices) != 1:
                raise serializers.ValidationError({'academic_class': 'Use a unique full class label such as 2026-2027 · S4 ARH A.'})
            cls = choices[0]
            start_date = row.get('enrolled_on') or str(cls.academic_year.start_date)
            state = (row.get('placement_status') or 'active').strip().lower()
            end_date = (row.get('exited_on') or '').strip() or None
            add_placements(profile,[{'academic_class_id':cls.pk,'enrolled_on':start_date,
                                     'status':state,'exited_on':end_date}], recorded_by=actor)
        if row.get('ep_programs'):
            for i,name in enumerate(row['ep_programs'].split(';'),start=1):
                name=name.strip()
                if name:
                    program=find_name(EPProgram,name,'ep_program')
                    StudentEPEnrollment.objects.update_or_create(student=profile,program=program,status=program.program_type,defaults={'priority_order':i})
    elif category=='staff':
        if row.get('department') and row.get('position'):
            department=find_name(Department,row['department'],'department')
            position=find_name(Position,row['position'],'position')
            StaffAssignment.objects.get_or_create(user=user,department=department,position=position,
                defaults={'start_date':row.get('start_date') or None,'end_date':row.get('end_date') or None})
        elif mode=='create':raise serializers.ValidationError({'department':'Both department and position required.'})
    elif category=='guardians':
        student=User.objects.filter(reg_number=row.get('student_reg_number','')).first()
        if not student or not hasattr(student,'student_profile'):raise serializers.ValidationError({'student_reg_number':'Existing student registration number required.'})
        GuardianRelationship.objects.update_or_create(guardian=user,student=student.student_profile,
            defaults={'relationship_type':row.get('relationship_type') or 'guardian'})
    return user

def read_spreadsheet(file):
    if file.name.lower().endswith('.csv'):
        return [{k.strip():v for k,v in row.items() if k} for row in csv.DictReader(io.StringIO(file.read().decode('utf-8-sig')))]
    # XLSX read-only standard library parser. Does not execute formulas or macros.
    NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    with zipfile.ZipFile(file) as z:
        if sum(m.file_size for m in z.infolist())>30*1024*1024:raise ValueError('Uncompressed workbook too large.')
        shared=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            root=ET.fromstring(z.read('xl/sharedStrings.xml'))
            shared=[''.join(t.text or '' for t in si.iter(NS+'t')) for si in root.findall(NS+'si')]
        name='xl/worksheets/sheet1.xml'
        if name not in z.namelist():raise ValueError('The first worksheet is missing.')
        root=ET.fromstring(z.read(name))
        rows=[]
        for row in root.findall('.//'+NS+'sheetData/'+NS+'row'):
            cells={}
            for c in row.findall(NS+'c'):
                ref=c.get('r','A1');letters=re.match(r'[A-Z]+',ref).group()
                col=0
                for ch in letters:col=col*26+ord(ch)-64
                if c.find(NS+'f') is not None:raise ValueError('Formula cells are not supported in imports.')
                v=c.find(NS+'v');inline=c.find(NS+'is')
                value=v.text if v is not None and v.text is not None else ''
                if c.get('t')=='s' and value:value=shared[int(value)]
                if c.get('t')=='inlineStr' and inline is not None:value=''.join(t.text or '' for t in inline.iter(NS+'t'))
                cells[col]=str(value)
            rows.append(cells)
        if not rows:return []
        headers=[rows[0].get(i,'').strip() for i in range(1,max(rows[0])+1)]
        result=[]
        for row in rows[1:]:
            record={header:row.get(i,'') for i,header in enumerate(headers,start=1) if header}
            for key in ('birth_day','start_date','end_date','enrolled_on','exited_on'):
                value=record.get(key,'')
                if value and re.fullmatch(r'\d+(?:\.0+)?',value):
                    from datetime import datetime,timedelta
                    number=int(float(value))
                    if 20000 <= number <= 90000:
                        record[key]=(datetime(1899,12,30)+timedelta(days=number)).date().isoformat()
            result.append(record)
        return result
