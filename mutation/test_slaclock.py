# ai-generated: 100% - boundary and property unit tests for slaclock.py written with Gemini
"""Unit tests for slaclock.py (ITSM Lab 5 Stretch 1)."""

from datetime import datetime, timedelta
import pytest
import slaclock


# ==============================================================================
# 1. priority_of
# ==============================================================================
@pytest.mark.parametrize(
    "impact,urgency,expected_normal,expected_vip",
    [
        (1, 1, "P1", "P1"),
        (1, 2, "P2", "P2"),
        (2, 1, "P2", "P2"),
        (1, 3, "P3", "P2"),
        (2, 2, "P3", "P2"),
        (3, 1, "P3", "P2"),
        (2, 3, "P4", "P2"),
        (3, 2, "P4", "P2"),
        (3, 3, "P4", "P2"),
    ],
)
def test_priority_of_matrix(impact, urgency, expected_normal, expected_vip):
    assert slaclock.priority_of(impact, urgency) == expected_normal
    assert slaclock.priority_of(impact, urgency, False) == expected_normal
    assert slaclock.priority_of(impact, urgency, vip=False) == expected_normal
    assert slaclock.priority_of(impact, urgency, True) == expected_vip
    assert slaclock.priority_of(impact, urgency, vip=True) == expected_vip


@pytest.mark.parametrize(
    "bad_impact,bad_urgency",
    [
        (0, 1),
        (1, 0),
        (4, 1),
        (1, 4),
        (-1, 2),
        (2, -1),
        (True, 1),
        (1, True),
        (False, 2),
        (2, False),
        (1.0, 1),
        (1, 2.0),
        ("1", 1),
        (1, "1"),
        (None, 1),
        (1, None),
    ],
)
def test_priority_of_invalid(bad_impact, bad_urgency):
    with pytest.raises(ValueError):
        slaclock.priority_of(bad_impact, bad_urgency)


# ==============================================================================
# 2. targets
# ==============================================================================
@pytest.mark.parametrize(
    "prio,expected",
    [
        ("P1", (15, 240)),
        ("P2", (60, 480)),
        ("P3", (240, 1440)),
        ("P4", (480, 4320)),
    ],
)
def test_targets_valid(prio, expected):
    assert slaclock.targets(prio) == expected


@pytest.mark.parametrize(
    "bad_prio",
    ["p1", "p2", "p3", "p4", " P1", "P1 ", "P0", "P5", "", "1", "P10"],
)
def test_targets_invalid(bad_prio):
    with pytest.raises(ValueError):
        slaclock.targets(bad_prio)


# ==============================================================================
# 3. sla_state
# ==============================================================================
@pytest.mark.parametrize(
    "elapsed,target,expected",
    [
        (0, 1, "ok"),
        (0, 15, "ok"),
        (11, 15, "ok"),       # 11 / 15 = 73.33% < 75%
        (12, 15, "warning"),  # 12 / 15 = 80% >= 75%
        (15, 15, "warning"),  # 100% is still warning
        (16, 15, "breached"), # > 100% is breached
        (74, 100, "ok"),
        (75, 100, "warning"), # exact 75% boundary
        (76, 100, "warning"),
        (100, 100, "warning"),
        (101, 100, "breached"),
        (2, 4, "ok"),         # 50%
        (3, 4, "warning"),    # exact 75% (3/4)
        (4, 4, "warning"),    # exact 100%
        (5, 4, "breached"),
        (14, 20, "ok"),       # 70%
        (15, 20, "warning"),  # exact 75% (15/20)
        (20, 20, "warning"),
        (21, 20, "breached"),
        (299, 400, "ok"),
        (300, 400, "warning"),
        (1, 1, "warning"),
        (2, 1, "breached"),
    ],
)
def test_sla_state_boundaries(elapsed, target, expected):
    assert slaclock.sla_state(elapsed, target) == expected


@pytest.mark.parametrize(
    "elapsed,target",
    [
        (-1, 10),
        (-5, 1),
        (0, 0),
        (5, 0),
        (0, -1),
        (5, -10),
        (-1, 0),
    ],
)
def test_sla_state_invalid(elapsed, target):
    with pytest.raises(ValueError):
        slaclock.sla_state(elapsed, target)


# ==============================================================================
# 4. is_business_time
# ==============================================================================
def test_is_business_time_weekdays_and_boundaries():
    # 2026-11-16 is Monday (weekday 0), 2026-11-20 is Friday (weekday 4)
    for day_offset in range(5):
        base = datetime(2026, 11, 16) + timedelta(days=day_offset)
        assert slaclock.is_business_time(base.replace(hour=0, minute=0)) is False
        assert slaclock.is_business_time(base.replace(hour=7, minute=59, second=59)) is False
        assert slaclock.is_business_time(base.replace(hour=8, minute=0, second=0)) is True
        assert slaclock.is_business_time(base.replace(hour=8, minute=0, second=59)) is True
        assert slaclock.is_business_time(base.replace(hour=8, minute=1)) is True
        assert slaclock.is_business_time(base.replace(hour=8, minute=30)) is True
        assert slaclock.is_business_time(base.replace(hour=12, minute=30)) is True
        assert slaclock.is_business_time(base.replace(hour=15, minute=30)) is True
        assert slaclock.is_business_time(base.replace(hour=15, minute=59, second=59)) is True
        assert slaclock.is_business_time(base.replace(hour=16, minute=0, second=0)) is False
        assert slaclock.is_business_time(base.replace(hour=16, minute=1)) is False
        assert slaclock.is_business_time(base.replace(hour=16, minute=30)) is False
        assert slaclock.is_business_time(base.replace(hour=23, minute=59)) is False

    # Saturday (day_offset=5) and Sunday (day_offset=6)
    for weekend_offset in (5, 6):
        wday = datetime(2026, 11, 16) + timedelta(days=weekend_offset)
        for hr, mn in [(0, 0), (7, 59), (8, 0), (12, 0), (15, 59), (16, 0), (20, 0)]:
            assert slaclock.is_business_time(wday.replace(hour=hr, minute=mn)) is False


# ==============================================================================
# 5. add_business_minutes
# ==============================================================================
def test_add_business_minutes_zero_and_outside_hours():
    # Inside business hours: 0 minutes returns start (with seconds/microseconds zeroed)
    mon_in = datetime(2026, 11, 16, 10, 15, 45, 999)
    assert slaclock.add_business_minutes(mon_in, 0) == datetime(2026, 11, 16, 10, 15)
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 8, 0), 0) == datetime(2026, 11, 16, 8, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 15, 59), 0) == datetime(2026, 11, 16, 15, 59)

    # Before opening on Monday -> moves to 08:00 Monday
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 7, 59), 0) == datetime(2026, 11, 16, 8, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 7, 30), 15) == datetime(2026, 11, 16, 8, 15)

    # Exactly at closing (16:00) and after closing (16:30, 17:15) on Monday -> moves to Tuesday 08:00
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 16, 0), 0) == datetime(2026, 11, 17, 8, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 16, 0), 30) == datetime(2026, 11, 17, 8, 30)
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 16, 30), 0) == datetime(2026, 11, 17, 8, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 17, 15), 30) == datetime(2026, 11, 17, 8, 30)

    # Friday at 16:00 and 18:00 -> moves to Monday 08:00
    assert slaclock.add_business_minutes(datetime(2026, 11, 20, 16, 0), 0) == datetime(2026, 11, 23, 8, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 20, 18, 0), 15) == datetime(2026, 11, 23, 8, 15)
    assert slaclock.add_business_minutes(datetime(2026, 11, 21, 12, 0), 0) == datetime(2026, 11, 23, 8, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 22, 12, 0), 60) == datetime(2026, 11, 23, 9, 0)


def test_add_business_minutes_closing_and_multiday():
    # Ending exactly at closing (16:00) stays at 16:00 that day!
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 8, 0), 480) == datetime(2026, 11, 16, 16, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 14, 0), 120) == datetime(2026, 11, 16, 16, 0)
    # 1 minute past closing rolls to 08:01 next business day
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 8, 0), 481) == datetime(2026, 11, 17, 8, 1)
    assert slaclock.add_business_minutes(datetime(2026, 11, 20, 14, 0), 120) == datetime(2026, 11, 20, 16, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 20, 14, 0), 121) == datetime(2026, 11, 23, 8, 1)
    # Full week (5 * 480 = 2400 minutes) from Monday 08:00 ends Friday 16:00
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 8, 0), 2400) == datetime(2026, 11, 20, 16, 0)
    assert slaclock.add_business_minutes(datetime(2026, 11, 16, 8, 0), 2401) == datetime(2026, 11, 23, 8, 1)


def test_add_business_minutes_errors_and_max_days():
    with pytest.raises(ValueError):
        slaclock.add_business_minutes(datetime(2026, 11, 16, 9, 0), -1)

    # Test exact 366 calendar day boundary
    start = datetime(2026, 1, 5, 8, 0)  # Monday
    end_366 = start + timedelta(days=366, hours=8)  # Wednesday 2027-01-06 16:00 (exactly 366 days after start's date)
    exact_mins = slaclock.business_minutes_between(start, end_366)
    assert slaclock.add_business_minutes(start, exact_mins) == end_366
    with pytest.raises(ValueError):
        slaclock.add_business_minutes(start, exact_mins + 1)


# ==============================================================================
# 6. business_minutes_between
# ==============================================================================
def test_business_minutes_between_cases():
    mon = datetime(2026, 11, 16, 10, 0)
    assert slaclock.business_minutes_between(mon, mon) == 0
    # Seconds ignored even when start.second > end.second on same minute
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 16, 10, 0, 55),
        datetime(2026, 11, 16, 10, 0, 10),
    ) == 0

    # Strictly before opening (finish < opening) and strictly after closing (begin > closing)
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 16, 6, 0),
        datetime(2026, 11, 16, 7, 0),
    ) == 0
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 16, 6, 0),
        datetime(2026, 11, 16, 8, 0),
    ) == 0
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 16, 7, 0),
        datetime(2026, 11, 16, 9, 30),
    ) == 90
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 16, 6, 0),
        datetime(2026, 11, 16, 18, 0),
    ) == 480
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 16, 16, 0),
        datetime(2026, 11, 16, 20, 0),
    ) == 0
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 16, 17, 0),
        datetime(2026, 11, 16, 19, 0),
    ) == 0
    # Monday after closing (17:00) to Wednesday before opening (07:00) = only Tuesday's 480 minutes
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 16, 17, 0),
        datetime(2026, 11, 18, 7, 0),
    ) == 480

    # Across weekend
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 20, 15, 0),
        datetime(2026, 11, 23, 9, 30),
    ) == 150
    assert slaclock.business_minutes_between(
        datetime(2026, 11, 21, 8, 0),
        datetime(2026, 11, 22, 16, 0),
    ) == 0

    # Roundtrip consistency with add_business_minutes
    for m in (0, 1, 15, 60, 120, 480, 481, 960, 2400, 2500):
        due = slaclock.add_business_minutes(datetime(2026, 11, 16, 9, 15), m)
        assert slaclock.business_minutes_between(datetime(2026, 11, 16, 9, 15), due) == m


def test_business_minutes_between_errors_and_max_days():
    with pytest.raises(ValueError):
        slaclock.business_minutes_between(
            datetime(2026, 11, 16, 10, 1),
            datetime(2026, 11, 16, 10, 0),
        )

    start = datetime(2026, 1, 5, 8, 0)
    # 366 calendar days apart is allowed
    end_ok = datetime(2026, 1, 5, 23, 0) + timedelta(days=366)
    assert slaclock.business_minutes_between(start, end_ok) > 0
    # 367 calendar days apart raises ValueError
    end_too_far = datetime(2026, 1, 5, 0, 0) + timedelta(days=367)
    with pytest.raises(ValueError):
        slaclock.business_minutes_between(start, end_too_far)


# ==============================================================================
# 7. escalation_tier
# ==============================================================================
@pytest.mark.parametrize(
    "priority,breached,reopens,expected",
    [
        # Not breached, reopens < 2
        ("P1", False, 0, 1),
        ("P1", False, 1, 1),
        ("P2", False, 0, 1),
        ("P2", False, 1, 1),
        ("P3", False, 0, 0),
        ("P3", False, 1, 0),
        ("P4", False, 0, 0),
        ("P4", False, 1, 0),
        # Not breached, reopens >= 2
        ("P1", False, 2, 2),
        ("P1", False, 5, 2),
        ("P2", False, 2, 2),
        ("P3", False, 2, 1),
        ("P3", False, 4, 1),
        ("P4", False, 2, 1),
        # Breached, reopens < 2 (P1 gets +2, others get +1)
        ("P1", True, 0, 3),
        ("P1", True, 1, 3),
        ("P2", True, 0, 2),
        ("P2", True, 1, 2),
        ("P3", True, 0, 1),
        ("P3", True, 1, 1),
        ("P4", True, 0, 1),
        ("P4", True, 1, 1),
        # Breached, reopens >= 2 (capped at 3)
        ("P1", True, 2, 3),
        ("P2", True, 2, 3),
        ("P2", True, 5, 3),
        ("P3", True, 2, 2),
        ("P4", True, 2, 2),
    ],
)
def test_escalation_tier_valid(priority, breached, reopens, expected):
    assert slaclock.escalation_tier(priority, breached, reopens) == expected


@pytest.mark.parametrize(
    "priority,breached,reopens",
    [
        ("P0", False, 0),
        ("P5", False, 0),
        ("p1", True, 0),
        ("", False, 0),
        ("P1", False, -1),
        ("P3", True, -2),
    ],
)
def test_escalation_tier_invalid(priority, breached, reopens):
    with pytest.raises(ValueError):
        slaclock.escalation_tier(priority, breached, reopens)


# ==============================================================================
# 8. parse_duration
# ==============================================================================
@pytest.mark.parametrize(
    "text,expected",
    [
        ("1m", 1),
        ("59m", 59),
        ("60m", 60),
        ("90m", 90),
        ("0h60m", 60),
        ("0d60m", 60),
        ("0d0h90m", 90),
        ("1h", 60),
        ("4h", 240),
        ("1h0m", 60),
        ("1h1m", 61),
        ("1h30m", 90),
        ("1h59m", 119),
        ("0d1h59m", 119),
        ("1d", 1440),
        ("2d", 2880),
        ("1d0h", 1440),
        ("1d4h", 1680),
        ("1d0h5m", 1445),
        ("1d59m", 1499),
        ("2d3h45m", 3105),
        ("  90m  ", 90),
        ("\t1h30m\n", 90),
    ],
)
def test_parse_duration_valid(text, expected):
    assert slaclock.parse_duration(text) == expected


@pytest.mark.parametrize(
    "bad_text",
    [
        "",
        "   ",
        "0m",
        "0h",
        "0d",
        "0d0h0m",
        "1h60m",
        "1h61m",
        "1d60m",
        "1d0h60m",
        "0d1h60m",
        "2d90m",
        "1.5h",
        "30m1h",
        "1h1d",
        "1m1d",
        "-5m",
        "-1h",
        "-1d",
        "1 h",
        "1d 2h",
        "1h 30m",
        "1H",
        "30M",
        "1D",
        "1h30",
        "90",
        "abc",
        "1h2h",
        "1d2d",
        "10m20m",
    ],
)
def test_parse_duration_invalid(bad_text):
    with pytest.raises(ValueError):
        slaclock.parse_duration(bad_text)
