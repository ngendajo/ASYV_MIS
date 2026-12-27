from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.utils import timezone

class UserManager(BaseUserManager):
    def create_user(self,email,names,reg_number,password=None,**extra_fields):
        if not email: raise ValueError('Email is required')
        if not reg_number: raise ValueError('Registration number is required')
        if not names: raise ValueError('Names are required')
        user=self.model(email=self.normalize_email(email).strip().lower(),reg_number=reg_number.strip(),names=names.strip(),**extra_fields)
        if password: user.set_password(password)
        else: user.set_unusable_password()
        user.save(using=self._db)
        return user
    def create_superuser(self,email,names,reg_number,password,**extra_fields):
        extra_fields.setdefault('is_staff',True)
        extra_fields.setdefault('is_superuser',True)
        extra_fields.setdefault('is_active',True)
        if extra_fields.get('is_staff') is not True or extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_staff=True and is_superuser=True')
        return self.create_user(email,names,reg_number,password,**extra_fields)

class User(AbstractBaseUser,PermissionsMixin):
    class LifeStatus(models.TextChoices):
        ALIVE='alive','Alive'
        DIED='died','Died'
    class Gender(models.TextChoices):
        FEMALE='female','Female'
        MALE='male','Male'
        OTHER='other','Other'
        UNDISCLOSED='undisclosed','Prefer not to say'
    class MaritalStatus(models.TextChoices):
        SINGLE='single','Single'
        MARRIED='married','Married'
        DIVORCED='divorced','Divorced'
        WIDOWED='widowed','Widowed'
        SEPARATED='separated','Separated'
        OTHER='other','Other'
    email=models.EmailField(unique=True,max_length=254,db_index=True)
    google_sub=models.CharField(max_length=255,unique=True,null=True,blank=True,editable=False)
    profile_photo=models.ImageField(upload_to='profiles/%Y/%m/',null=True,blank=True)
    reg_number=models.CharField(max_length=50,unique=True,db_index=True)
    names=models.CharField(max_length=200)
    school_code=models.CharField(max_length=64, default='ASYV', db_index=True)
    national_id = models.CharField(max_length=40, unique=True, null=True, blank=True)
    phone_number = models.CharField(max_length=40, blank=True, default="")
    gender=models.CharField(max_length=20,choices=Gender.choices,blank=True)
    life_status=models.CharField(max_length=10,choices=LifeStatus.choices,default=LifeStatus.ALIVE)
    marital_status=models.CharField(max_length=20,choices=MaritalStatus.choices,blank=True)
    birth_day=models.DateField(null=True,blank=True)
    place_of_birth=models.CharField(max_length=255,blank=True)
    residence=models.CharField(max_length=255,blank=True)
    is_active=models.BooleanField(default=True)
    must_change_password=models.BooleanField(default=False)  # Force initial password change for newly registered accounts
    is_staff=models.BooleanField(default=False,help_text='Technical Django admin access, not a person category')
    date_joined=models.DateTimeField(default=timezone.now)
    updated_at=models.DateTimeField(auto_now=True)
    USERNAME_FIELD='email'
    REQUIRED_FIELDS=['names','reg_number']
    objects=UserManager()
    def __str__(self): return f'{self.names} ({self.reg_number})'
    def get_full_name(self): return self.names
    def get_short_name(self): return self.names.split(' ')[0]
    class Meta: ordering=['names','id']


class OnlinePresence(models.Model):
    token = models.OneToOneField('authtoken.Token', on_delete=models.CASCADE, primary_key=True)
    last_seen = models.DateTimeField(db_index=True)


class DailyVisitor(models.Model):
    day = models.DateField(db_index=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    school_code = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['day', 'user', 'school_code'],
                                               name='unique_daily_school_visitor')]


class SiteLoads(models.Model):
    day = models.DateField(primary_key=True)
    total = models.PositiveBigIntegerField(default=0)
