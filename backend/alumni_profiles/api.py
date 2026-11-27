from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from users.views import IsSystemAdministrator
from registry.models import StudentProfile, AlumniEducation, AlumniEmployment
from alumni_catalog.models import Country
from .models import (University, Employer, EducationLevel, StudyProgram,
                     Qualification, EducationReference, EmploymentReference, normalized)

REF_MODELS = {
    'universities': University, 'employers': Employer,
    'education-levels': EducationLevel, 'qualifications': Qualification,
    'programs': StudyProgram,
}


def describe(obj):
    data = {'id': obj.pk, 'name': obj.name}
    for key in ('country_id', 'city', 'district', 'address', 'industry', 'abbreviation', 'category', 'rank', 'is_active'):
        if hasattr(obj, key):
            data[key] = getattr(obj, key)
    if getattr(obj, 'country_id', None):
        data['country_name'] = obj.country.name
    return data


def invalid(exc):
    return Response({'detail': getattr(exc, 'message_dict', None) or str(exc)}, status=400)


class ReferenceDirectory(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request, kind):
        if kind == 'countries':
            q = Country.objects.filter(active=True)
            needle = request.query_params.get('search', '').strip()
            if needle: q = q.filter(Q(name__icontains=needle) | Q(code__icontains=needle))
            return Response({'results': [{'id': c.pk, 'name': c.name, 'code': c.code} for c in q.order_by('name')[:30]]})
        cls = REF_MODELS.get(kind)
        if not cls: return Response({'detail': 'Unknown catalogue'}, status=404)
        q = cls.objects.filter(is_active=True)
        needle = request.query_params.get('search', '').strip()
        if request.query_params.get('id'):
            q = q.filter(pk=request.query_params['id'])
        elif needle: q = q.filter(name__icontains=needle)
        country = request.query_params.get('country_id')
        if country and kind in ('universities', 'employers'):
            q = q.filter(country_id=country)
        return Response({'results': [describe(obj) for obj in q.order_by('name', 'pk')[:30]]})

    def post(self, request, kind):
        cls = REF_MODELS.get(kind)
        if not cls: return Response({'detail': 'Unknown catalogue'}, status=404)
        name = ' '.join(str(request.data.get('name') or '').split())
        if not name or len(name) > 200: return Response({'name': 'Supply a valid name (max 200 characters).'}, status=400)
        allowed = {'name'}
        if kind in ('universities', 'employers'):
            allowed |= {'country', 'city', 'district', 'address', 'website'}
        if kind == 'employers': allowed.add('industry')
        if kind == 'education-levels': allowed.add('rank')
        if kind == 'qualifications': allowed.add('abbreviation')
        if kind == 'programs': allowed.add('category')
        values = {k: request.data[k] for k in allowed if k in request.data and k != 'name'}
        values['name'] = name
        if kind in ('universities', 'employers'):
            country_id = request.data.get('country_id') or request.data.get('country')
            if not Country.objects.filter(pk=country_id, active=True).exists():
                return Response({'country_id': 'Select a valid country.'}, status=400)
            values.pop('country', None)
            values['country_id'] = country_id
        normalized_name = normalized(name)
        matching = cls.objects.filter(normalized_name=normalized_name)
        if kind in ('universities', 'employers'):
            matching = matching.filter(country_id=values['country_id'])
        existing = matching.first()
        if existing: return Response({**describe(existing), 'existing': True})
        try:
            with transaction.atomic():
                obj = cls.objects.create(**values)
        except Exception as exc:
            # Validation exceptions are surfaced as user-friendly 400 responses.
            return invalid(exc)
        return Response({**describe(obj), 'existing': False}, status=201)


def require_ref(cls, pk, label, optional=False):
    if pk in (None, '') and optional: return None
    try: return cls.objects.get(pk=pk, is_active=True)
    except (cls.DoesNotExist, ValueError, TypeError):
        raise ValueError(f'Invalid {label}.')


def profile_for(user_id):
    return StudentProfile.objects.select_related('user').filter(user_id=user_id, status='graduated').first()


def education_row(row):
    try: ref = row.normalized_reference
    except EducationReference.DoesNotExist: ref = None
    return {
        'id': row.pk, 'institution': row.institution, 'education_level': row.education_level,
        'program': row.program, 'qualification': row.qualification, 'scholarship': row.scholarship,
        'start_date': row.start_date, 'end_date': row.end_date, 'status': row.status,
        'university_id': ref.university_id if ref else None,
        'education_level_id': ref.education_level_id if ref else None,
        'program_id': ref.program_id if ref else None,
        'qualification_id': ref.qualification_id if ref else None,
        'matched': bool(ref),
    }


def employment_row(row):
    try: ref = row.normalized_reference
    except EmploymentReference.DoesNotExist: ref = None
    return {
        'id': row.pk, 'employer': row.employer, 'job_title': row.job_title,
        'employment_type': row.employment_type, 'sector': row.sector,
        'location': row.location, 'start_date': row.start_date, 'end_date': row.end_date,
        'is_current': row.is_current,
        'employer_id': ref.employer_id if ref else None,
        'work_country_id': ref.work_country_id if ref else None,
        'work_city': ref.work_city if ref else '',
        'work_address': ref.work_address if ref else '',
        'matched': bool(ref),
    }


class AlumniPostSchoolHistory(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request, user_id):
        student = profile_for(user_id)
        if not student: return Response({'detail': 'Alumni profile not found.'}, status=404)
        return Response({
            'student': {'user_id': user_id, 'name': student.user.names},
            'education': [education_row(r) for r in student.further_education.all()],
            'employment': [employment_row(r) for r in student.employment_history.all()],
        })

    def post(self, request, user_id):
        student = profile_for(user_id)
        if not student: return Response({'detail': 'Alumni profile not found.'}, status=404)
        kind = request.data.get('kind')
        pk = request.data.get('id')
        try:
            with transaction.atomic():
                if kind == 'education':
                    university = require_ref(University, request.data.get('university_id'), 'university')
                    level = require_ref(EducationLevel, request.data.get('education_level_id'), 'education level')
                    program = require_ref(StudyProgram, request.data.get('program_id'), 'program')
                    qualification = require_ref(Qualification, request.data.get('qualification_id'), 'qualification', True)
                    row = (AlumniEducation.objects.select_for_update().filter(pk=pk, student=student).first() if pk else AlumniEducation(student=student))
                    if row is None: return Response({'detail': 'Education record not found.'}, status=404)
                    row.institution = university.name
                    row.education_level = level.name
                    row.program = program.name
                    row.qualification = qualification.name if qualification else ''
                    for field in ('start_date', 'end_date', 'scholarship', 'status'):
                        if field in request.data: setattr(row, field, request.data[field] or ('' if field == 'scholarship' else None))
                    if not row.status: row.status = 'enrolled'
                    row.save()
                    EducationReference.objects.update_or_create(history=row, defaults={
                        'university': university, 'education_level': level,
                        'program': program, 'qualification': qualification,
                    })
                    return Response(education_row(row), status=200 if pk else 201)
                if kind == 'employment':
                    employer = require_ref(Employer, request.data.get('employer_id'), 'employer', True)
                    work_country = None
                    if request.data.get('work_country_id'):
                        work_country = Country.objects.filter(pk=request.data['work_country_id'], active=True).first()
                        if not work_country: raise ValueError('Invalid work country.')
                    employment_type = request.data.get('employment_type') or 'employed'
                    if employment_type in ('employed', 'internship') and not employer:
                        raise ValueError('Employer is required for employment or internship.')
                    row = (AlumniEmployment.objects.select_for_update().filter(pk=pk, student=student).first() if pk else AlumniEmployment(student=student))
                    if row is None: return Response({'detail': 'Employment record not found.'}, status=404)
                    is_current = request.data.get('is_current', row.is_current)
                    if isinstance(is_current, str): is_current = is_current.lower() in ('true', '1', 'yes')
                    if is_current:
                        # Preserve history; close previous current flags without deleting records.
                        AlumniEmployment.objects.filter(student=student, is_current=True).exclude(pk=row.pk).update(is_current=False)
                    row.employer = employer.name if employer else ''
                    row.employment_type = employment_type
                    row.is_current = bool(is_current)
                    for field in ('job_title', 'sector', 'start_date', 'end_date'):
                        if field in request.data: setattr(row, field, request.data[field] or (None if field.endswith('_date') else ''))
                    if row.is_current: row.end_date = None
                    work_city = str(request.data.get('work_city') or '').strip()
                    work_address = str(request.data.get('work_address') or '').strip()
                    row.location = ', '.join(s for s in [work_city, work_country.name if work_country else ''] if s) or (employer.city if employer else '')
                    row.save()
                    EmploymentReference.objects.update_or_create(history=row, defaults={
                        'employer': employer, 'work_country': work_country,
                        'work_city': work_city, 'work_address': work_address,
                    })
                    return Response(employment_row(row), status=200 if pk else 201)
                return Response({'kind': 'Use education or employment.'}, status=400)
        except Exception as exc:
            return invalid(exc)
