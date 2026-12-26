from datetime import date, datetime, timedelta


PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


def _normalize_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _task_sort_key(task):
    deadline = _normalize_date(task.get("deadline"))
    return (
        PRIORITY_RANK.get(task.get("priority"), 2),
        deadline or date.max,
        task.get("estimated_minutes", 30),
        str(task.get("id", "")),
    )


def build_reschedule_plan(
    tasks,
    available_minutes_per_day,
    horizon_days,
    today=None,
):
    today = today or date.today()
    if isinstance(today, datetime):
        today = today.date()

    overdue_tasks = []
    for task in tasks:
        if task.get("completed"):
            continue
        deadline = _normalize_date(task.get("deadline"))
        if deadline is not None and deadline < today:
            overdue_tasks.append(task)

    overdue_tasks.sort(key=_task_sort_key)
    daily_usage = [0] * horizon_days
    proposals = []
    unscheduled = []

    for task in overdue_tasks:
        remaining_minutes = int(task.get("estimated_minutes", 30))
        first_day = None
        finish_day = None
        day_index = 0
        trial_usage = daily_usage.copy()

        while remaining_minutes > 0 and day_index < horizon_days:
            capacity = available_minutes_per_day - trial_usage[day_index]
            if capacity <= 0:
                day_index += 1
                continue

            if first_day is None:
                first_day = day_index

            allocated = min(remaining_minutes, capacity)
            trial_usage[day_index] += allocated
            remaining_minutes -= allocated
            finish_day = day_index

            if remaining_minutes > 0:
                day_index += 1

        if remaining_minutes > 0:
            unscheduled.append(
                {
                    "id": task["id"],
                    "title": task["title"],
                    "reason": (
                        "The task cannot fit within the selected time horizon."
                    ),
                }
            )
            continue

        daily_usage = trial_usage
        current_deadline = _normalize_date(task.get("deadline"))
        scheduled_date = today + timedelta(days=first_day)
        suggested_deadline = today + timedelta(days=finish_day)
        proposals.append(
            {
                "id": task["id"],
                "title": task["title"],
                "priority": task.get("priority", "medium"),
                "estimated_minutes": task.get("estimated_minutes", 30),
                "current_deadline": current_deadline.isoformat(),
                "scheduled_date": scheduled_date.isoformat(),
                "suggested_deadline": suggested_deadline.isoformat(),
                "reason": (
                    "Overdue task placed by priority and available daily time."
                ),
            }
        )

    return {
        "summary": (
            f"Prepared {len(proposals)} reschedule "
            f"{'proposal' if len(proposals) == 1 else 'proposals'}."
        ),
        "available_minutes_per_day": available_minutes_per_day,
        "horizon_days": horizon_days,
        "proposals": proposals,
        "unscheduled": unscheduled,
    }
