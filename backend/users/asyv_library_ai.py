
import re
from datetime import timedelta

RULES = {
 'titles': r'(?:how many|count|total number of) (?:library )?(?:books|book titles)(?: do we have)?(?: in (?:the )?library)?',
 'copies': r'(?:how many|count|total number of) (?:active |registered |physical )?(?:book copies|copies of books)(?: do we have)?(?: in (?:the )?library)?',
 'authors': r'(?:how many|count|total number of) (?:library )?authors(?: do we have)?',
 'categories': r'(?:how many|count|total number of) (?:library |book )?categories(?: do we have)?',
 'by_category': r'(?:show|group|categorize|count) (?:library )?books (?:by|per) category',
 'by_author': r'(?:show|group|categorize|count) (?:library )?books (?:by|per) author',
 'active': r'(?:how many|count|show) (?:active|outstanding|current) (?:library |book )?loans(?: do we have)?',
 'overdue': r'(?:how many|count|show) overdue (?:library |book )?(?:loans|books)(?: do we have)?',
 'overdue_list': r'(?:list|show names of|who are) (?:the )?(?:overdue borrowers|borrowers with overdue books|students with overdue books)',
 'borrowers': r'(?:how many|count) (?:current |active )?(?:library )?borrowers(?: do we have)?',
 'popular': r'(?:show|list|what are) (?:the )?(?:most borrowed|most popular) (?:library )?books',
 'gender': r'(?:show|group|count|categorize) (?:library )?borrowers by gender',
 'term': r'(?:how many|count|show) (?:library |book )?loans (?:this term|in the current term|for the current term)',
 'term_borrowers': r'(?:how many|count) (?:distinct )?(?:library )?borrowers (?:this term|in the current term|for the current term)',
}

def plan(text):
    text=' '.join(text.casefold().strip().rstrip('?.!').split())
    # Student-specific overdue query is kept separate from the all-borrower directory.
    for key,pattern in RULES.items():
        if re.fullmatch(pattern,text):
            return 'overdue_students' if key=='overdue_list' and 'students with' in text else key
    return None

def report(key,result):
    from django.db.models import Count
    from django.utils import timezone
    from lfhs_reports.models import Book,BookCopy,Author,Category,Issue_Book
    from registry.models import StudentProfile,Term
    today=timezone.localdate(); scope=f'Current snapshot: {today}'
    loans=Issue_Book.objects.filter(issuedate__lte=today)
    active=loans.filter(actual_return_date__isnull=True)
    overdue=active.filter(issuedate__lt=today-timedelta(days=30))
    source='lfhs_reports.Book / BookCopy / Issue_Book'
    note='Counts recorded library data.'; unit='books'; rows=[]; title='Library report'
    def one(label,value): return [{'label':label,'value':value}]
    if key in ('titles','copies','authors','categories'):
        qs,label,unit={'titles':(Book.objects.all(),'Registered book titles','titles'),'copies':(BookCopy.objects.filter(is_active=True),'Active registered physical copies','copies'),'authors':(Author.objects.all(),'Registered authors','authors'),'categories':(Category.objects.all(),'Registered categories','categories')}[key]
        title=label; rows=one(label,qs.count()); note='Book titles and physical copies are distinct measures; legacy quantity is not added to registered copies.'
    elif key in ('by_category','by_author'):
        field='category__category_name' if key=='by_category' else 'author__author_name'
        title='Book titles by '+('category' if key=='by_category' else 'author'); unit='titles'
        rows=[{'label':x[field] or 'Unspecified','value':x['n']} for x in Book.objects.order_by().values(field).annotate(n=Count('pk')).order_by('-n',field)]
    elif key in ('active','overdue','borrowers'):
        title={'active':'Outstanding loans','overdue':'Overdue loans','borrowers':'Distinct current borrowers'}[key]; unit='borrowers' if key=='borrowers' else 'loans'
        n=active.order_by().values('borrower_id').distinct().count() if key=='borrowers' else (overdue if key=='overdue' else active).count(); rows=one(title,n)
        note='Overdue means an unreturned loan issued more than 30 days ago, consistent with the library dashboard.'
    elif key in ('overdue_list','overdue_students'):
        qs=overdue
        if key=='overdue_students': qs=qs.filter(borrower_id__in=StudentProfile.objects.filter(status='ongoing').values('user_id'))
        title='Current students with overdue loans' if key=='overdue_students' else 'Borrowers with overdue loans'; unit='overdue loans'
        grouped=qs.order_by().values('borrower_id','borrower__names').annotate(n=Count('pk')).order_by('-n','borrower__names','borrower_id')
        rows=[{'label':x['borrower__names'] or 'Unnamed borrower','value':x['n']} for x in grouped]; note='One row per distinct borrower; people with the same name remain separate. Overdue means unreturned and issued more than 30 days ago.'
    elif key=='popular':
        title='Top 10 most borrowed book titles'; unit='loan records'; scope=f'All recorded borrowing through {today}'
        rows=[{'label':x['book__book_name'],'value':x['n']} for x in loans.order_by().values('book_id','book__book_name').annotate(n=Count('pk')).order_by('-n','book__book_name','book_id')[:10]]; note='Popularity is measured by recorded loan transactions, including returned loans, not unique readers.'
    elif key=='gender':
        title='Current borrowers by recorded gender'; unit='distinct borrowers'
        groups={}
        for uid,gender in active.order_by().values_list('borrower_id','borrower__gender').distinct().iterator():
            g=(gender or '').strip().casefold(); label='Male' if g in ('m','male') else 'Female' if g in ('f','female') else 'Unspecified'; groups.setdefault(label,set()).add(uid)
        rows=[{'label':k,'value':len(v)} for k,v in sorted(groups.items())]
    elif key in ('term','term_borrowers'):
        terms=list(Term.objects.filter(start_date__lte=today,end_date__gte=today)[:2])
        if len(terms)!=1: return {'mode':'live','message':'A unique current academic term could not be established. Check term dates.'}
        t=terms[0]; qs=loans.filter(issuedate__gte=t.start_date); scope=f'{t.start_date} to {today} (current term to date)'; title='Library borrowers this term' if key=='term_borrowers' else 'Library loans this term'; unit='distinct borrowers' if key=='term_borrowers' else 'loans'; rows=one(title,qs.order_by().values('borrower_id').distinct().count() if key=='term_borrowers' else qs.count())
    else: raise ValueError('Unsupported library operation')
    data=result(title,rows,unit,note,source,scope)
    if 'rows' in data:
        data['narrative']={'summary':note,'findings':[f'{len(rows)} result rows.'] if len(rows)!=1 else [f"{rows[0]['label']}: {rows[0]['value']}."], 'recommendations':['Reconcile migrated loan records and registered copies before making inventory decisions.'],'limitations':'Based on recorded data only. Missing or incorrect historical entries can affect results.'}
    return data
