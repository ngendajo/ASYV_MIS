
import re

def rewrite(text, context):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    scope=context.get('scope') if isinstance(context,dict) else None
    # Phase 18.1 totals and names
    if s in ('add total columns','add total column','add totals','show totals','add grand total','add total row','show grand total'):
        if scope=='homeroom_population': return 'List homeroom teachers and their classes and the number of students'
        if scope=='family_population': return 'List current families and their Mamas'
    if scope=='family_population': scope='families'
    if scope not in ('staff','families'): return text
    if scope=='staff':
        mapping={'by department':'Show staff by department','by position':'Show staff by position','by gender':'Show staff by gender','how many are teachers':'How many teachers at LFHS','how many are mamas':'How many Mamas do we have','how many are family mothers':'How many Mamas do we have'}
    else:
        mapping={'how many are there':'How many current families do we have','how many students in each':'How many students are in each family','how many students in each family':'How many students are in each family','and their mamas':'List current families and their Mamas','which have no mama':'Show current families without Mamas','which have no mamas':'Show current families without Mamas','and girls':'Count girls by family','and boys':'Count boys by family'}
    return mapping.get(s, text)

def attach(data,scope):
    if isinstance(data,dict) and data.get('title') and isinstance(data.get('rows'),list):
        data['conversation_context']={'scope':scope}
    return data

def tests():
    cases=[('By department','staff','Show staff by department'),('By position?','staff','Show staff by position'),('By gender','staff','Show staff by gender'),('How many are mamas?','staff','How many Mamas do we have'),('How many are there?','families','How many current families do we have'),('And their Mamas?','families','List current families and their Mamas'),('Which have no Mama?','families','Show current families without Mamas'),('And girls?','families','Count girls by family'),('And boys?','families','Count boys by family'),('And boys?','staff','And boys?'),('By department last year','staff','By department last year'),('Show clinic visits','families','Show clinic visits'),('By department',None,'By department')]
    for q,s,w in cases: assert rewrite(q,{'scope':s})==w,(q,s)
    assert 'conversation_context' not in attach({'message':'error'},'staff')
    assert attach({'title':'x','rows':[]},'staff')['conversation_context']=={'scope':'staff'}
    print('15 context checks passed.')
if __name__=='__main__': tests()
