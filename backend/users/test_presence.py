from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import DailyVisitor, OnlinePresence, User


class PresenceTests(APITestCase):
    def test_statistics_scope_and_daily_counts(self):
        url = '/api/visits/statistics/?days=7'
        for _ in range(2):
            self.assertEqual(self.client.post('/api/visits/load/').status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 401)
        admin = self.account('admin', 'Other', admin=True)
        self.ping(admin)
        local = self.account('local')
        self.ping(local)
        self.ping(local)
        for age in (1, 7):
            DailyVisitor.objects.create(user=local.user, school_code='ASYV',
                                        day=timezone.localdate()-timedelta(days=age))
        self.assertEqual(self.client.get(url).status_code, 403)
        with patch('users.visits.directory_flags',return_value={'can_view_directory':True}):
            data = self.client.get(url+'&school=Other').data
            self.assertEqual((data['unique'],data['returning']), (1,1))
            self.assertEqual([d['visitors'] for d in data['days']], [0,0,0,0,0,1,1])
            self.assertNotIn('loads',data)
            self.assertNotIn('loads',data['days'][-1])
        self.ping(admin)
        data = self.client.get(url).data
        self.assertEqual((data['unique'],data['returning'],data['loads']), (2,1,2))
        self.assertEqual(self.client.get('/api/visits/statistics/?days=0').status_code, 400)

    def account(self, name, school='ASYV', admin=False):
        user = User.objects.create_user(name+'@example.org', name, name,
                                        school_code=school, is_superuser=admin)
        return Token.objects.create(user=user)

    def ping(self, token, **body):
        self.client.credentials(HTTP_AUTHORIZATION='Token '+token.key)
        return self.client.post('/api/auth/online/', body, format='json')

    def test_visibility(self):
        self.assertEqual(self.client.post('/api/auth/online/').status_code, 401)
        local = self.account('local')
        self.ping(self.account('remote','Other'))
        self.assertEqual(self.ping(local,school_code='Other').data, {'school':'ASYV','count':1})
        self.assertEqual(self.ping(local,details=True).status_code, 403)
        with patch('users.presence.directory_flags',return_value={'can_view_directory':True}):
            self.assertEqual(self.ping(local,details=True).data['users'],
                             [{'names':'local','school_code':'ASYV'}])
        result = self.ping(self.account('admin',admin=True),details=True)
        self.assertEqual(result.data['count'], 3)
        self.assertEqual({u['names'] for u in result.data['users']}, {'admin','local','remote'})

    def test_expiry_and_logout(self):
        first, second = self.account('first'), self.account('second')
        self.ping(first)
        self.assertEqual(self.ping(first).data['count'], 1)
        OnlinePresence.objects.update(last_seen=timezone.now()-timedelta(seconds=91))
        self.assertEqual(self.ping(second).data['count'], 1)
        self.assertEqual(self.ping(first).data['count'], 2)
        self.assertEqual(self.client.post('/api/auth/logout/').status_code, 204)
        self.assertEqual(self.ping(second).data['count'], 1)
