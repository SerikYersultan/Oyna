def effective_rate(facility, local_start, rules=None):
    minute = local_start.hour * 60 + local_start.minute
    day = local_start.date()
    if rules is None:
        rules = facility.rates.filter(weekday=day.weekday(), enabled=True)
    rule = max(
        (
            rule
            for rule in rules
            if rule.start_minute <= minute < rule.end_minute
            and (rule.effective_from is None or rule.effective_from <= day)
            and (rule.effective_through is None or day <= rule.effective_through)
        ),
        key=lambda row: row.priority,
        default=None,
    )
    return (rule.hourly_price_kzt, rule) if rule else (facility.hourly_price_kzt, None)
