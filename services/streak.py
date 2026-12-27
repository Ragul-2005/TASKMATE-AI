from datetime import date, datetime, timedelta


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


def build_streak_summary(tasks, today=None):
    today = today or date.today()
    if isinstance(today, datetime):
        today = today.date()

    active_dates = {
        completed_date
        for task in tasks
        for completed_date in [_normalize_date(task.get("completed_at"))]
        if completed_date is not None
    }

    longest_streak = 0
    running_streak = 0
    previous_date = None
    for active_date in sorted(active_dates):
        if previous_date is None or active_date == previous_date + timedelta(days=1):
            running_streak += 1
        else:
            running_streak = 1
        longest_streak = max(longest_streak, running_streak)
        previous_date = active_date

    current_streak = 0
    cursor = today
    if cursor not in active_dates:
        cursor -= timedelta(days=1)
    while cursor in active_dates:
        current_streak += 1
        cursor -= timedelta(days=1)

    return {
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "active_dates": sorted(
            active_date.isoformat() for active_date in active_dates
        ),
    }
