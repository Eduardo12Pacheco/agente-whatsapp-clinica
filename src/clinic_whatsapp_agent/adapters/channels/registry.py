"""Registry of channel adapters wired into the running process (D22)."""

from __future__ import annotations

from clinic_whatsapp_agent.application.ports import ChannelPort

__all__ = ["ChannelRegistry"]


class ChannelRegistry:
    """Resolve channel adapters by their stable name."""

    def __init__(self, channels: list[ChannelPort] | None = None) -> None:
        self._channels: dict[str, ChannelPort] = {}
        for channel in channels or []:
            self.register(channel)

    def register(self, channel: ChannelPort) -> None:
        """Add or replace a channel adapter."""
        self._channels[channel.name] = channel

    def get(self, name: str) -> ChannelPort | None:
        """Return the adapter registered for ``name`` (or ``None``)."""
        return self._channels.get(name)

    def names(self) -> list[str]:
        """Return the registered channel names."""
        return sorted(self._channels)

    async def start_all(self) -> None:
        """Start every registered adapter."""
        for channel in self._channels.values():
            await channel.start()

    async def stop_all(self) -> None:
        """Stop every registered adapter."""
        for channel in self._channels.values():
            await channel.stop()
