from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from .models import User

class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True,required=False,style={'input_type':'password'})
    profile_photo = serializers.ImageField(required=False, allow_null=True)
    class Meta:
        model = User
        fields = ('id','email','reg_number','names','gender','life_status','marital_status',
                  'birth_day','place_of_birth','residence','profile_photo',
                  'is_active','date_joined','password')
        read_only_fields = ('id','date_joined')
    def validate_email(self,value):
        return value.strip().lower()
    def validate_names(self,value):
        if not value.strip(): raise serializers.ValidationError('Names are required.')
        return value.strip()
    def validate_reg_number(self,value):
        if not value.strip(): raise serializers.ValidationError('Registration number is required.')
        return value.strip()
    def validate_birth_day(self,value):
        if value and value>timezone.localdate():raise serializers.ValidationError('Birth date cannot be in the future.')
        return value
    def validate_profile_photo(self,value):
        if value is not None and value.size > 2 * 1024 * 1024:
            raise serializers.ValidationError('Photo must be 2 MB or smaller.')
        return value
    def validate_password(self,value):
        validate_password(value,self.instance)
        return value
    def create(self,validated_data):
        password=validated_data.pop('password',None)
        return User.objects.create_user(password=password,**validated_data)
    def update(self,instance,validated_data):
        password=validated_data.pop('password',None)
        for key,value in validated_data.items():setattr(instance,key,value)
        if password: instance.set_password(password)
        instance.save()
        if password:
            from rest_framework.authtoken.models import Token
            Token.objects.filter(user=instance).delete()
        return instance

class LoginSerializer(serializers.Serializer):
    email=serializers.EmailField()
    password=serializers.CharField(style={'input_type':'password'})

class GoogleLoginSerializer(serializers.Serializer):
    credential=serializers.CharField()
