"""Constants for the unofficial DEWA integration."""

from datetime import timedelta, timezone

DOMAIN = "dewa"

CONF_ACCOUNT = "account"
CONF_PREMISE = "premise"

ELECTRICITY = "electricity"
WATER = "water"
UTILITIES = (ELECTRICITY, WATER)

# DEWA days are Dubai days, whatever time zone Home Assistant uses.
# The UAE has no daylight saving time, so a fixed offset is correct.
DUBAI = timezone(timedelta(hours=4), "Asia/Dubai")

# Daily fetch at 06:00 plus a fixed per-installation offset of 0-29 minutes.
FETCH_HOUR = 6
FETCH_SPREAD_MINUTES = 30
# Wait between attempts when DEWA fails or yesterday is not published yet.
RETRY_INTERVAL = timedelta(hours=2)
# Shortest time between a press of the button and the fetch before it.
MANUAL_FETCH_PAUSE = timedelta(minutes=15)
# How far back the first run goes (never before the move-in date).
BACKFILL_MONTHS = 12
# A message appears under Repairs when DEWA could not be read for this long.
FETCH_FAILED_LIMIT = timedelta(days=2)
# DEWA can be read but publishes nothing new: one or two days are normal.
NOT_PUBLISHED_LIMIT = timedelta(days=5)
ISSUES_URL = "https://github.com/nibormai/ha-dewa/issues"
