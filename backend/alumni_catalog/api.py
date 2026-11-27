from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers,status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from users.views import IsSystemAdministrator
from registry.models import AlumniEducation, AlumniEmployment
from .models import (Country,CountryAlias,CatalogTerm,CatalogAlias,
                     EducationAnalytics,EmploymentAnalytics,canonical)


def err(e):
    if hasattr(e,'message_dict'):return e.message_dict
    return {'detail':str(e)}

class Catalog(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self,request):
        kind=request.query_params.get('kind')
        country=request.query_params.get('country')
        if kind and kind not in CatalogTerm.Kind.values:return Response({'detail':'Unknown category'},status=400)
        queryset=CatalogTerm.objects.select_related('country').filter(active=True)
        if kind:queryset=queryset.filter(kind=kind)
        if country and kind in ('institution','employer'):
            queryset=queryset.filter(Q(country_id=country)|Q(country__isnull=True))
        term=request.query_params.get('search','').strip()
        if term:queryset=queryset.filter(Q(name__icontains=term)|Q(aliases__name__icontains=term)).distinct()
        return Response([{'id':p.id,'kind':p.kind,'name':p.name,'country_id':p.country_id} for p in queryset.order_by('name')[:500]])

    def post(self,request):
        kind=request.data.get('kind','')
        name=' '.join(str(request.data.get('name','')).split())
        if kind not in CatalogTerm.Kind.values:return Response({'kind':['Invalid category']},status=400)
        if not 1<=len(name)<=200:return Response({'name':['Enter 1 to 200 characters']},status=400)
        country_id=request.data.get('country_id') or None
        if country_id and not Country.objects.filter(pk=country_id,active=True).exists():return Response({'country_id':['Invalid country']},status=400)
        norm=canonical(name)
        # Aliases and case-insensitive duplicate names resolve to the canonical term.
        matched=CatalogTerm.objects.filter(kind=kind,normalized_name=norm).first()
        if not matched:
            alias=CatalogAlias.objects.filter(term__kind=kind,normalized_name=norm).select_related('term').first()
            if alias:matched=alias.term
        if matched:return Response({'id':matched.id,'kind':matched.kind,'name':matched.name,'country_id':matched.country_id,'existing':True})
        try:
            with transaction.atomic():
                item=CatalogTerm.objects.create(kind=kind,name=name,country_id=country_id)
        except (IntegrityError,DjangoValidationError):
            item=CatalogTerm.objects.filter(kind=kind,normalized_name=norm).first()
            if not item:return Response({'detail':'Unable to create catalog item; check name and country.'},status=400)
        return Response({'id':item.id,'kind':item.kind,'name':item.name,'country_id':item.country_id,'existing':False},status=201)

class Countries(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self,request):
        return Response([{'id':c.id,'code':c.code,'name':c.name} for c in Country.objects.filter(active=True).order_by('name')])
    def post(self,request):
        code=str(request.data.get('code','')).strip().upper()
        name=' '.join(str(request.data.get('name','')).strip().split())
        if len(code)!=2 or not code.isalpha():return Response({'code':['Use a valid two-letter ISO country code']},status=400)
        if not name:return Response({'name':['Country name is required']},status=400)
        existing=Country.objects.filter(code=code).first()
        if not existing:
            alias=CountryAlias.objects.filter(normalized_name=canonical(name)).first()
            if alias:existing=alias.country
        if existing:return Response({'id':existing.id,'name':existing.name,'code':existing.code,'existing':True})
        if Country.objects.filter(name__iexact=name).exists():return Response({'name':['Already exists with a different code']},status=400)
        try: item=Country.objects.create(code=code,name=name)
        except (DjangoValidationError,IntegrityError) as e:return Response(err(e),status=400)
        return Response({'id':item.id,'name':item.name,'code':item.code,'existing':False},status=201)

class History(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self,request):
        education=AlumniEducation.objects.select_related('student__user','analytics_tags').order_by('-id')
        jobs=AlumniEmployment.objects.select_related('student__user','analytics_tags').order_by('-id')
        kind = request.query_params.get('kind')
        if kind in ('education', 'employment'):
            try:
                page = max(1, int(request.query_params.get('page', 1)))
            except (ValueError, TypeError):
                page = 1
            queryset = education if kind == 'education' else jobs
            count = queryset.count()
            subset = queryset[(page-1)*30:page*30]
            def tags_for(obj, fields):
                try:
                    tag = obj.analytics_tags
                except (EducationAnalytics.DoesNotExist, EmploymentAnalytics.DoesNotExist):
                    return {}
                return {f+'_id': getattr(tag, f+'_id') for f in fields}
            if kind == 'education':
                results = [{'id':r.id,'student':r.student.user.names,
                    'reg_number':r.student.user.reg_number,'institution':r.institution,
                    'level':r.education_level,'program':r.program,'status':r.status,
                    'tags':tags_for(r,['country','institution','level','field','qualification'])}
                    for r in subset]
            else:
                results = [{'id':r.id,'student':r.student.user.names,
                    'reg_number':r.student.user.reg_number,'employer':r.employer,
                    'job_title':r.job_title,'is_current':r.is_current,
                    'tags':tags_for(r,['country','employer','sector','occupation'])}
                    for r in subset]
            return Response({'count':count,'page':page,
                'next':page+1 if page*30<count else None,'results':results})
        def tags(o,fields):
            try:t=o.analytics_tags
            except (EducationAnalytics.DoesNotExist,EmploymentAnalytics.DoesNotExist):return {}
            return {f+'_id':getattr(t,f+'_id') for f in fields}
        return Response({'education':[{'id':r.id,'student':r.student.user.names,'reg_number':r.student.user.reg_number,
            'institution':r.institution,'level':r.education_level,'program':r.program,'status':r.status,
            'tags':tags(r,['country','institution','level','field','qualification'])} for r in education[:1000]],
            'employment':[{'id':r.id,'student':r.student.user.names,'reg_number':r.student.user.reg_number,
            'employer':r.employer,'job_title':r.job_title,'is_current':r.is_current,
            'tags':tags(r,['country','employer','sector','occupation'])} for r in jobs[:1000]]})

class TagHistory(APIView):
    permission_classes=[IsSystemAdministrator]
    def patch(self,request,history_type,pk):
        specs={'education':(AlumniEducation,EducationAnalytics,['country','institution','level','field','qualification']),
               'employment':(AlumniEmployment,EmploymentAnalytics,['country','employer','sector','occupation'])}
        if history_type not in specs:return Response({'detail':'Unknown history type'},status=404)
        record_model,tag_model,fields=specs[history_type]
        record=record_model.objects.filter(pk=pk).first()
        if record is None:return Response({'detail':'History record not found'},status=404)
        updates={}
        for field in fields:
            key=field+'_id'
            if key not in request.data:continue
            value=request.data[key] or None
            related=Country if field=='country' else CatalogTerm
            if value is not None and not related.objects.filter(pk=value,active=True).exists():
                return Response({key:['Invalid choice']},status=400)
            updates[key]=value
        try:
            with transaction.atomic():
                obj,_=tag_model.objects.get_or_create(**{history_type:record})
                for key,value in updates.items():setattr(obj,key,value)
                obj.save()
        except (DjangoValidationError,IntegrityError) as e:return Response(err(e),status=400)
        return Response({'detail':'Classification saved','id':obj.id})

class Analytics(APIView):
    permission_classes=[IsSystemAdministrator]
    def get(self,request):
        # DISTINCT student counts avoid counting several degrees/jobs for one alumnus in the same category.
        def breakdown(model,rel,label):
            qs=model.objects.exclude(**{rel+'__isnull':True}).values(label).annotate(alumni=Count('education__student_id' if model is EducationAnalytics else 'employment__student_id',distinct=True)).order_by('-alumni',label)[:30]
            return list(qs)
        return Response({
            'institutions':breakdown(EducationAnalytics,'institution','institution__name'),
            'education_levels':breakdown(EducationAnalytics,'level','level__name'),
            'fields':breakdown(EducationAnalytics,'field','field__name'),
            'education_countries':breakdown(EducationAnalytics,'country','country__name'),
            'employers_ever':breakdown(EmploymentAnalytics,'employer','employer__name'),
            'employers_current':list(EmploymentAnalytics.objects.filter(employer__isnull=False,employment__is_current=True).values('employer__name').annotate(alumni=Count('employment__student_id',distinct=True)).order_by('-alumni')[:30]),
            'employment_countries':breakdown(EmploymentAnalytics,'country','country__name'),
            'sectors':breakdown(EmploymentAnalytics,'sector','sector__name'),
        })
