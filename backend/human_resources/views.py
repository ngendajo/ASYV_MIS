from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction, IntegrityError
from django.db.models import Q, Prefetch
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from registry.models import Department,Position,StaffAssignment
from .models import LeaveRequest, LeaveDecision, LeaveType, SupervisorAssignment, PublicHoliday
from .services import appointments,active_login,is_hr,executive,supervisor_for,leave_days,overlaps,roles
User=get_user_model()

def guard(u,hr=False):
    if not active_login(u) or not (u.is_superuser or appointments().filter(user=u).exists()):raise PermissionDenied('Active staff access required. Complete any required password change.')
    if hr and not is_hr(u):raise PermissionDenied('HR management access required.')

def paged(request,qs,render):
    try: page=max(1,int(request.query_params.get('page',1)))
    except ValueError:raise ValidationError('Invalid page.')
    count=qs.count(); offset=(page-1)*30
    return Response({'count':count,'results':[render(x) for x in qs[offset:offset+30]],'next':page+1 if offset+30<count else None})

def search(request):return request.query_params.get('search','').strip()[:200]
def staff_users():return User.objects.filter(pk__in=appointments().values('user_id'))
def staff_row(u,private=False):
    assignments=getattr(u,'current_hr_assignments',None)
    if assignments is None: assignments=list(appointments().filter(user=u))
    row={'names':u.names,'reg_number':u.reg_number,'email':u.email,'positions':', '.join(sorted({a.position.name for a in assignments})), 'departments':', '.join(sorted({a.department.name for a in assignments})), 'on_leave':getattr(u,'on_leave_now',False)}
    # Use the same reporting line as the leave approval workflow.
    supervisor = supervisor_for(u)
    if supervisor is None:
        row['supervisor'] = 'Not applicable (CEO)' if 'ceo' in roles(u) else 'Not configured'
    else:
        titles = sorted({a.position.name for a in appointments().filter(user=supervisor)})
        row['supervisor'] = supervisor.names + (' — ' + ', '.join(titles) if titles else '')
    row.update(phone=u.phone_number,gender=u.gender)
    # ASYV_HR_DIRECTORY_PRIVACY_V2: only authorized management responses contain employment dates.
    if private:row.update(national_id=u.national_id or '',account_active=u.is_active,appointment_start=', '.join(sorted({str(a.start_date) for a in assignments if a.start_date})),appointment_end=', '.join(sorted({str(a.end_date) for a in assignments if a.end_date})))
    return row

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def me(request):
    u=request.user;guard(u);sup=supervisor_for(u)
    return Response({'hr':is_hr(u),'oversight':executive(u),'supervisor':sup.names if sup else None,'name':u.names,'types':list(LeaveType.objects.filter(active=True).order_by('name').values_list('name',flat=True)),'can_approve':LeaveRequest.objects.filter(supervisor=u,status='pending').exists() or bool(roles(u)&{'ceo','program director','school principal','student life director','health and living director'}) or SupervisorAssignment.objects.filter(supervisor=u).exists()})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def directory(request):
    from django.db.models import Exists,OuterRef
    u=request.user;guard(u);private=request.query_params.get('manage')=='1'
    if private:guard(u,True)
    today=timezone.localdate(); q=search(request)
    qs=staff_users().annotate(on_leave_now=Exists(LeaveRequest.objects.filter(employee_id=OuterRef('pk'),status='approved',start_date__lte=today,end_date__gte=today))).prefetch_related(Prefetch('staff_assignments',queryset=appointments(),to_attr='current_hr_assignments')).order_by('names','pk')
    if q:qs=qs.filter(Q(names__icontains=q)|Q(reg_number__icontains=q)|Q(email__icontains=q)|Q(pk__in=appointments().filter(Q(position__name__icontains=q)|Q(department__name__icontains=q)).values('user_id')))
    response=paged(request,qs,lambda x:staff_row(x,private));response['Cache-Control']='no-store';return response

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def availability(request):
    guard(request.user); today=timezone.localdate(); q=search(request)
    start=serializers.DateField().run_validation(request.query_params.get('start',str(today)));end=serializers.DateField().run_validation(request.query_params.get('end',str(start)))
    if end<start:raise ValidationError('Invalid date range.')
    qs=LeaveRequest.objects.filter(status='approved',start_date__lte=end,end_date__gte=start).select_related('employee','handover').order_by('start_date','employee__names','pk')
    if q:qs=qs.filter(Q(employee__names__icontains=q)|Q(employee__reg_number__icontains=q)|Q(employee__staff_assignments__department__name__icontains=q)|Q(employee__staff_assignments__position__name__icontains=q)).distinct()
    return paged(request,qs,lambda x:{'name':x.employee.names,'reg_number':x.employee.reg_number,'position':staff_row(x.employee)['positions'],'department':staff_row(x.employee)['departments'],'start':x.start_date,'end':x.end_date,'fraction':x.fraction,'handover':x.handover.names if x.handover else ''})

class LeaveInput(serializers.Serializer):
    leave_type=serializers.CharField(max_length=100)
    start=serializers.DateField();end=serializers.DateField()
    fraction=serializers.ChoiceField(choices=['full','am','pm'],default='full')
    reason=serializers.CharField(max_length=4000,allow_blank=True,default='')
    handover=serializers.CharField(max_length=50,allow_blank=True,default='')
    handover_note=serializers.CharField(max_length=2000,allow_blank=True,default='')

def leave_row(x,u):
    return {'reference':str(x.reference),'name':x.employee.names,'reg_number':x.employee.reg_number,'supervisor':x.supervisor.names,'type':x.leave_type.name,'start':x.start_date,'end':x.end_date,'days':str(x.days),'fraction':x.fraction,'status':x.status,'reason':x.reason,'handover':x.handover.names if x.handover else '', 'handover_note':x.handover_note,'can_decide':x.supervisor_id==u.pk and x.employee_id!=u.pk and x.status=='pending','can_cancel':x.employee_id==u.pk and x.status=='pending','created_at':x.created_at,'history':[{'status':d.status,'actor':d.actor.names,'note':d.note,'date':d.created_at} for d in x.decisions.all()]}

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def leaves(request):
    u=request.user;guard(u)
    if request.method=='GET':
        scope=request.query_params.get('scope','mine');qs=LeaveRequest.objects.select_related('employee','supervisor','leave_type','handover').prefetch_related('decisions__actor').order_by('-created_at','pk')
        if scope=='mine':qs=qs.filter(employee=u)
        elif scope=='approvals':qs=qs.filter(supervisor=u)
        elif scope=='all' and (is_hr(u) or executive(u)):pass
        else:raise PermissionDenied('Invalid leave scope.')
        q=search(request)
        if q:qs=qs.filter(Q(employee__names__icontains=q)|Q(employee__reg_number__icontains=q)|Q(leave_type__name__icontains=q)|Q(status__icontains=q))
        qs=hr_leave_filters(qs,request)
        return paged(request,qs,lambda x:leave_row(x,u))
    s=LeaveInput(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
    with transaction.atomic():
        # Serializes leave creation/decisions, including conflicting handovers.
        list(User.objects.select_for_update().filter(pk__in=staff_users().values('pk')).order_by('pk').values_list('pk',flat=True))
        sup=supervisor_for(u)
        if not sup or sup.pk==u.pk:raise ValidationError('No unique eligible supervisor. Ask HR to configure your reporting line.')
        t=LeaveType.objects.filter(name=d['leave_type'],active=True).first()
        if not t:raise ValidationError('Select an active leave type.')
        try:days=leave_days(d['start'],d['end'],t,d['fraction'])
        except ValueError as e:raise ValidationError(str(e))
        if overlaps(u,d['start'],d['end']).exists():raise ValidationError('You already have an overlapping pending or approved request.')
        h=None
        if d['handover']:
            h=staff_users().filter(reg_number=d['handover']).exclude(pk=u.pk).first()
            if not h or overlaps(h,d['start'],d['end']).exists():raise ValidationError('Handover colleague is not available for the selected dates (pending or approved leave).')
        x=LeaveRequest.objects.create(employee=u,supervisor=sup,handover=h,leave_type=t,start_date=d['start'],end_date=d['end'],days=days,fraction=d['fraction'],reason=d['reason'],handover_note=d['handover_note'])
        LeaveDecision.objects.create(request=x,actor=u,status='pending')
    return Response(leave_row(x,u),status=201)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def decision(request,reference):
    u=request.user;guard(u);action=request.data.get('action');note=request.data.get('note','')
    if action not in ('approved','declined','cancelled') or not isinstance(note,str) or len(note)>2000:raise ValidationError('Invalid decision.')
    with transaction.atomic():
        list(User.objects.select_for_update().filter(pk__in=staff_users().values('pk')).order_by('pk').values_list('pk',flat=True))
        x=LeaveRequest.objects.select_for_update().filter(reference=reference).first()
        if not x:raise PermissionDenied('Request unavailable.')
        if action=='cancelled':allowed=x.employee_id==u.pk
        else:allowed=x.supervisor_id==u.pk and x.employee_id!=u.pk
        if not allowed:raise PermissionDenied('Request unavailable.')
        if x.status!='pending':raise ValidationError('Only pending requests can be changed.')
        if action=='approved':
            if overlaps(x.employee,x.start_date,x.end_date,('approved',)).exclude(pk=x.pk).exists():raise ValidationError('Employee has overlapping approved leave.')
            if x.handover_id and (not staff_users().filter(pk=x.handover_id).exists() or overlaps(x.handover,x.start_date,x.end_date).exists()):raise ValidationError('Handover colleague is no longer available.')
            if LeaveRequest.objects.filter(handover=x.employee,status='approved',start_date__lte=x.end_date,end_date__gte=x.start_date).exists():raise ValidationError('Employee is assigned to cover another approved leave. Resolve handover first.')
        x.status=action;x.save(update_fields=['status']);LeaveDecision.objects.create(request=x,actor=u,status=action,note=note)
    return Response({'status':action})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def options(request):
    guard(request.user,True)
    return Response({'departments':[{'key':str(d.pk),'name':str(d.parent)+' / '+d.name if d.parent else d.name} for d in Department.objects.filter(is_active=True).select_related('parent').order_by('name','pk')],'positions':list(Position.objects.order_by('name').values_list('name',flat=True))})

class StaffInput(serializers.Serializer):
    reg_number=serializers.CharField(max_length=50); names=serializers.CharField(max_length=200,required=False)
    email=serializers.EmailField(required=False);national_id=serializers.RegexField(regex=r'^[A-Za-z0-9]{1,40}$',max_length=40,allow_blank=True,required=False)
    phone=serializers.CharField(max_length=40,allow_blank=True,required=False)
    gender=serializers.ChoiceField(choices=['','female','male','other','undisclosed'],required=False)
    department=serializers.IntegerField(required=False);position=serializers.CharField(max_length=120,required=False)
    start=serializers.DateField(required=False);password=serializers.CharField(write_only=True,required=False,max_length=128,trim_whitespace=False)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def register(request):
    guard(request.user,True);s=StaffInput(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
    try:
        with transaction.atomic():
            u=User.objects.select_for_update().filter(reg_number=d['reg_number']).first();created=u is None
            if request.data.get('new_only') is True and not created:raise ValidationError('Registration number already exists. Use Update instead.')
            if created:
                if not all(d.get(k) for k in ('names','email','password','department','position','start')):raise ValidationError('New employees require name, email, temporary password, department, position and start date.')
                u=User(reg_number=d['reg_number'],names=d['names'],email=d['email'].lower(),is_active=True,must_change_password=True)
                try:validate_password(d['password'],u)
                except DjangoValidationError as e:raise ValidationError(e.messages)
                u.set_password(d['password'])
            elif u.is_superuser and not request.user.is_superuser:raise PermissionDenied('Superuser records require superuser access.')
            elif not staff_users().filter(pk=u.pk).exists() and not (d.get('department') and d.get('position') and d.get('start')):raise ValidationError('Link a valid staff assignment to this existing person.')
            if 'national_id' in d:u.national_id=d['national_id'] or None
            if 'phone' in d:u.phone_number=d['phone']
            if 'gender' in d:u.gender=d['gender']
            u.save()
            if d.get('department') or d.get('position'):
                if not all(d.get(k) for k in ('department','position','start')):raise ValidationError('Department, position and start date are required together.')
                dep=Department.objects.filter(pk=d['department'],is_active=True).first();pos=Position.objects.filter(name=d['position']).first()
                if not dep or not pos:raise ValidationError('Select a valid department and position.')
                # Existing MIS position-based permissions can grant broad authority. Only superusers assign leadership/HR roles.
                if not request.user.is_superuser and (any(w in pos.name.casefold() for w in ('director','principal','ceo','human resource','hr ','administrator','head','hod','manager')) or pos.name.casefold() in ('hr','it')):raise PermissionDenied('A superuser must assign privileged positions.')
                StaffAssignment.objects.get_or_create(user=u,department=dep,position=pos,defaults={'start_date':d['start'],'is_primary':not appointments().filter(user=u).exists()})
    except IntegrityError:raise ValidationError('Duplicate email, National ID / Passport No., registration or assignment.')
    return Response({'message':'Staff record saved.','reg_number':u.reg_number},status=201 if created else 200)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reporting_line(request):
    guard(request.user,True)
    with transaction.atomic():
        list(User.objects.select_for_update().filter(pk__in=staff_users().values('pk')).order_by('pk').values_list('pk',flat=True))
        employee=staff_users().filter(reg_number=request.data.get('employee')).first();sup=staff_users().filter(reg_number=request.data.get('supervisor')).first()
        if not employee or not sup or employee==sup or not active_login(sup):raise ValidationError('Select different current staff and an eligible supervisor.')
        if roles(employee)&{'ceo','program director','school principal','student life director','health and living director'}:raise ValidationError('Executive reporting lines are fixed.')
        seen={employee.pk};node=sup
        while node:
            if node.pk in seen:raise ValidationError('Circular supervisor relationship.')
            seen.add(node.pk);node=supervisor_for(node)
        SupervisorAssignment.objects.update_or_create(employee=employee,defaults={'supervisor':sup})
    return Response({'message':'Reporting line saved.'})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def catalog(request,kind):
    guard(request.user);q=search(request)
    if kind=='departments':
        qs=Department.objects.filter(is_active=True).select_related('parent').order_by('name','pk')
        if q:qs=qs.filter(Q(name__icontains=q)|Q(parent__name__icontains=q))
        return paged(request,qs,lambda d:{'name':d.name,'parent':d.parent.name if d.parent else '', 'staff_count':appointments().filter(department=d).values('user_id').distinct().count()})
    if kind=='positions':
        qs=Position.objects.order_by('name','pk')
        if q:qs=qs.filter(name__icontains=q)
        return paged(request,qs,lambda p:{'name':p.name,'staff_count':appointments().filter(position=p).values('user_id').distinct().count()})
    raise ValidationError('Invalid catalog.')

# ASYV_HR_DIRECTORY_LEAVES_V1
class StaffProfileUpdate(serializers.Serializer):
    reg_number=serializers.CharField(max_length=50)
    names=serializers.CharField(max_length=200)
    email=serializers.EmailField(max_length=254)
    gender=serializers.ChoiceField(choices=['','female','male','other','undisclosed'],required=False)
    national_id=serializers.RegexField(regex=r'^[A-Za-z0-9]{1,40}$',max_length=40,allow_blank=True)
    phone=serializers.CharField(max_length=40,allow_blank=True)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_staff_profile(request):
    guard(request.user,True)
    s=StaffProfileUpdate(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
    try:
        with transaction.atomic():
            u=staff_users().select_for_update().filter(reg_number=d['reg_number']).first()
            if not u:raise ValidationError('Current staff record not found.')
            if not request.user.is_superuser and (u.is_superuser or u.is_staff or is_hr(u) or executive(u) or roles(u)&{'school principal','student life director','health and living director'}):
                # HR may maintain identification/contact fields, but cannot take over privileged accounts by changing login email.
                if d['email'].lower()!=u.email.lower():raise PermissionDenied('A superuser must change this privileged account email.')
            u.names=d['names'];u.email=d['email'].lower();u.national_id=d['national_id'] or None;u.phone_number=d['phone']
            if 'gender' in d:u.gender=d['gender']
            u.save(update_fields=['names','email','national_id','phone_number','gender'])
    except IntegrityError:raise ValidationError('Email or identification number already exists.')
    return Response({'message':'Staff profile updated.'})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def leave_export(request):
    import base64, io
    guard(request.user,True)
    q=search(request);status=request.query_params.get('status','');start=request.query_params.get('start','');end=request.query_params.get('end','')
    qs=LeaveRequest.objects.select_related('employee','supervisor','leave_type','handover').prefetch_related('decisions__actor').order_by('-created_at','pk')
    qs=hr_leave_filters(qs,request)
    if qs.count()>10000:raise ValidationError('Select a narrower period (maximum 10,000 requests per export).')
    headers=['No.','Employee','Registration','Leave type','From','To','Days','Status','Supervisor','Handover','Submitted','Reason','Handover note','Decision history']
    records=[]
    for i,x in enumerate(qs,1):
        history='\n'.join(f'{d.created_at:%Y-%m-%d %H:%M UTC} | {d.actor.names} | {d.status} | {d.note}' for d in x.decisions.all())
        records.append([i,x.employee.names,x.employee.reg_number,x.leave_type.name,str(x.start_date),str(x.end_date),float(x.days),x.status,x.supervisor.names,x.handover.names if x.handover else '',x.created_at.isoformat(),x.reason,x.handover_note,history])
    out=io.BytesIO();fmt=request.query_params.get('format_type','xlsx')
    if fmt=='xlsx':
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
        except ImportError:raise ValidationError('Install openpyxl on the backend.')
        w=Workbook();ws=w.active;ws.title='Leave history';ws.append(headers)
        for row in records:
            ws.append(row)
            for c in ws[ws.max_row]:
                if isinstance(c.value,str):c.data_type='s'
                c.alignment=Alignment(vertical='top',wrap_text=True)
        for c in ws[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='174D39')
        for i,width in enumerate([7,28,18,22,14,14,10,14,28,28,30,45,45,65],1):ws.column_dimensions[get_column_letter(i)].width=width
        ws.freeze_panes='C2';ws.auto_filter.ref=ws.dimensions;w.save(out)
        mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    elif fmt=='pdf':
        try:
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.pagesizes import A4
            from xml.sax.saxutils import escape
        except ImportError:raise ValidationError('Install reportlab on the backend.')
        styles=getSampleStyleSheet();story=[Paragraph('ASYV MIS | Confidential HR leave history',styles['Title']),Paragraph(f'{len(records)} matching requests',styles['Normal']),Spacer(1,12)]
        def safe(v):return escape(str(v or '—')).replace('\n','<br/>')
        for row in records:
            story.append(Paragraph(f'{row[0]}. {safe(row[1])} — {safe(row[3])}',styles['Heading2']))
            for k,v in zip(headers[2:],row[2:]):story.append(Paragraph(f'<b>{safe(k)}:</b> {safe(v)}',styles['BodyText']))
            story.append(Spacer(1,12))
        SimpleDocTemplate(out,pagesize=A4).build(story);mime='application/pdf'
    else:raise ValidationError('Invalid report format.')
    response=Response({'filename':'ASYV_Leave_History.'+fmt,'mime':mime,'content':base64.b64encode(out.getvalue()).decode('ascii')});response['Cache-Control']='no-store';return response

def hr_leave_filters(qs,request):
    status=request.query_params.get('status','');start=request.query_params.get('start','');end=request.query_params.get('end','');q=search(request)
    if status:
        if status not in ('pending','approved','declined','cancelled'):raise ValidationError('Invalid status.')
        qs=qs.filter(status=status)
    if start:start=serializers.DateField().run_validation(start);qs=qs.filter(end_date__gte=start)
    if end:end=serializers.DateField().run_validation(end);qs=qs.filter(start_date__lte=end)
    if start and end and end<start:raise ValidationError('Invalid date range.')
    if q:qs=qs.filter(Q(employee__names__icontains=q)|Q(employee__reg_number__icontains=q)|Q(leave_type__name__icontains=q)|Q(status__icontains=q)|Q(supervisor__names__icontains=q))
    return qs
