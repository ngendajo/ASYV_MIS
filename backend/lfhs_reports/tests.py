from datetime import date
from django.test import SimpleTestCase
from .models import WeeklyCRCReport

class CRCWeekTests(SimpleTestCase):
    def test_sunday_belongs_to_previous_monday(self):
        r=WeeklyCRCReport(reference_date=date(2026,11,22))
        self.assertEqual(r.compute_week(),(date(2026,11,16),date(2026,11,22)))
    def test_monday_starts_week(self):
        r=WeeklyCRCReport(reference_date=date(2026,11,16))
        self.assertEqual(r.compute_week(),(date(2026,11,16),date(2026,11,22)))
