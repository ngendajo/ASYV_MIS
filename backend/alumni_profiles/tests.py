from django.test import SimpleTestCase
from .models import normalized

class NormalizeTests(SimpleTestCase):
    def test_case_and_whitespace_normalization(self):
        self.assertEqual(normalized('  University   of Rwanda '), normalized('university of rwanda'))
