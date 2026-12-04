"""Deterministic, evidence-based narratives; no external model or student identifiers."""
RECOMMENDATIONS = {
 'attendance': 'Review attendance recording completeness and investigate barriers in lower recorded-attendance levels with school staff before choosing interventions.',
 'family': 'Review recording completeness and discuss attendance barriers with the relevant family teams; avoid drawing conclusions about individual students from cohort aggregates.',
 'curriculum': 'Review topic plans and progress records for lower-completion levels, taking the term schedule into account. Agree on realistic follow-up milestones with teachers.',
 'department': 'Review incomplete actions, their deadlines and responsible teams. Confirm the reporting period and agreed targets before judging departmental performance.',
 'clinic': 'Check reporting completeness and investigate changes in visit volume with Healthy Living staff. Consider staffing and supplies after checking demand; visits alone do not measure illness prevalence.',
 'public_health': 'Review the recorded activity mix against the public health work plan and check whether missing categories reflect missing reporting.',
 'leap': 'Review participation alongside program capacity and student preferences. Check for students without registrations before changing program provision.',
 'leap_attendance': 'Review recording completeness and participation barriers with program leaders, especially in lower recorded-attendance categories.',
 'alumni': 'Check alumni follow-up coverage and update missing employment records before drawing conclusions about employment outcomes.',
 'gender': 'Verify unknown gender records and review enrollment distribution alongside approved institutional planning targets; the distribution alone does not establish inequity.',
 'crc': 'Review the recorded activity mix against CRC priorities and verify whether reporting is complete before reallocating resources.',
}
def narrative(key, data):
    rows = data.get('rows') or []
    if not rows:
        return {'summary':'No matching data is available for this report; no performance conclusion can be supported.', 'findings':[], 'recommendations':['Verify reporting coverage, the selected period and applicable records before making a decision.'], 'limitations':data.get('message','')}
    unit=data.get('unit','')
    def fmt(v): return f'{v:g}%' if unit=='%' else f'{v:g} {unit}'
    hi=max(r['value'] for r in rows); lo=min(r['value'] for r in rows)
    def labels(v):
        names=[str(r['label']) for r in rows if r['value']==v]
        return ', '.join(names[:5]) + (f' and {len(names)-5} others' if len(names)>5 else '')
    findings=[]
    if len(rows)==1: findings.append(f"{rows[0]['label']}: {fmt(hi)}. Only one category is recorded; comparison is not possible.")
    elif hi==lo: findings.append(f'All {len(rows)} recorded categories have the same value: {fmt(hi)}.')
    else:
        findings.extend([f'Highest recorded value: {labels(hi)} — {fmt(hi)}.',f'Lowest recorded value: {labels(lo)} — {fmt(lo)}.',f'Difference between highest and lowest: {hi-lo:.1f} percentage points.' if unit=='%' else f'Difference between highest and lowest: {fmt(hi-lo)}.'])
    if data.get('attendance_total'):
        total=data['attendance_total']
        findings.append(f"Overall unique-student attendance: {total['value']}% ({total['numerator']}/{total['denominator']} students).")
    elif unit=='%' and all(isinstance(r.get('denominator'),int) and isinstance(r.get('numerator'),int) for r in rows):
        den=sum(r['denominator'] for r in rows); num=sum(r['numerator'] for r in rows)
        if den: findings.append(f'Combined recorded rate: {100*num/den:.1f}% ({num:,} of {den:,} records or planned items, as defined in the methodology).')
    if key in {'gender','clinic','public_health','crc'}:
        findings.append(f'Total across displayed categories: {fmt(sum(r["value"] for r in rows))}.')
    if key=='clinic' and len(rows)>1:
        findings.append('Monthly counts may cover partial months; differences are not necessarily changes in underlying demand.')
    return {'summary':f'{data["title"]} covers {len(rows)} recorded categories for {data["period"]}. '+findings[0], 'findings':findings, 'recommendations':[RECOMMENDATIONS[key]], 'limitations':data.get('message','')+' These figures are descriptive and do not establish causes. Recommendations are suggested review actions, not confirmed diagnoses or policy decisions.'}
