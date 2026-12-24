"""Set up DEWA with username and password."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import create_client
from .api import DewaAccount, DewaAuthError, DewaError
from .const import CONF_ACCOUNT, CONF_PREMISE, DOMAIN

# Home Assistant does not allow addresses in translated texts.
_WEBSITE = "www.dewa.gov.ae"
_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class DewaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the login and, if there are several, the account."""

    VERSION = 1

    def __init__(self) -> None:
        self._login: dict[str, str] = {}
        self._accounts: list[DewaAccount] = []

    async def _async_try_login(self, username: str, password: str) -> str | None:
        """Log in; return an error key, or None if it worked."""
        try:
            self._accounts = await create_client(
                self.hass, username, password
            ).async_login()
        except DewaAuthError:
            return "invalid_auth"
        except DewaError:
            return "cannot_connect"
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for username and password."""
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._async_try_login(
                user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if error is None:
                self._login = user_input
                if len(self._accounts) == 1:
                    return await self._async_create(self._accounts[0])
                return await self.async_step_account()
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_USERNAME): str,
                        vol.Required(CONF_PASSWORD): _PASSWORD,
                    }
                ),
                {CONF_USERNAME: (user_input or {}).get(CONF_USERNAME)},
            ),
            description_placeholders={"website": _WEBSITE},
            errors=errors,
        )

    async def async_step_account(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick one of several accounts."""
        if user_input is not None:
            return await self._async_create(
                next(
                    a for a in self._accounts if a.account == user_input[CONF_ACCOUNT]
                )
            )
        return self.async_show_form(
            step_id="account",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ACCOUNT): SelectSelector(
                        SelectSelectorConfig(
                            options=[a.account for a in self._accounts]
                        )
                    )
                }
            ),
        )

    async def _async_create(self, account: DewaAccount) -> ConfigFlowResult:
        await self.async_set_unique_id(account.account)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"DEWA {account.account}",
            data={
                **self._login,
                CONF_ACCOUNT: account.account,
                CONF_PREMISE: account.premise,
            },
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start again after DEWA rejected the stored password."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._async_try_login(
                entry.data[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): _PASSWORD}),
            description_placeholders={
                "username": entry.data[CONF_USERNAME],
                "website": _WEBSITE,
            },
            errors=errors,
        )
