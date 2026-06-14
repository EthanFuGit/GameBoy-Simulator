"""EventBus for low-frequency events only.

High-frequency clock sync must use direct method calls, not EventBus.
See detail_design.md §4.2.
"""

from collections.abc import Callable

from pydantic import BaseModel

from gb_simulator.models.enums import EventType


class EventBus:
    """Publish-subscribe bus for low-frequency emulator events."""

    def __init__(self) -> None:
        self._listeners: dict[EventType, list[Callable[[BaseModel], None]]] = {}

    def subscribe(
        self, event_type: EventType, callback: Callable[[BaseModel], None]
    ) -> None:
        if event_type not in self._listeners:
            self._listeners[event_type] = []
        self._listeners[event_type].append(callback)

    def emit(self, event: BaseModel) -> None:
        event_type: EventType | None = getattr(event, "type", None)
        if event_type is not None and event_type in self._listeners:
            for callback in self._listeners[event_type]:
                callback(event)

    def unsubscribe(
        self, event_type: EventType, callback: Callable[[BaseModel], None]
    ) -> None:
        if event_type in self._listeners:
            self._listeners[event_type].remove(callback)

    def clear(self) -> None:
        self._listeners.clear()
