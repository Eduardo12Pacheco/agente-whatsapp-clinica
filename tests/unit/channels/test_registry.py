"""Channel registry lifecycle (D22/T14)."""

from __future__ import annotations

from clinic_whatsapp_agent.adapters.channels.registry import ChannelRegistry
from clinic_whatsapp_agent.adapters.channels.simulator import SimulatorChannel


async def test_registry_registers_resolves_and_lifecycles_channels() -> None:
    first = SimulatorChannel()
    registry = ChannelRegistry([first])
    assert registry.names() == ["simulator"]
    assert registry.get("simulator") is first
    assert registry.get("missing") is None
    await registry.start_all()
    assert first.started is True
    await registry.stop_all()
    assert first.started is False


async def test_register_replaces_an_existing_channel() -> None:
    original = SimulatorChannel()
    replacement = SimulatorChannel()
    registry = ChannelRegistry([original])
    registry.register(replacement)
    assert registry.get("simulator") is replacement
    assert len(registry.names()) == 1
