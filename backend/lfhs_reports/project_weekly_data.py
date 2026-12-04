def project_update_data(r):
    w=r.weekly_report
    return dict(id=r.pk, title=r.project_list.title, status=r.status, description=r.description,
                created_at=r.created_at, updated_at=r.updated_at, week_start=w.week_start if w else None,
                teacher=w.teacher.names if w else None, expected_count=r.expected_count,
                completed_count=r.completed_count, count_unit=r.project_list.count_unit,
                challenges=r.challenges, next_steps=r.next_steps)
