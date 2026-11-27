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
    book_name=serializers.CharField(source='book.book_name',read_only=True)
    isbnumber=serializers.CharField(source='book.isbnumber',read_only=True)
    borrower_name=serializers.SerializerMethodField()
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
    teacher_name=serializers.SerializerMethodField()
    class Meta: model=m.HomeroomAssignment; fields='__all__'
    def get_teacher_name(self,obj):return obj.teacher.get_full_name() or str(obj.teacher)
class TeacherReportItemSerializer(serializers.ModelSerializer):
    class Meta: model=m.TeacherReportItem; fields='__all__'
class TeacherReportSerializer(serializers.ModelSerializer):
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
