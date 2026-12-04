from rest_framework.exceptions import ValidationError

ASSESSMENT_TYPES = frozenset(('quiz', 'test', 'end_of_unit_test', 'assessment', 'homework', 'assignment', 'midterm', 'project', 'exam', 'practical', 'presentation', 'other'))

def validate_assessment_type(kind, title, previous=None):
    if kind != 'assessment':
        return
    if title in ASSESSMENT_TYPES:
        return
    # Keep unchanged, nonblank historical types editable without introducing new ones.
    if previous is not None and previous.kind == 'assessment' and title and title == previous.title:
        return
    raise ValidationError({'title': 'Select a valid assessment type.'})
