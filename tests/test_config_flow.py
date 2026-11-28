"""Regression coverage for choosing the setup mode on Gen2 firmware."""

import importlib
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("device_info", "legacy"),
    [
        ({"gen": 2, "ver": "1.7.5"}, True),
        ({"gen": 2, "ver": "2.0.0"}, False),
        ({"gen": 3, "ver": "2.0.0"}, False),
        ({"gen": 4, "ver": "2.0.0"}, False),
        ({}, False),
    ],
)
async def test_user_flow_selects_bonding_mode(rpc, monkeypatch, device_info, legacy):
    class ConfigFlow:
        def __init_subclass__(cls, *, domain):
            super().__init_subclass__()

    for name, attrs in {
        "homeassistant.config_entries": {"ConfigFlow": ConfigFlow},
        "homeassistant.const": {"CONF_NAME": "name"},
    }.items():
        stub = ModuleType(name)
        vars(stub).update(attrs)
        monkeypatch.setitem(sys.modules, name, stub)

    monkeypatch.delitem(sys.modules, "shelly_rpc_test.config_flow", raising=False)
    module = importlib.import_module("shelly_rpc_test.config_flow")
    address = "A0:85:E3:BD:B0:86"
    monkeypatch.setattr(
        module.bluetooth,
        "async_discovered_service_info",
        lambda *args, **kwargs: [
            SimpleNamespace(
                name=None,
                address=address,
                service_uuids=[rpc.SHELLY_GATT_SERVICE_UUID],
            )
        ],
        raising=False,
    )
    client = SimpleNamespace(
        get_status=AsyncMock(return_value={"switch:0": {"output": False}}),
        get_device_info=AsyncMock(return_value=device_info),
        async_shutdown=AsyncMock(),
    )
    client_factory = Mock(return_value=client)
    monkeypatch.setattr(module, "ShellyBleRpcClient", client_factory)

    flow = module.ShellyBleRpcConfigFlow()
    flow.hass = object()
    flow.async_show_form = lambda **kwargs: kwargs
    flow.async_create_entry = lambda **kwargs: kwargs
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = Mock()

    form = await flow.async_step_user()
    user_input = form["data_schema"]({"name": "Relay", "address": address})
    entry = await flow.async_step_user(user_input)

    client_factory.assert_called_once_with(
        hass=flow.hass, address=address, pair_on_connect=False
    )
    client.get_status.assert_awaited_once()
    client.async_shutdown.assert_awaited_once()
    assert entry["data"].get(module.CONF_LEGACY_BLE_RPC, False) is legacy
