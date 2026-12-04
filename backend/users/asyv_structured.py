
# Phase 18 structured tables
def gender_counts(records):
    # Each record is (student identity, recorded gender). Unknown remains visible.
    groups={}
    for identity,gender in records:
        g=str(gender or '').strip().casefold()
        groups.setdefault(identity,set()).add('boys' if g in ('m','male') else 'girls' if g in ('f','female') else 'unknown')
    counts=dict(boys=0,girls=0,unknown=0,total=len(groups))
    for values in groups.values():
        counts[next(iter(values)) if len(values)==1 else 'unknown']+=1
    return counts

def structured(columns, records):
    return {'columns':[{'key':key,'label':label} for key,label in columns], 'records':records}

# Phase 18.1 totals and names
def append_total(table, counts, label_key):
    if table is not None:
        table['records'].append(dict({label_key:'Grand total (distinct students)'}, **counts))
    return table

def family_totals(records):
    return {k:sum(row[k] for row in records) for k in ('boys','girls','unknown','total')}
