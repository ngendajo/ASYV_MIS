from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from .models import User

class PhaseOneTests(TestCase):
    def setUp(self):
        self.admin=User.objects.create_superuser('admin@asyv.test','Administrator','ADMIN001','VeryStrongPassword123!')
        self.person=User.objects.create_user('sample@asyv.test','Sample Person','ASYV001')
        self.client=APIClient()
    def test_administrator_can_create_and_search(self):
        self.client.force_authenticate(self.admin)
        response=self.client.post('/api/users/',{'email':'another@asyv.test','reg_number':'ASYV002','names':'Another Example','life_status':'alive'},format='json')
        self.assertEqual(response.status_code,201)
        result=self.client.get('/api/users/?search=Another')
        self.assertEqual(result.data['count'],1)
    def test_regular_person_cannot_list_everyone(self):
        self.client.force_authenticate(self.person)
        self.assertEqual(self.client.get('/api/users/').status_code,403)
        self.assertEqual(self.client.get('/api/auth/me/').status_code,200)
    def test_no_future_birthday(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post('/api/users/',{'email':'future@asyv.test','reg_number':'A003','names':'Future Birth','birth_day':'2999-01-01'},format='json').status_code,400)
    def test_person_cannot_change_own_id(self):
        self.client.force_authenticate(self.person)
        self.assertEqual(self.client.patch('/api/auth/me/',{'reg_number':'NEW'},format='json').status_code,400)
    def test_password_is_hashed(self):
        self.assertFalse(self.admin.password=='VeryStrongPassword123!')
    def test_cannot_delete_self(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f'/api/users/{self.admin.id}/').status_code,400)

    def test_email_login(self):
        response=self.client.post('/api/auth/login/',{'email':'admin@asyv.test','password':'VeryStrongPassword123!'},format='json')
        self.assertEqual(response.status_code,200)
        self.assertIn('token',response.data)
    def test_reg_number_not_used_for_login(self):
        response=self.client.post('/api/auth/login/',{'email':'ADMIN001','password':'VeryStrongPassword123!'},format='json')
        self.assertEqual(response.status_code,400)
    def test_unconfigured_google_login_is_rejected(self):
        response=self.client.post('/api/auth/google/',{'credential':'fake'},format='json')
        self.assertEqual(response.status_code,503)

from unittest.mock import patch
from django.test import override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
import io

class GoogleAndPhotoTests(TestCase):
    def setUp(self):
        self.admin=User.objects.create_superuser('admin@asyv.test','Admin','A001','VeryStrongPassword123!')
        self.member=User.objects.create_user('member@asyv.test','Member','M001')
        self.client=APIClient()
    @patch.dict('os.environ',{'GOOGLE_CLIENT_ID':'example-client-id'})
    @patch('users.views.id_token.verify_oauth2_token')
    def test_verified_google_user_can_sign_in(self,verify):
        verify.return_value={'iss':'https://accounts.google.com','sub':'subject-one','email':'member@asyv.test','email_verified':True}
        response=self.client.post('/api/auth/google/',{'credential':'example-token'},format='json')
        self.assertEqual(response.status_code,200)
        self.member.refresh_from_db()
        self.assertEqual(self.member.google_sub,'subject-one')
    @patch.dict('os.environ',{'GOOGLE_CLIENT_ID':'example-client-id'})
    @patch('users.views.id_token.verify_oauth2_token')
    def test_unregistered_google_user_is_not_provisioned(self,verify):
        verify.return_value={'iss':'accounts.google.com','sub':'subject-other','email':'unknown@asyv.test','email_verified':True}
        response=self.client.post('/api/auth/google/',{'credential':'example-token'},format='json')
        self.assertEqual(response.status_code,403)
        self.assertEqual(User.objects.count(),2)
    @patch.dict('os.environ',{'GOOGLE_CLIENT_ID':'example-client-id'})
    @patch('users.views.id_token.verify_oauth2_token')
    def test_unverified_google_email_rejected(self,verify):
        verify.return_value={'iss':'accounts.google.com','sub':'sub','email':'member@asyv.test','email_verified':False}
        response=self.client.post('/api/auth/google/',{'credential':'example-token'},format='json')
        self.assertEqual(response.status_code,400)
    def test_photo_can_be_uploaded(self):
        self.client.force_authenticate(self.admin)
        buf=io.BytesIO()
        Image.new('RGB',(20,20),'white').save(buf,format='PNG')
        img=SimpleUploadedFile('portrait.png',buf.getvalue(),content_type='image/png')
        response=self.client.patch(f'/api/users/{self.member.pk}/',{'profile_photo':img},format='multipart')
        self.assertEqual(response.status_code,200,response.data)
        self.assertIn('profiles/',response.data['profile_photo'])
