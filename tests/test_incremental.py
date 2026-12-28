"""Tests for incremental ingestion planning."""

from datetime import UTC, date, datetime, timedelta

import pytest

from airsense.orchestration.incremental import (
    find_missing_dates,
    group_missing_dates,
    stable_end_date,
)


def hourly_timestamps(day: date) -> list[datetime]:
    """Generate a complete UTC day."""
    start = datetime.combine(
        day,
        datetime.min.time(),
        tzinfo=UTC,
    )

    return [start + timedelta(hours=hour) for hour in range(24)]


def test_complete_day():
    day = date(2024, 1, 1)

    assert (
        find_missing_dates(
            hourly_timestamps(day),
            day,
            day,
        )
        == []
    )


def test_missing_hour():
    day = date(2024, 1, 1)

    timestamps = hourly_timestamps(day)
    timestamps.pop(10)

    assert find_missing_dates(
        timestamps,
        day,
        day,
    ) == [day]


def test_empty_database():
    assert find_missing_dates(
        [],
        date(2024, 1, 1),
        date(2024, 1, 3),
    ) == [
        date(2024, 1, 1),
        date(2024, 1, 2),
        date(2024, 1, 3),
    ]


def test_internal_gap():
    first = date(2024, 1, 1)
    last = date(2024, 1, 3)

    timestamps = hourly_timestamps(first) + hourly_timestamps(last)

    assert find_missing_dates(
        timestamps,
        first,
        last,
    ) == [date(2024, 1, 2)]


def test_duplicate_does_not_hide_gap():
    day = date(2024, 1, 1)

    timestamps = hourly_timestamps(day)
    timestamps.pop(5)
    timestamps.append(timestamps[0])

    assert find_missing_dates(
        timestamps,
        day,
        day,
    ) == [day]


def test_leap_day():
    day = date(2024, 2, 29)

    assert (
        find_missing_dates(
            hourly_timestamps(day),
            day,
            day,
        )
        == []
    )


def test_invalid_date_range():
    with pytest.raises(ValueError):
        find_missing_dates(
            [],
            date(2024, 1, 2),
            date(2024, 1, 1),
        )


def test_naive_timestamp_rejected():
    with pytest.raises(ValueError):
        find_missing_dates(
            [datetime(2024, 1, 1)],
            date(2024, 1, 1),
            date(2024, 1, 1),
        )


def test_empty_chunk_plan():
    assert group_missing_dates([]) == []


def test_consecutive_dates():
    assert group_missing_dates(
        [
            date(2024, 1, 1),
            date(2024, 1, 2),
            date(2024, 1, 3),
        ]
    ) == [("2024-01-01", "2024-01-03")]


def test_discontinuous_dates():
    assert group_missing_dates(
        [
            date(2024, 1, 1),
            date(2024, 1, 3),
        ]
    ) == [
        ("2024-01-01", "2024-01-01"),
        ("2024-01-03", "2024-01-03"),
    ]


def test_chunk_length_limit():
    dates = [date(2024, 1, 1) + timedelta(days=index) for index in range(35)]

    assert group_missing_dates(dates) == [
        ("2024-01-01", "2024-01-31"),
        ("2024-02-01", "2024-02-04"),
    ]


def test_unsorted_duplicate_dates():
    assert group_missing_dates(
        [
            date(2024, 1, 2),
            date(2024, 1, 1),
            date(2024, 1, 2),
        ]
    ) == [("2024-01-01", "2024-01-02")]


def test_invalid_chunk_length():
    with pytest.raises(ValueError):
        group_missing_dates([], max_chunk_days=0)


def test_invalid_availability_lag():
    with pytest.raises(ValueError):
        stable_end_date(0)


def test_availability_cutoff():
    expected = datetime.now(UTC).date() - timedelta(days=10)

    assert stable_end_date(10) == expected
