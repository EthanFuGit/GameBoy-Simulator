"""Tests for EventBus."""

from gb_simulator.core.event_bus import EventBus
from gb_simulator.models.enums import EventType
from gb_simulator.models.events import RomLoadedEvent


class TestEventBus:
    def test_subscribe_and_emit(self) -> None:
        bus = EventBus()
        received: list[object] = []

        def handler(event: object) -> None:
            received.append(event)

        bus.subscribe(EventType.ROM_LOADED, handler)
        event = RomLoadedEvent(rom_title="Test", rom_size=32768, mbc_type="MBC3")
        bus.emit(event)

        assert len(received) == 1
        assert received[0] is event

    def test_unsubscribe(self) -> None:
        bus = EventBus()
        received: list[object] = []

        def handler(event: object) -> None:
            received.append(event)

        bus.subscribe(EventType.ROM_LOADED, handler)
        bus.unsubscribe(EventType.ROM_LOADED, handler)
        bus.emit(RomLoadedEvent(rom_title="Test", rom_size=0, mbc_type=""))

        assert len(received) == 0

    def test_multiple_listeners(self) -> None:
        bus = EventBus()
        received: list[str] = []

        def handler1(event: object) -> None:
            received.append("h1")

        def handler2(event: object) -> None:
            received.append("h2")

        bus.subscribe(EventType.ROM_LOADED, handler1)
        bus.subscribe(EventType.ROM_LOADED, handler2)
        bus.emit(RomLoadedEvent(rom_title="Test", rom_size=0, mbc_type=""))

        assert received == ["h1", "h2"]

    def test_no_listener_no_error(self) -> None:
        bus = EventBus()
        bus.emit(RomLoadedEvent(rom_title="Test", rom_size=0, mbc_type=""))

    def test_clear(self) -> None:
        bus = EventBus()
        received: list[object] = []

        def handler(event: object) -> None:
            received.append(event)

        bus.subscribe(EventType.ROM_LOADED, handler)
        bus.clear()
        bus.emit(RomLoadedEvent(rom_title="Test", rom_size=0, mbc_type=""))

        assert len(received) == 0

    def test_separate_event_types(self) -> None:
        bus = EventBus()
        received: list[str] = []

        def rom_handler(event: object) -> None:
            received.append("rom")

        bus.subscribe(EventType.ROM_LOADED, rom_handler)
        bus.emit(RomLoadedEvent(rom_title="Test", rom_size=0, mbc_type=""))

        assert received == ["rom"]
        assert len(bus._listeners.get(EventType.SAVE_STATE, [])) == 0
