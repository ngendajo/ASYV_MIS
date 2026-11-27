"""Admin-only user activation, bulk activation and password reset.
Additive endpoints; no schema changes, no password disclosure in logs.
"""
import secrets
import string
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from users.views import IsSystemAdministrator

User = get_user_model()

def user_row(u):
    return {'id':u.pk,'names':u.names,'reg_number':u.reg_number,'email':u.email,
            'is_active':u.is_active,'is_staff':u.is_staff,'is_superuser':u.is_superuser,
            'must_change_password':bool(getattr(u,'must_change_password',False))}

class AccountList(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self, request):
        try: page=max(1,int(request.query_params.get('page',1)))
        except (ValueError,TypeError): page=1
        q=request.query_params.get('search','').strip()[:120]
        scope=request.query_params.get('status','all')
        qs=User.objects.all().order_by('names','pk')
        if q:qs=qs.filter(Q(names__icontains=q)|Q(reg_number__icontains=q)|Q(email__icontains=q))
        if scope=='active':qs=qs.filter(is_active=True)
        if scope=='inactive':qs=qs.filter(is_active=False)
        count=qs.count()
        return Response({'count':count,'page':page,'results':[user_row(u) for u in qs[(page-1)*30:page*30]]})

class SetActive(APIView):
    permission_classes=[IsSystemAdministrator]
    def post(self, request):
        try: uid=int(request.data.get('user_id'))
        except (TypeError,ValueError):return Response({'detail':'Valid user_id required'},status=400)
        active=request.data.get('is_active')
        if type(active) is not bool:return Response({'detail':'is_active must be a boolean'},status=400)
        with transaction.atomic():
            u=User.objects.select_for_update().filter(pk=uid).first()
            if not u:return Response({'detail':'Account not found'},status=404)
            if u.is_superuser or u.pk==request.user.pk:return Response({'detail':'Cannot modify your own or a superuser account here'},status=403)
            u.is_active=active;u.save(update_fields=['is_active'])
        return Response({'updated':1,'user':user_row(u)})

class BulkActivate(APIView):
    permission_classes=[IsSystemAdministrator]
    def post(self, request):
        ids=request.data.get('user_ids',[])
        if not isinstance(ids,list) or not ids or len(ids)>250 or any(type(x) is not int or x<=0 for x in ids) or len(set(ids))!=len(ids):
            return Response({'detail':'Select 1 to 250 distinct valid user IDs'},status=400)
        active=request.data.get('is_active')
        if type(active) is not bool:return Response({'detail':'is_active must be boolean'},status=400)
        with transaction.atomic():
            qs=User.objects.select_for_update().filter(pk__in=ids)
            if qs.count()!=len(ids):return Response({'detail':'One or more accounts do not exist'},status=400)
            if qs.filter(Q(is_superuser=True)|Q(pk=request.user.pk)).exists():return Response({'detail':'Selection contains protected administrator accounts'},status=403)
            count=qs.update(is_active=active)
        return Response({'updated':count})

def secure_password():
    alphabet=string.ascii_letters+string.digits+'!@#$%&*'
    # Each temporary password has strong mixed character groups.
    return ''.join(secrets.choice(part) for part in (string.ascii_uppercase,string.ascii_lowercase,string.digits,'!@#$%&*'))+''.join(secrets.choice(alphabet) for _ in range(18))

class ResetPassword(APIView):
    permission_classes=[IsSystemAdministrator]
    def post(self, request):
        try: uid=int(request.data.get('user_id'))
        except (TypeError,ValueError):return Response({'detail':'Valid user_id required'},status=400)
        with transaction.atomic():
            u=User.objects.select_for_update().filter(pk=uid).first()
            if not u:return Response({'detail':'Account not found'},status=404)
            if u.is_superuser or u.pk==request.user.pk:return Response({'detail':'Protected administrator account'},status=403)
            password=secure_password()
            u.set_password(password)
            fields=['password']
            if hasattr(u,'must_change_password'):
                u.must_change_password=True;fields.append('must_change_password')
            u.save(update_fields=fields)
            # Existing token invalidation protects previous sessions where TokenAuthentication is used.
            try:
                from rest_framework.authtoken.models import Token
                Token.objects.filter(user=u).delete()
            except ImportError:pass
        return Response({'detail':'Password reset. Copy the one-time temporary password now.', 'temporary_password':password})

class ChangeMyPassword(APIView):
    permission_classes=[IsAuthenticated]
    def post(self, request):
        old=request.data.get('old_password','');new=request.data.get('new_password','')
        if not request.user.check_password(old):return Response({'detail':'Current password is incorrect'},status=400)
        try:validate_password(new,request.user)
        except DjangoValidationError as e:return Response({'detail':' '.join(e.messages)},status=400)
        request.user.set_password(new)
        fields=['password']
        if hasattr(request.user,'must_change_password'):
            request.user.must_change_password=False;fields.append('must_change_password')
        request.user.save(update_fields=fields)
        return Response({'detail':'Password changed successfully'})

class StudentChoices(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self,request):
        from registry.models import StudentProfile
        q=request.query_params.get('q','').strip()[:120]
        if not q:return Response({'results':[]})
        qs=StudentProfile.objects.select_related('user').filter(Q(user__names__icontains=q)|Q(user__reg_number__icontains=q)).order_by('user__names','pk')[:30]
        return Response({'results':[{'id':sp.pk,'label':f'{sp.user.names} ({sp.user.reg_number})'} for sp in qs]})

class ClassRoster(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self,request):
        from academics.models import ClassEnrollment
        try:
            class_id=int(request.query_params.get('class_id'))
            page=max(1,int(request.query_params.get('page',1)))
        except (TypeError,ValueError):return Response({'detail':'Valid class_id and page required'},status=400)
        qs=ClassEnrollment.objects.filter(academic_class_id=class_id).select_related('student__user').order_by('student__user__names','pk')
        count=qs.count()
        return Response({'count':count,'results':[{'id':e.pk,'student':e.student_id,
             'student_name':e.student.user.names,'reg_number':e.student.user.reg_number,
             'enrolled_on':e.enrolled_on,'exited_on':e.exited_on,'status':e.status}
             for e in qs[(page-1)*30:page*30]]})
