import os
from django.contrib.auth import authenticate
from django.db import transaction, IntegrityError
from django.db.models import Q
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from rest_framework import generics,permissions,status,parsers
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import AnonRateThrottle
from .models import User
from .serializers import UserSerializer,LoginSerializer,GoogleLoginSerializer

class LoginThrottle(AnonRateThrottle):
    scope='login'

class IsSystemAdministrator(permissions.BasePermission):
    message='Administrator access is required.'
    def has_permission(self,request,view):
        return bool(request.user and request.user.is_authenticated and request.user.is_superuser)

def directory_flags(user):
    # Import lazily: staff assignments live in the registry app.
    from registry.position_dashboards import has_program_oversight
    return {'can_view_directory': has_program_oversight(user),
            'can_manage_people': bool(user.is_superuser)}

def login_response(user):
    token,_=Token.objects.get_or_create(user=user)
    return Response({'token':token.key,'user':UserSerializer(user).data,'is_administrator':user.is_superuser, **directory_flags(user)})

class LoginView(APIView):
    permission_classes=[permissions.AllowAny]
    authentication_classes=[]
    throttle_classes=[LoginThrottle]
    def post(self,request):
        serializer=LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cred=serializer.validated_data
        user=authenticate(request,username=cred['email'].lower(),password=cred['password'])
        if user is None or not user.is_active:
            return Response({'detail':'Invalid email or password.'},status=400)
        return login_response(user)

class GoogleLoginView(APIView):
    permission_classes=[permissions.AllowAny]
    authentication_classes=[]
    throttle_classes=[LoginThrottle]
    def post(self,request):
        serializer=GoogleLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        client_id=os.getenv('GOOGLE_CLIENT_ID','').strip()
        if not client_id:return Response({'detail':'Google sign-in is not configured.'},status=503)
        try:
            claims=id_token.verify_oauth2_token(serializer.validated_data['credential'],google_requests.Request(),client_id)
            if claims.get('iss') not in ('accounts.google.com','https://accounts.google.com'):
                raise ValueError('Invalid issuer')
            if claims.get('email_verified') is not True or not claims.get('email') or not claims.get('sub'):
                raise ValueError('Email is not verified')
        except (ValueError,Exception):
            return Response({'detail':'Google sign-in could not be verified.'},status=400)
        email=claims['email'].strip().lower()
        sub=claims['sub']
        # No automatic account creation. Only previously registered ASYV users may sign in.
        try:
            with transaction.atomic():
                existing=User.objects.select_for_update().filter(google_sub=sub).first()
                if existing and existing.email.lower()!=email:
                    return Response({'detail':'Google account does not match the registered email.'},status=403)
                user=existing or User.objects.select_for_update().filter(email__iexact=email).first()
                if not user or not user.is_active:
                    return Response({'detail':'This email is not registered as an active ASYV MIS user.'},status=403)
                if user.google_sub and user.google_sub!=sub:
                    return Response({'detail':'This ASYV account is linked to a different Google account.'},status=403)
                if not user.google_sub:
                    user.google_sub=sub
                    user.save(update_fields=['google_sub'])
        except IntegrityError:
            return Response({'detail':'Google account is already linked elsewhere.'},status=409)
        return login_response(user)

class LogoutView(APIView):
    def post(self,request):
        if request.auth: request.auth.delete()
        return Response(status=204)

class MeView(APIView):
    def get(self,request):return Response({'user':UserSerializer(request.user,context={'request':request}).data,'is_administrator':request.user.is_superuser, **directory_flags(request.user)})
    def patch(self,request):
        allowed=('names','gender','marital_status','birth_day','place_of_birth','residence','profile_photo')
        if set(request.data)-set(allowed):return Response({'detail':'One or more fields cannot be changed here.'},status=400)
        serializer=UserSerializer(request.user,data=request.data,partial=True,context={'request':request})
        serializer.is_valid(raise_exception=True);serializer.save()
        return Response(serializer.data)

class UserListCreateView(generics.ListCreateAPIView):
    serializer_class=UserSerializer
    permission_classes=[IsSystemAdministrator]
    parser_classes=[parsers.JSONParser,parsers.MultiPartParser,parsers.FormParser]
    def get_queryset(self):
        qs=User.objects.all()
        search=self.request.query_params.get('search','').strip()
        if search:qs=qs.filter(Q(names__icontains=search)|Q(email__icontains=search)|Q(reg_number__icontains=search)|Q(residence__icontains=search))
        life=self.request.query_params.get('life_status','').strip()
        if life:qs=qs.filter(life_status=life)
        return qs.order_by('names','id')

class UserDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset=User.objects.all()
    serializer_class=UserSerializer
    permission_classes=[IsSystemAdministrator]
    parser_classes=[parsers.JSONParser,parsers.MultiPartParser,parsers.FormParser]
    def perform_destroy(self,instance):
        from rest_framework.exceptions import ValidationError
        if instance.pk==self.request.user.pk:raise ValidationError({'detail':'You cannot delete your own administrator account.'})
        if instance.is_superuser and User.objects.filter(is_superuser=True,is_active=True).count()<=1:
            raise ValidationError({'detail':'Cannot delete the last active administrator.'})
        instance.delete()
