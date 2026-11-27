from datetime import date
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient
from users.models import User
from .models import (AcademicYear, Term, Grade, Family, StudentProfile,
                     Department, Position, StaffAssignment)

class RegistryUpdateTests(TestCase):
    def setUp(self):
        self.admin=User.objects.create_superuser('root@asyv.test','System Admin','SYS1','Strong-Administrator-Password!')
        self.year=AcademicYear.objects.create(name='2026-2027',start_date=date(2026,9,1),end_date=date(2027,7,31))
        self.term=Term.objects.create(academic_year=self.year,number=1,start_date=date(2026,9,1),end_date=date(2026,12,18))
        self.grade=Grade.objects.create(name='Ishami',start_academic_year=self.year)
        self.family=Family.objects.create(name='Family A',grade=self.grade)
        self.client=APIClient()
        self.client.force_authenticate(self.admin)
    def test_term_outside_year_rejected(self):
        term=Term(academic_year=self.year,number=2,start_date=date(2026,8,1),end_date=date(2026,8,15))
        with self.assertRaises(ValidationError):term.save()
    def test_year_cannot_shrink_around_existing_term(self):
        self.year.end_date=date(2026,11,30)
        with self.assertRaises(ValidationError):self.year.save()
    def test_staff_can_have_multiple_assignments(self):
        person=User.objects.create_user('coach@asyv.test','Coach Teacher','STA001','Safe-password-123!')
        d1=Department.objects.create(name='LFHS Academics')
        d2=Department.objects.create(name='Student Life')
        p1=Position.objects.create(name='Teacher')
        p2=Position.objects.create(name='Coach')
        StaffAssignment.objects.create(user=person,department=d1,position=p1)
        StaffAssignment.objects.create(user=person,department=d2,position=p2)
        res=self.client.get('/api/registry/directory/?category=staff&search=Coach')
        self.assertEqual(res.status_code,200)
        self.assertEqual(res.data['count'],1)
        self.assertEqual(len(res.data['results'][0]['staff_assignments']),2)
    def test_category_pagination_thirty(self):
        for i in range(35):
            User.objects.create_user(f'u{i}@asyv.test',f'Person {i}',f'P{i:03d}')
        res=self.client.get('/api/registry/directory/?category=all')
        self.assertEqual(res.status_code,200)
        self.assertEqual(len(res.data['results']),30)
    def test_registration_requires_first_password_change(self):
        res=self.client.post('/api/registry/people/',{'email':'new@asyv.test','names':'New Person','reg_number':'NEW1'},format='json')
        self.assertEqual(res.status_code,201,res.data)
        person=User.objects.get(email='new@asyv.test')
        self.assertTrue(person.must_change_password)
        self.assertTrue(person.check_password('Amahoro@1'))

class AlumniHistoryTests(TestCase):
    """All historical education and employment records remain visible, including search."""
    def setUp(self):
        self.admin = User.objects.create_superuser('alumni-admin@asyv.test', 'Admin', 'AL-ADMIN', 'Strong-Admin-Password!')
        yr = AcademicYear.objects.create(name='2025-2026', start_date=date(2025,9,1), end_date=date(2026,7,30))
        grade = Grade.objects.create(name='Intwali', start_academic_year=yr)
        family = Family.objects.create(name='Alumni Family', grade=grade)
        self.person = User.objects.create_user('graduate@asyv.test', 'Graduate Example', 'AL-001', 'Strong-Password-123!')
        self.student = StudentProfile.objects.create(user=self.person, family=family, status='graduated')
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_all_history_rows_appear_in_alumni_directory(self):
        from .models import AlumniEducation, AlumniEmployment
        AlumniEducation.objects.create(student=self.student, institution='University A', program='Mathematics', status='completed')
        AlumniEducation.objects.create(student=self.student, institution='University B', program='Engineering', status='enrolled')
        AlumniEmployment.objects.create(student=self.student, employer='Company A', job_title='Intern', employment_type='internship')
        AlumniEmployment.objects.create(student=self.student, employer='Company B', job_title='Engineer', employment_type='employed', is_current=True)
        response = self.client.get('/api/registry/directory/?category=alumni')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        item = response.data['results'][0]
        self.assertEqual(len(item['alumni']['education']), 2)
        self.assertEqual(len(item['alumni']['employment']), 2)
        self.assertEqual({r['institution'] for r in item['alumni']['education']}, {'University A', 'University B'})
        self.assertEqual({r['employer'] for r in item['alumni']['employment']}, {'Company A', 'Company B'})
        search = self.client.get('/api/registry/directory/?category=alumni&search=Company%20A')
        self.assertEqual(search.data['count'], 1)
