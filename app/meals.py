"""Which meal it is, by the clock in India."""
from datetime import timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30))

# (first hour, meal). Before 6 in the morning it is still late night.
MEALS = [(6, "breakfast"), (11, "lunch"), (16, "snacks"), (19, "dinner"), (23, "late night")]


def meal_at(moment):
    hour = moment.astimezone(INDIA).hour
    return next((meal for first_hour, meal in reversed(MEALS) if hour >= first_hour), "late night")
