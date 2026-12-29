"""Values, daily schedule and statistics."""

import asyncio
from datetime import UTC, datetime, timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

# 24 December 2026, 10:00 in Dubai.
NOW = datetime(2026, 12, 24, 6, 0, tzinfo=UTC)


def month(days, values):
    """Return a DEWA month: a list with null for missing days."""
    return [values.get(day) for day in range(1, days + 1)]


def fill(dewa):
    """November with an earlier tenant before the 20th, December up to the 23rd."""
    dewa.months = {
        ("E", 2026, 11): month(30, {10: 999, 19: 999, 20: 1, 30: 2}),
        ("W", 2026, 11): month(30, {10: 99, 30: 0.5}),
        ("E", 2026, 12): month(31, {1: 10, 22: 20.25, 23: 15.5}),
        ("W", 2026, 12): month(31, {1: 0.2, 23: 0.25}),
    }


async def setup(hass, entry):
    """Set up the account."""
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def value(hass, key):
    """Return the state of a sensor by its key."""
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", "dewa", f"2000000001_{key}"
    )
    return hass.states.get(entity_id).state


async def test_values_without_earlier_tenant(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    assert float(value(hass, "electricity_yesterday")) == 15.5
    assert float(value(hass, "electricity_month")) == 45.75
    assert float(value(hass, "electricity_last_month")) == 3
    assert float(value(hass, "electricity_total")) == 48.75
    assert float(value(hass, "water_yesterday")) == 0.25
    assert float(value(hass, "water_month")) == 0.45
    assert value(hass, "last_day") == "2026-12-23"


async def test_next_fetch_is_after_six(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    due = (NOW + entry.runtime_data.update_interval) + timedelta(hours=4)
    assert (due.day, due.hour) == (25, 6)
    assert due.minute < 30

    dewa.months[("E", 2026, 12)][23] = 8
    dewa.months[("W", 2026, 12)][23] = 0.1
    freezer.move_to(NOW + timedelta(hours=19))  # 05:00 in Dubai
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert dewa.logins == 1
    freezer.move_to(NOW + timedelta(hours=20, minutes=31))  # 06:31 in Dubai
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert dewa.logins == 2
    assert float(value(hass, "electricity_yesterday")) == 8
    assert float(value(hass, "electricity_month")) == 53.75


async def test_first_of_january(hass, dewa, entry, freezer):
    freezer.move_to(datetime(2027, 1, 1, 3, 0, tzinfo=UTC))
    fill(dewa)
    dewa.months[("E", 2026, 12)][30] = 5
    dewa.months[("W", 2026, 12)][30] = 1
    await setup(hass, entry)
    assert float(value(hass, "electricity_yesterday")) == 5
    assert float(value(hass, "electricity_month")) == 50.75
    assert ("E", 2027, 1) not in dewa.month_requests


async def test_missing_yesterday_is_retried(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    dewa.months[("E", 2026, 12)][22] = None
    await setup(hass, entry)
    assert value(hass, "electricity_yesterday") == "unknown"
    assert entry.runtime_data.update_interval == timedelta(hours=2)


async def test_restart_does_not_log_in_again(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert dewa.logins == 1
    assert float(value(hass, "electricity_total")) == 48.75


async def test_outage_keeps_values(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    dewa.down = True
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert float(value(hass, "electricity_yesterday")) == 15.5


async def test_failure_at_startup_waits_two_hours(hass, dewa, entry, freezer):
    freezer.move_to(NOW)  # login works, but no month has data
    await setup(hass, entry)
    assert value(hass, "electricity_yesterday") == "unknown"
    freezer.move_to(NOW + timedelta(minutes=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert dewa.logins == 1
    fill(dewa)
    freezer.move_to(NOW + timedelta(hours=2, minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert dewa.logins == 2
    assert float(value(hass, "electricity_yesterday")) == 15.5


async def test_wrong_password_stops_and_asks(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    dewa.password = "changed"
    freezer.move_to(NOW + timedelta(hours=21))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert dewa.logins == 2
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]
    form = await hass.config_entries.flow.async_configure(flows[0]["flow_id"])
    assert form["description_placeholders"]["website"] == "www.dewa.gov.ae"
    freezer.move_to(NOW + timedelta(days=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert dewa.logins == 2

    result = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {"password": "changed"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "changed"


async def test_no_water_meter(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    dewa.water = False
    await setup(hass, entry)
    ids = [e.unique_id for e in er.async_entries_for_config_entry(
        er.async_get(hass), entry.entry_id)]
    assert len(ids) == 7
    assert not [i for i in ids if "water" in i]


async def test_statistics_are_on_the_right_day(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    await async_wait_recording_done(hass)
    stat = "dewa:electricity_2000000001"
    rows = await get_instance(hass).async_add_executor_job(
        lambda: statistics_during_period(
            hass, datetime(2026, 11, 1, tzinfo=UTC), None, {stat}, "hour", None,
            {"state", "sum"},
        )
    )
    last = rows[stat][-1]
    # Midnight on 23 December in Dubai is 20:00 UTC on the 22nd.
    assert last["start"] == datetime(2026, 12, 22, 20, tzinfo=UTC).timestamp()
    assert last["state"] == 15.5
    assert last["sum"] == 48.75


def missing_data_issue(hass, entry):
    """Return the message about missing data, if there is one."""
    return ir.async_get(hass).async_get_issue(
        "dewa", f"missing_data_{entry.entry_id}"
    )


async def refresh_at(hass, entry, freezer, moment):
    """Fetch at the given time."""
    freezer.move_to(moment)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_message_after_two_days_without_access(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    assert missing_data_issue(hass, entry) is None
    assert value(hass, "status") == "up_to_date"

    dewa.down = True
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=1))
    assert missing_data_issue(hass, entry) is None
    assert value(hass, "status") == "fetch_failed"
    # The time of the last success survives a restart.
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=2))
    issue = missing_data_issue(hass, entry)
    assert issue.translation_key == "fetch_failed"
    assert issue.translation_placeholders == {
        "account": "2000000001", "last_day": "2026-12-23"
    }

    dewa.down = False
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=2, hours=2))
    assert missing_data_issue(hass, entry) is None
    assert value(hass, "status") == "waiting_for_dewa"


async def test_late_data_is_no_error(hass, dewa, entry, freezer):
    """Electricity one day late and water two, then DEWA catches up."""
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    dewa.months[("E", 2026, 12)][23] = 7
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=2))
    assert missing_data_issue(hass, entry) is None
    assert value(hass, "status") == "waiting_for_dewa"
    assert value(hass, "last_day") == "2026-12-23"

    # A single failed fetch does not raise a message either.
    dewa.down = True
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=2, hours=2))
    assert missing_data_issue(hass, entry) is None

    dewa.down = False
    dewa.months[("E", 2026, 12)][24] = 8
    dewa.months[("W", 2026, 12)][23:25] = [0.1, 0.2]
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=2, hours=4))
    assert value(hass, "status") == "up_to_date"
    assert value(hass, "last_day") == "2026-12-25"
    assert float(value(hass, "water_total")) == 1.25
    assert float(value(hass, "electricity_total")) == 63.75


async def test_message_when_dewa_stops_publishing(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=4))
    assert missing_data_issue(hass, entry) is None
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=5))
    assert missing_data_issue(hass, entry).translation_key == "not_published"


async def test_message_is_removed_with_the_account(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    await setup(hass, entry)  # no month has data
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=2))
    assert missing_data_issue(hass, entry).translation_placeholders["last_day"] == "-"
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert missing_data_issue(hass, entry) is None


async def test_wrong_password_shows_a_message(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    dewa.password = "changed"
    await refresh_at(hass, entry, freezer, NOW + timedelta(days=1))
    issue_id = f"config_entry_reauth_dewa_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue("homeassistant", issue_id)

async def press(hass):
    """Press the button; return the key of the message, if there is one."""
    entity_id = er.async_get(hass).async_get_entity_id(
        "button", "dewa", "2000000001_fetch_now"
    )
    try:
        await hass.services.async_call(
            "button", "press", {"entity_id": entity_id}, blocking=True
        )
    except HomeAssistantError as err:
        return err.translation_key
    return None


async def test_water_later_than_electricity(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    water = dewa.months.pop(("W", 2026, 12))  # DEWA answers with an error
    await setup(hass, entry)
    assert float(value(hass, "electricity_yesterday")) == 15.5
    assert value(hass, "water_yesterday") == "unknown"
    assert entry.runtime_data.update_interval == timedelta(hours=2)

    dewa.months[("W", 2026, 12)] = water
    freezer.move_to(NOW + timedelta(hours=2, minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert float(value(hass, "water_yesterday")) == 0.25
    assert float(value(hass, "electricity_total")) == 48.75


async def test_button_fetches_only_missing_data(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    dewa.months[("W", 2026, 12)][22] = None
    await setup(hass, entry)
    assert await press(hass) == "too_soon"
    assert dewa.logins == 1

    freezer.move_to(NOW + timedelta(minutes=16))
    assert await press(hass) == "not_published"
    assert dewa.logins == 2

    dewa.months[("W", 2026, 12)][22] = 0.25
    freezer.move_to(NOW + timedelta(minutes=32))
    first, second = await asyncio.gather(press(hass), press(hass))
    assert first is None
    assert second in ("nothing_to_fetch", "too_soon")
    assert dewa.logins == 3
    assert float(value(hass, "water_yesterday")) == 0.25
    assert float(value(hass, "electricity_total")) == 48.75

    freezer.move_to(NOW + timedelta(hours=1))
    assert await press(hass) == "nothing_to_fetch"
    assert dewa.logins == 3


async def test_button_when_dewa_fails(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    await setup(hass, entry)
    dewa.down = True
    freezer.move_to(NOW + timedelta(days=1))
    assert await press(hass) == "fetch_failed"

    dewa.down = False
    dewa.password = "changed"
    freezer.move_to(NOW + timedelta(days=1, hours=1))
    assert await press(hass) == "password_rejected"
    freezer.move_to(NOW + timedelta(days=1, hours=2))
    assert await press(hass) == "password_rejected"
    assert dewa.logins == 2

async def test_login_page_without_form_is_loaded_again(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    dewa.pages_without_form = 2
    await setup(hass, entry)
    assert (dewa.login_page_loads, dewa.logins) == (3, 1)
    assert value(hass, "status") == "up_to_date"


async def test_login_page_never_has_a_form(hass, dewa, entry, freezer):
    freezer.move_to(NOW)
    fill(dewa)
    dewa.pages_without_form = 99
    await setup(hass, entry)
    assert (dewa.login_page_loads, dewa.logins) == (3, 0)
    assert value(hass, "status") == "fetch_failed"
