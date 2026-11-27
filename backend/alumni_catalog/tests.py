from django.test import TestCase
from .models import CatalogTerm,canonical,Country
class CatalogModelsTests(TestCase):
    def test_normalization(self):
        self.assertEqual(canonical('  RWANDA  '),'rwanda')
        self.assertEqual(canonical('University   of Rwanda'),'university of rwanda')
    def test_case_insensitive_uniqueness(self):
        CatalogTerm.objects.create(kind='field',name='Computer Science')
        with self.assertRaises(Exception):
            CatalogTerm.objects.create(kind='field',name='computer science')
    def test_country_code_normalized(self):
        self.assertEqual(Country.objects.create(code='rw',name='Rwanda').code,'RW')
