"""Daily fetch, local storage and statistics for DEWA consumption."""

from __future__ import annotations

import asyncio
import logging
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import DewaAuthError, DewaClient, DewaError
from .const import (
    BACKFILL_MONTHS,
    CONF_ACCOUNT,
    CONF_PREMISE,
    DOMAIN,
    DUBAI,
    ELECTRICITY,
    FETCH_FAILED_LIMIT,
    FETCH_HOUR,
    FETCH_SPREAD_MINUTES,
    ISSUES_URL,
    MANUAL_FETCH_PAUSE,
    NOT_PUBLISHED_LIMIT,
    RETRY_INTERVAL,
    UTILITIES,
)

_LOGGER = logging.getLogger(__name__)
_REQUEST_PAUSE = 0.5

type DewaConfigEntry = ConfigEntry[DewaCoordinator]


@dataclass
class DewaData:
    """All stored daily values, and the day the sensors describe."""

    day: date
    utilities: tuple[str, ...]
    daily: dict[str, dict[date, float]] = field(default_factory=dict)

    def yesterday(self, utility: str) -> float | None:
        """Return the consumption of the described day."""
        return self.daily.get(utility, {}).get(self.day)

    def month(self, utility: str) -> float | None:
        """Return the consumption of the month the described day is in."""
        return self._sum(utility, self.day.year, self.day.month)

    def last_month(self, utility: str) -> float | None:
        """Return the consumption of the month before that."""
        previous = self.day.replace(day=1) - timedelta(days=1)
        return self._sum(utility, previous.year, previous.month)

    def total(self, utility: str) -> float | None:
        """Return the consumption of all stored days."""
        values = self.daily.get(utility)
        return round(sum(values.values()), 3) if values else None

    def last_day_of(self, utility: str) -> date | None:
        """Return the newest day this utility has a value for."""
        return max(self.daily.get(utility) or [None])

    def last_day(self) -> date | None:
        """Return the newest day that every utility has a value for."""
        newest = [self.last_day_of(u) for u in self.utilities]
        return None if None in newest else min(newest, default=None)

    def complete(self) -> bool:
        """Return whether every utility has a value for the described day."""
        return all(self.yesterday(u) is not None for u in self.utilities)

    def _sum(self, utility: str, year: int, month: int) -> float | None:
        values = [
            value
            for day, value in self.daily.get(utility, {}).items()
            if (day.year, day.month) == (year, month)
        ]
        return round(sum(values), 3) if values else None


class DewaCoordinator(DataUpdateCoordinator[DewaData]):
    """Fetch once a day and keep every daily value locally."""

    config_entry: DewaConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: DewaConfigEntry, client: DewaClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=RETRY_INTERVAL,
        )
        self.account: str = entry.data[CONF_ACCOUNT]
        self._premise: str = entry.data[CONF_PREMISE]
        self._client = client
        self._store: Store[dict] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._minute = zlib.crc32(entry.entry_id.encode()) % FETCH_SPREAD_MINUTES
        self._utilities: tuple[str, ...] = UTILITIES
        self._move_in: date | None = None
        self._daily: dict[str, dict[date, float]] = {u: {} for u in UTILITIES}
        self._start_from_store = False
        self._last_attempt: datetime | None = None
        self._password_rejected = False
        self._last_success = dt_util.utcnow()
        self.fetch_failed = False

    async def async_fetch_now(self) -> None:
        """Fetch because the user asked for it, but only if it makes sense.

        Every fetch is a login at DEWA. So there is none when everything is
        stored already, right after another fetch, or with a rejected password.
        """
        if self._password_rejected:
            raise _error("password_rejected")
        if self._data(_yesterday()).complete():
            raise _error("nothing_to_fetch")
        now = dt_util.utcnow()
        if self._last_attempt and now - self._last_attempt < MANUAL_FETCH_PAUSE:
            wait = MANUAL_FETCH_PAUSE - (now - self._last_attempt)
            raise _error("too_soon", minutes=str(-(-wait // timedelta(minutes=1))))
        # Set before the first await, so that a second press is turned away.
        self._last_attempt = now
        await self.async_refresh()
        if self._password_rejected:
            raise _error("password_rejected")
        if not self.last_update_success:
            raise _error("fetch_failed")
        if not self.data.complete():
            raise _error("not_published")

    async def async_load(self) -> None:
        """Load the values stored by earlier runs."""
        if not (stored := await self._store.async_load()):
            return
        self._utilities = tuple(stored["utilities"])
        self._move_in = (
            date.fromisoformat(stored["move_in"]) if stored["move_in"] else None
        )
        if last_success := stored.get("last_success"):
            self._last_success = datetime.fromisoformat(last_success)
        for utility, values in stored["daily"].items():
            self._daily[utility] = {
                date.fromisoformat(day): value for day, value in values.items()
            }
        self._start_from_store = True

    async def _async_update_data(self) -> DewaData:
        yesterday = _yesterday()
        if self._start_from_store:
            # A restart of Home Assistant must not cause another login.
            self._start_from_store = False
            data = self._data(yesterday)
            if data.complete():
                self._plan_next(complete=True)
                self._report_missing_data(data)
                return data

        self._plan_next(complete=False)
        self._last_attempt = dt_util.utcnow()
        try:
            await self._async_fetch(yesterday)
        except DewaAuthError as err:
            # Stops all further attempts until the user enters a new password,
            # so a wrong password cannot lock the DEWA account.
            self._password_rejected = True
            self.fetch_failed = True
            raise ConfigEntryAuthFailed(str(err)) from err
        except DewaError as err:
            self.fetch_failed = True
            self._report_missing_data(self._data(yesterday))
            if self.data is None:
                # Failing here during startup would make Home Assistant repeat
                # the setup, and with it the login, every minute or so.
                _LOGGER.warning("DEWA fetch failed, next try later: %s", err)
                return self._data(yesterday)
            raise UpdateFailed(str(err)) from err

        self.fetch_failed = False
        self._last_success = dt_util.utcnow()
        await self._store.async_save(
            {
                "last_success": self._last_success.isoformat(),
                "utilities": list(self._utilities),
                "move_in": self._move_in.isoformat() if self._move_in else None,
                "daily": {
                    utility: {day.isoformat(): v for day, v in sorted(values.items())}
                    for utility, values in self._daily.items()
                },
            }
        )
        self._write_statistics()
        data = self._data(yesterday)
        self._plan_next(complete=data.complete())
        self._report_missing_data(data)
        return data

    def _report_missing_data(self, data: DewaData) -> None:
        """Show a message under Repairs, but only if something is wrong.

        DEWA often publishes a day late, water later than electricity. As long
        as the website can be read, that is no problem of this integration.
        """
        last_day = data.last_day()
        issue_id = missing_data_issue_id(self.config_entry)
        if self.fetch_failed:
            if dt_util.utcnow() - self._last_success < FETCH_FAILED_LIMIT:
                return
            key, severity = "fetch_failed", ir.IssueSeverity.ERROR
        else:
            newest = last_day or self._move_in or data.day
            if data.day - newest < NOT_PUBLISHED_LIMIT:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                return
            key, severity = "not_published", ir.IssueSeverity.WARNING
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            learn_more_url=ISSUES_URL,
            severity=severity,
            translation_key=key,
            translation_placeholders={
                "account": self.account,
                "last_day": last_day.isoformat() if last_day else "-",
            },
        )

    def _data(self, yesterday: date) -> DewaData:
        return DewaData(
            yesterday, self._utilities, {u: dict(v) for u, v in self._daily.items()}
        )

    async def _async_fetch(self, yesterday: date) -> None:
        await self._client.async_login()
        info = await self._client.async_meter_info(self.account)
        if info.utilities:
            self._utilities = info.utilities
        # DEWA returns the values of the premise, including those of earlier
        # tenants. Nothing from before the move-in date may be kept.
        self._move_in = info.move_in or self._move_in
        earliest = self._move_in or yesterday
        errors: dict[str, DewaError] = {}

        for utility in self._utilities:
            for year, month in self._months(utility, earliest, yesterday):
                try:
                    values = await self._client.async_month(
                        self._premise, utility, year, month
                    )
                except DewaError as err:
                    if (year, month) == (yesterday.year, yesterday.month):
                        errors[utility] = err
                    _LOGGER.debug("No %s data for %s-%02d", utility, year, month)
                    continue
                self._daily[utility].update(
                    {
                        day: value
                        for day, value in values.items()
                        if earliest <= day <= yesterday
                    }
                )
                await asyncio.sleep(_REQUEST_PAUSE)

        # One utility without data must not hold back the other one.
        if errors and len(errors) == len(self._utilities):
            raise next(iter(errors.values()))

    def _months(
        self, utility: str, earliest: date, yesterday: date
    ) -> list[tuple[int, int]]:
        """Return the months to read, newest first.

        Always the current month and, so that late values and corrections are
        picked up, the month before. After a longer outage or on the first run,
        everything since the last stored day.
        """
        known = self._daily[utility]
        start = max(known) if known else earliest
        start = min(start, yesterday.replace(day=1) - timedelta(days=1))
        start = max(start, earliest)
        months = []
        year, month = yesterday.year, yesterday.month
        while (year, month) >= (start.year, start.month):
            months.append((year, month))
            year, month = (year - 1, 12) if month == 1 else (year, month - 1)
        return months[:BACKFILL_MONTHS]

    def _plan_next(self, *, complete: bool) -> None:
        """Wait until tomorrow morning, or retry sooner if values are missing."""
        now = dt_util.utcnow().astimezone(DUBAI)
        target = now.replace(
            hour=FETCH_HOUR, minute=self._minute, second=0, microsecond=0
        )
        if target <= now:
            target += timedelta(days=1)
        wait = target - now
        self.update_interval = wait if complete else min(wait, RETRY_INTERVAL)

    def _write_statistics(self) -> None:
        """Book each value on the day it was used, for the energy dashboard."""
        for utility in self._utilities:
            total = 0.0
            rows: list[StatisticData] = []
            for day, value in sorted(self._daily[utility].items()):
                total += value
                rows.append(
                    StatisticData(
                        start=datetime(day.year, day.month, day.day, tzinfo=DUBAI),
                        state=value,
                        sum=round(total, 3),
                    )
                )
            if not rows:
                continue
            electricity = utility == ELECTRICITY
            async_add_external_statistics(
                self.hass,
                StatisticMetaData(
                    mean_type=StatisticMeanType.NONE,
                    has_sum=True,
                    name=f"DEWA {utility} {self.account}",
                    source=DOMAIN,
                    statistic_id=f"{DOMAIN}:{utility}_{self.account}",
                    unit_class="energy" if electricity else "volume",
                    unit_of_measurement=(
                        UnitOfEnergy.KILO_WATT_HOUR
                        if electricity
                        else UnitOfVolume.CUBIC_METERS
                    ),
                ),
                rows,
            )


def missing_data_issue_id(entry: ConfigEntry) -> str:
    """Return the ID of the message about missing data."""
    return f"missing_data_{entry.entry_id}"


def _error(key: str, **placeholders: str) -> HomeAssistantError:
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )


def _yesterday() -> date:
    return dt_util.utcnow().astimezone(DUBAI).date() - timedelta(days=1)
