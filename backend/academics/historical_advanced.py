from collections import Counter, defaultdict
from statistics import median


def average(values):
    return round(sum(values)/len(values),2) if values else None


def advanced_summary(rows, subjects, exam_grades):
    # rows represent student-years, not distinct people.
    groups=defaultdict(list)
    for row in rows:
        for dimension in ('year','gender','combination','cohort','class_name'):
            groups[(dimension, str(row.get(dimension) or 'Unspecified'))].append(row)
    comparisons=[]
    for (dimension,label), members in sorted(groups.items()):
        reports=[r for r in members if r['has_report']]
        finals=[r['final'] for r in reports if r['final'] is not None]
        candidates=[r for r in members if r['exam_result']]
        passes=sum(r['exam_result'].casefold()=='pass' for r in candidates)
        aggregates=[r['aggregate'] for r in candidates if r['aggregate'] is not None]
        comparisons.append(dict(dimension=dimension,label=label,students=len({r['student_id'] for r in members}),enrollments=len(members),reports=len(reports),complete=len(finals),incomplete=len(reports)-len(finals),**{k:average([r[k] for r in reports if r[k] is not None]) for k in ('term1','term2','term3','final')},candidates=len(candidates),passed=passes,pass_rate=round(100*passes/len(candidates),2) if candidates else None,aggregate=average(aggregates)))
    finals=[r['final'] for r in rows if r['final'] is not None]
    bands=[dict(label=label,count=sum(lo<=v<hi for v in finals)) for label,lo,hi in [('0–<50',0,50),('50–<60',50,60),('60–<70',60,70),('70–<80',70,80),('80–100',80,101)]]
    paired=[r['term3']-r['term1'] for r in rows if r['term1'] is not None and r['term3'] is not None]
    by_subject=defaultdict(Counter)
    for name,grade in exam_grades: by_subject[name][grade]+=1
    return dict(comparisons=comparisons,bands=bands,complete_count=len(finals),median=round(median(finals),2) if finals else None,paired_count=len(paired),paired_change=average(paired),subject_coverage=[dict(name=name,**{k:len(values[k]) for k in ('term1','term2','term3','final')},**{'avg_'+k:average(values[k]) for k in ('term1','term2','term3','final')}) for name,values in sorted(subjects.items())],exam_subjects=[dict(name=name,total=sum(counts.values()),**{g:counts[g] for g in ('A','B','C','D','E','F','S')},other=sum(v for g,v in counts.items() if g not in ('A','B','C','D','E','F','S'))) for name,counts in sorted(by_subject.items())])


def add_advanced_sheets(workbook, data):
    for key, title in [('comparisons','Group comparisons'),('bands','Final mark bands'),('subject_coverage','Subject coverage'),('exam_subjects','Exam subject grades')]:
        sheet=workbook.create_sheet(title); rows=data[key]
        if not rows: sheet.append(['No records']); continue
        cols=list(rows[0]); sheet.append(cols)
        for row in rows:
            sheet.append([("'"+row[c] if isinstance(row[c],str) and row[c].startswith(('=','+','-','@')) else row[c]) for c in cols])
        sheet.freeze_panes='A2'; sheet.auto_filter.ref=sheet.dimensions
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width=min(45,max(12,max(len(str(cell.value or '')) for cell in column)+2))
    sheet=workbook.create_sheet('Analysis notes');sheet.append(['Metric','Value']);sheet.append(['Scope','Dashboard filters; summary sheets ignore search and drill-down']);sheet.append(['Complete annual results',data['complete_count']]);sheet.append(['Median annual average',data['median']]);sheet.append(['Paired Term 1 and Term 3 results',data['paired_count']]);sheet.append(['Mean paired change (percentage points)',data['paired_change']]);sheet.column_dimensions['A'].width=48;sheet.column_dimensions['B'].width=70
