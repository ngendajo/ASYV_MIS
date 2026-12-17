from rest_framework import serializers
from . import models as m

class UserDisplay(serializers.RelatedField):
    def to_representation(self,value):
        return {'id':value.pk,'name':value.get_full_name() or str(value),'email':getattr(value,'email','')}

class AuthorSerializer(serializers.ModelSerializer):
    class Meta: model=m.Author; fields='__all__'
class CategorySerializer(serializers.ModelSerializer):
    class Meta: model=m.Category; fields='__all__'
class BookSerializer(serializers.ModelSerializer):
    author_name=serializers.CharField(source='author.author_name',read_only=True)
    category_name=serializers.CharField(source='category.category_name',read_only=True)
    available=serializers.SerializerMethodField()
    class Meta: model=m.Book; fields='__all__'
    def get_available(self,obj):
        active=obj.copies.filter(is_active=True).count()
        occupied=m.Issue_Book.objects.filter(book=obj,actual_return_date__isnull=True,library_number__in=obj.copies.filter(is_active=True).values('library_number')).count()
        return max(0,active-occupied)
class CopySerializer(serializers.ModelSerializer):
    book_name=serializers.CharField(source='book.book_name',read_only=True)
    class Meta: model=m.BookCopy; fields='__all__'
class IssueSerializer(serializers.ModelSerializer):
    def to_representation(self, instance):
        from datetime import timedelta
        data=super().to_representation(instance)
        data['returndate']=(instance.issuedate+timedelta(days=30)).isoformat()
        return data

    book_name=serializers.CharField(source='book.book_name',read_only=True)
    isbnumber=serializers.CharField(source='book.isbnumber',read_only=True)
    borrower_name=serializers.SerializerMethodField()
    student_details = serializers.SerializerMethodField()

    def get_student_details(self, obj):
        if obj.actual_return_date is not None:
            return None
        profile = getattr(obj.borrower, 'student_profile', None)
        if not profile or profile.status != 'ongoing':
            return None
        family = profile.family
        placements = getattr(profile, 'current_placements', [])
        return {
            'family': family.name if family else '',
            'grade': family.grade.name if family and family.grade_id else '',
            'class_name': placements[0].academic_class.name if placements else '',
        }
    class Meta: model=m.Issue_Book; fields='__all__'; read_only_fields=['issued_by','returned_by','actual_return_date']
    def get_borrower_name(self,obj): return obj.borrower.get_full_name() or str(obj.borrower)
    def validate(self,data):
        instance=self.instance
        n=data.get('library_number',getattr(instance,'library_number',None))
        book=data.get('book',getattr(instance,'book',None))
        if n and book and not m.BookCopy.objects.filter(library_number=n,book=book,is_active=True).exists():
            raise serializers.ValidationError({'library_number':'Book copy is not registered for selected title.'})
        return data
class DepartmentSerializer(serializers.ModelSerializer):
    class Meta: model=m.LFHSSubDepartment; fields='__all__'
class MemberSerializer(serializers.ModelSerializer):
    teacher_name = serializers.SerializerMethodField()
    department_name = serializers.CharField(
        source="department.name",
        read_only=True
    )

    class Meta:
        model = m.LFHSDepartmentMember
        fields = "__all__"

    def get_teacher_name(self, obj):
        return getattr(obj.teacher, "names", None) or obj.teacher.get_full_name() or str(obj.teacher)


class LeaderSerializer(serializers.ModelSerializer):
    teacher_name = serializers.SerializerMethodField()
    department_name = serializers.CharField(
        source="department.name",
        read_only=True
    )

    class Meta:
        model = m.LFHSDepartmentLeader
        fields = "__all__"

    def get_teacher_name(self, obj):
        return getattr(obj.teacher, "names", None) or obj.teacher.get_full_name() or str(obj.teacher)
class HomeroomSerializer(serializers.ModelSerializer):
    class_name=serializers.CharField(source='academic_class.name', read_only=True)
    academic_year_name=serializers.CharField(source='academic_class.academic_year.name', read_only=True)
    academic_year=serializers.IntegerField(source='academic_class.academic_year_id', read_only=True)
    def validate(self, attrs):
        obj=self.instance
        cls=attrs.get('academic_class', getattr(obj,'academic_class',None))
        start=attrs.get('start_date',getattr(obj,'start_date',None))
        end=attrs.get('end_date',getattr(obj,'end_date',None))
        if cls and start and not cls.academic_year.start_date <= start <= cls.academic_year.end_date:
            raise serializers.ValidationError({'start_date':'Start date must be inside the class academic year.'})
        if end and (end<start or (cls and end>cls.academic_year.end_date)):
            raise serializers.ValidationError({'end_date':'End date must follow start date and be within the academic year.'})
        return attrs
    teacher_name=serializers.SerializerMethodField()
    class Meta: model=m.HomeroomAssignment; fields='__all__'
    def get_teacher_name(self,obj):return obj.teacher.get_full_name() or str(obj.teacher)
class TeacherReportItemSerializer(serializers.ModelSerializer):
    # ASYV_MULTICLASS_ASSESSMENTS_V1
    assessment_class_subjects = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    assessment_class_labels = serializers.SerializerMethodField()

    def get_assessment_class_labels(self, obj):
        if obj.kind != 'assessment':
            return []
        rows = list(obj.assessment_class_subjects.all())
        if obj.class_subject_id and all(cs.pk != obj.class_subject_id for cs in rows):
            rows.append(obj.class_subject)
        return sorted([dict(id=cs.pk, label=f'{cs.academic_class.name} · {cs.subject.name}') for cs in rows], key=lambda r: (r['label'], r['id']))
    # ASYV_REPORT_SUBSUBJECT_V1
    class_sub_subject = serializers.PrimaryKeyRelatedField(read_only=True)
    # ASYV_REPORT_DISPLAY_CONTEXT_V1
    display_class = serializers.SerializerMethodField()
    display_subject = serializers.SerializerMethodField()
    display_sub_subject = serializers.SerializerMethodField()

    def get_display_class(self, obj):
        hc = getattr(obj, 'homeroom_class', None)
        cs = getattr(obj, 'class_subject', None)
        sub = getattr(obj, 'class_sub_subject', None)
        cs = cs or getattr(sub, 'class_subject', None)
        cls = hc or getattr(cs, 'academic_class', None)
        return str(cls.name) if cls else ''

    def get_display_subject(self, obj):
        cs = getattr(obj, 'class_subject', None) or getattr(getattr(obj, 'class_sub_subject', None), 'class_subject', None)
        return str(cs.subject.name) if cs else ''

    def get_display_sub_subject(self, obj):
        sub = getattr(obj, 'class_sub_subject', None)
        return str(sub.sub_subject.name) if sub else ''

    homeroom_class_name=serializers.CharField(source='homeroom_class.name',read_only=True,default='')
    def validate(self, attrs):
        # ASYV_ASSESSMENT_VALIDATION_V1
        from .assessment_types import validate_assessment_type
        validate_assessment_type(attrs.get('kind', getattr(self.instance, 'kind', '')), attrs.get('title', getattr(self.instance, 'title', '')), self.instance)
        if self.instance and self.instance.assessment_class_subjects.exists():
            if attrs.get('kind', self.instance.kind) != 'assessment' or getattr(attrs.get('class_subject', self.instance.class_subject), 'pk', None) != self.instance.class_subject_id:
                raise serializers.ValidationError('Change assessment classes through the teaching workspace.')
        existing_sub = getattr(self.instance, 'class_sub_subject', None)
        if existing_sub:
            proposed_cs = attrs.get('class_subject', self.instance.class_subject)
            if getattr(proposed_cs, 'pk', None) != existing_sub.class_subject_id or attrs.get('kind', self.instance.kind) == 'homeroom':
                raise serializers.ValidationError('Change the sub-subject through the teaching workspace.')
        from django.db.models import Q
        from django.utils import timezone
        obj=self.instance
        kind=attrs.get('kind',getattr(obj,'kind',None))
        report=attrs.get('report',getattr(obj,'report',None))
        cls=attrs.get('homeroom_class',getattr(obj,'homeroom_class',None))
        if kind=='homeroom':
            if not cls or not report or cls.academic_year_id!=report.academic_year_id:
                raise serializers.ValidationError('Choose an appointed homeroom class for the report academic year.')
            user=self.context['request'].user
            if report.teacher_id!=user.pk:
                raise serializers.ValidationError('Only the appointed report author can record a homeroom meeting.')
            if not m.HomeroomAssignment.objects.filter(teacher=user,academic_class=cls,start_date__lte=min(report.week_end,timezone.localdate())).filter(Q(end_date__isnull=True)|Q(end_date__gte=report.week_start)).exists():
                raise serializers.ValidationError('No homeroom appointment for this reporting week.')
            attrs['class_subject']=None
        else:
            attrs['homeroom_class']=None
        return attrs
    class Meta: model=m.TeacherReportItem; fields='__all__'
class TeacherReportSerializer(serializers.ModelSerializer):
    project_updates=serializers.SerializerMethodField()
    def get_project_updates(self,obj):
        from .project_weekly_data import project_update_data
        return [project_update_data(r) for r in obj.project_updates.select_related('project_list','weekly_report__teacher')]
    items=TeacherReportItemSerializer(many=True,read_only=True)
    teacher_name=serializers.SerializerMethodField()
    class Meta: model=m.WeeklyTeacherReport; fields='__all__'; read_only_fields=['teacher','submitted_at']
    def get_teacher_name(self,obj):return obj.teacher.get_full_name() or str(obj.teacher)
class HoDReportSerializer(serializers.ModelSerializer):
    class Meta: model=m.WeeklyHoDReport; fields='__all__'; read_only_fields=['submitted_by']
class ProgramReportSerializer(serializers.ModelSerializer):
    class Meta: model=m.ProgramWeeklyReport; fields='__all__'; read_only_fields=['submitted_by']
class ProgramAbsenceSerializer(serializers.ModelSerializer):
    class Meta: model=m.ProgramWeeklyAbsence; fields='__all__'
class CRCItemSerializer(serializers.ModelSerializer):
    class Meta: model=m.WeeklyCRCItem; fields=['id','report','section','description','order','is_deleted','created_at','updated_at']; read_only_fields=['report','is_deleted','created_at','updated_at']
class CRCReportSerializer(serializers.ModelSerializer):
    items=serializers.SerializerMethodField()
    created_by_name=serializers.SerializerMethodField()
    class Meta: model=m.WeeklyCRCReport; fields=['id','reference_date','week_start','week_end','created_by','created_by_name','created_at','updated_at','items']; read_only_fields=['week_start','week_end','created_by','created_at','updated_at']
    def get_items(self,obj):return CRCItemSerializer(obj.items.filter(is_deleted=False),many=True).data
    def get_created_by_name(self,obj):return (obj.created_by.get_full_name() or str(obj.created_by)) if obj.created_by else ''
