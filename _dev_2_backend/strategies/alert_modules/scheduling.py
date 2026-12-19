from calendar import monthrange
from datetime import datetime, timedelta

import pytz

from strategies.alert_modules.constants import ALERT_SCHEDULED_TIME_MODES


def alert_normalize_scheduled_time_mode(raw_mode):
    mode = str(raw_mode or 'ONCE').strip().upper()
    return mode if mode in ALERT_SCHEDULED_TIME_MODES else 'ONCE'


def alert_parse_scheduled_int(raw_value, min_value, max_value):
    try:
        value = int(str(raw_value).strip())
    except (TypeError, ValueError):
        return None
    if value < min_value or value > max_value:
        return None
    return value


def alert_get_scheduled_timezone(raw_timezone):
    timezone_name = str(raw_timezone or '').strip() or 'UTC'
    return pytz.timezone(timezone_name)


def alert_add_months(year, month, offset):
    month_index = (year * 12) + (month - 1) + offset
    return month_index // 12, (month_index % 12) + 1


def alert_build_scheduled_local_candidate(timezone_info, year, month, day, hour, minute):
    try:
        _ = monthrange(year, month)
        naive = datetime(year, month, day, hour, minute, 0, 0)
    except ValueError:
        return None
    try:
        return timezone_info.localize(naive, is_dst=None)
    except pytz.NonExistentTimeError:
        return None
    except pytz.AmbiguousTimeError:
        return timezone_info.localize(naive, is_dst=False)


def alert_resolve_next_scheduled_timestamp(
    mode,
    hour,
    minute,
    timezone_info,
    after_ts,
    *,
    month=None,
    day=None,
):
    utc_now = datetime.fromtimestamp(after_ts, pytz.UTC)
    local_now = utc_now.astimezone(timezone_info)

    if mode == 'HOURLY_MINUTE':
        base = local_now.replace(second=0, microsecond=0)
        for hour_offset in range(48):
            probe = timezone_info.normalize(base + timedelta(hours=hour_offset))
            candidate = alert_build_scheduled_local_candidate(
                timezone_info,
                probe.year,
                probe.month,
                probe.day,
                probe.hour,
                minute,
            )
            if candidate and candidate.timestamp() > after_ts:
                return candidate.timestamp()
        return None

    if mode == 'DAILY_TIME':
        base_date = local_now.date()
        for day_offset in range(370):
            probe_date = base_date + timedelta(days=day_offset)
            candidate = alert_build_scheduled_local_candidate(
                timezone_info,
                probe_date.year,
                probe_date.month,
                probe_date.day,
                hour,
                minute,
            )
            if candidate and candidate.timestamp() > after_ts:
                return candidate.timestamp()
        return None

    if mode == 'MONTHLY_DAY_TIME':
        if day is None:
            return None
        for month_offset in range(240):
            candidate_year, candidate_month = alert_add_months(
                local_now.year,
                local_now.month,
                month_offset,
            )
            candidate = alert_build_scheduled_local_candidate(
                timezone_info,
                candidate_year,
                candidate_month,
                day,
                hour,
                minute,
            )
            if candidate and candidate.timestamp() > after_ts:
                return candidate.timestamp()
        return None

    if mode == 'YEARLY_DATE_TIME':
        if month is None or day is None:
            return None
        for year_offset in range(401):
            candidate = alert_build_scheduled_local_candidate(
                timezone_info,
                local_now.year + year_offset,
                month,
                day,
                hour,
                minute,
            )
            if candidate and candidate.timestamp() > after_ts:
                return candidate.timestamp()
        return None

    return None
