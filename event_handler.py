"""
Legacy module compatibility for blendcss.event_handler.
All event handling classes now live in blendcss.core.event_handler.
"""
from .blendcss.core.event_handler import (
    MODEL_TIMER_INTERVAL,
    create_event_handler_class,
    EventHandler,
)

__all__ = [
    "MODEL_TIMER_INTERVAL",
    "create_event_handler_class",
    "EventHandler",
]