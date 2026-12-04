"""CRC-specific access to existing alumni history; no duplicate tables."""
from django.db import transaction
from django.core.exceptions import ValidationError
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from registry.models import StudentProfile, AlumniEducation, AlumniEmployment
from lfhs_reports.permissions import crc_staff

class EducationSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlumniEducation
        fields = ('id','institution','education_level','program','qualification','scholarship','start_date','end_date','status')

class EmploymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlumniEmployment
        fields = ('id','employer','job_title','employment_type','sector','location','start_date','end_date','is_current')

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def crc_history(request, student_id):
    if not crc_staff(request.user):
        return Response({'detail':'CRC access required.'},status=403)
    with transaction.atomic():
        student = StudentProfile.objects.select_for_update().filter(pk=student_id,status='graduated').first()
        if not student:
            return Response({'detail':'Alumnus not found.'},status=404)
        if request.method == 'GET':
            return Response({'education':EducationSerializer(student.further_education.all(),many=True).data,
                             'employment':EmploymentSerializer(student.employment_history.all(),many=True).data})
        if student.user.life_status == 'died':
            return Response({'detail':'Deceased alumni history is read-only.'},status=403)
        kind = request.data.get('kind')
        if kind not in ('education','employment'):
            return Response({'detail':'Invalid history type.'},status=400)
        cls, qs = (EducationSerializer,student.further_education) if kind=='education' else (EmploymentSerializer,student.employment_history)
        pk = request.data.get('id')
        try:
            instance = qs.filter(pk=pk).first() if pk else None
        except (ValueError, TypeError):
            return Response({'detail':'Invalid record ID.'},status=400)
        if pk and not instance:
            return Response({'detail':'History record not found for this alumnus.'},status=404)
        serializer = cls(instance,data=request.data,partial=bool(instance))
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                if kind=='employment' and serializer.validated_data.get('is_current',getattr(instance,'is_current',False)):
                    qs.filter(is_current=True).exclude(pk=pk).update(is_current=False)
                serializer.save(student=student)
        except ValidationError as exc:
            return Response(getattr(exc,'message_dict',{'detail':str(exc)}),status=400)
        return Response(serializer.data,status=200 if instance else 201)
