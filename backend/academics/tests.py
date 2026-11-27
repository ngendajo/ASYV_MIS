from datetime import date
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.core.exceptions import ValidationError
from registry.models import AcademicYear, Level, Combination, Grade
from .models import LevelCombination, AcademicClass, Subject, Curriculum, CurriculumUnit, CurriculumTopic, ClassSubject
from .api import subject_coverage

class AcademicsCoreTests(TestCase):
    def setUp(self):
        self.year = AcademicYear.objects.create(name='2031-2032',start_date=date(2031,9,1),end_date=date(2032,6,30))
        self.level = Level.objects.create(name='S4')
        self.combination = Combination.objects.create(name='MPC')
        self.link = LevelCombination.objects.create(level=self.level,combination=self.combination)
        self.aclass = AcademicClass.objects.create(academic_year=self.year,level_combination=self.link)
        self.subject = Subject.objects.create(name='Physics',code='PHY')
        self.curr = Curriculum.objects.create(subject=self.subject,level=self.level,version='2031',title='Physics 2031')
        self.unit = CurriculumUnit.objects.create(curriculum=self.curr,number=1,title='Motion')
        self.topic = CurriculumTopic.objects.create(unit=self.unit,number=1,title='Speed')
        self.cs = ClassSubject.objects.create(academic_class=self.aclass,subject=self.subject,curriculum=self.curr)

    def test_no_duplicate_class(self):
        with self.assertRaises(ValidationError):
            AcademicClass.objects.create(academic_year=self.year,level_combination=self.link)

    def test_coverage_starts_at_zero(self):
        result=subject_coverage(self.cs)
        self.assertEqual(result['total'],1)
        self.assertEqual(result['completed'],0)
        self.assertEqual(result['percent'],0)

    def test_curriculum_mismatch_rejected(self):
        other=Subject.objects.create(name='Biology',code='BIO')
        with self.assertRaises(ValidationError):
            ClassSubject.objects.create(academic_class=self.aclass,subject=other,curriculum=self.curr)
