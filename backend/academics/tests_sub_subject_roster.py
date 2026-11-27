"""Focused regression tests for parent-vs-sub-subject assignment policy."""
from django.test import SimpleTestCase

class SubSubjectRosterContractTests(SimpleTestCase):
    def test_roster_is_registered(self):
        from django.urls import resolve
        match=resolve('/api/academics/sub-subjects/class-roster/')
        self.assertEqual(match.url_name, None)
