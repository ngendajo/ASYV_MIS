from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from .library_workflow import find_isbn, issue_checked, staff_bulk_issue
from .lookups import lookup
from .models import Author, Book, BookCopy, Category, Issue_Book


class CopyAvailabilityTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = get_user_model().objects.create_superuser(
            'library@example.org', 'Library', 'LIB1', None)
        author = Author.objects.create(author_name='Author')
        category = Category.objects.create(category_name='Novel')
        for title in ('A', 'B'):
            book = Book.objects.create(book_name=title, isbnumber=title,
                                       author=author, category=category)
            BookCopy.objects.create(book=book, library_number='1')
        self.book = book
        Issue_Book.objects.create(book=Book.objects.get(isbnumber='A'),
                                  borrower=self.user, library_number='1')

    def request(self, view, data, *args):
        if view in (lookup, find_isbn):
            request = self.factory.get('/', data)
        else:
            request = self.factory.post('/', data, format='json')
        force_authenticate(request, self.user)
        return view(request, *args)

    def assert_available(self, numbers):
        result = self.request(find_isbn, {'book_id': self.book.pk})
        self.assertEqual([c['library_number'] for c in result.data['available_copies']], numbers)
        result = self.request(lookup, {'book': self.book.pk, 'selected': '1'}, 'copies')
        self.assertEqual([c['id'] for c in result.data['results']], numbers)

    def test_only_same_book_and_number_are_blocked_until_return(self):
        BookCopy.objects.create(book=self.book, library_number='2')
        self.assert_available(['1', '2'])
        payload = dict(kind='staff', borrower_id=self.user.pk, book_id=self.book.pk,
                       library_number='1')
        self.assertEqual(self.request(issue_checked, payload).status_code, 201)
        self.assert_available(['2'])
        self.assertEqual(self.request(issue_checked, payload).status_code, 400)
        Issue_Book.objects.filter(book=self.book).update(actual_return_date=timezone.localdate())
        self.assert_available(['1', '2'])

    def test_bulk_checkout_ignores_other_books_with_same_number(self):
        response = self.request(staff_bulk_issue, {
            'borrower_id': self.user.pk, 'items': [{'isbn': 'B', 'quantity': 1}]})
        self.assertEqual(response.status_code, 201, response.data)
        self.assert_available([])
