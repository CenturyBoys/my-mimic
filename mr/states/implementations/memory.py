"""
Memory state implementation
"""

import time
from collections import OrderedDict
from typing import Any

from mr.states.interface import MISS, NO_TTL, IState, Ttl


class MemoryState(IState):
    """
    State that uses an in-process hash table to save cached returns.

    Accepts an optional ``maxsize`` kwarg: when set, the store behaves as an
    LRU cache and evicts the least-recently-used entry once full. Omitting it
    (or ``None``) keeps the store unbounded.
    """

    _state: "OrderedDict[str, dict[str, Any]]"
    _kwargs: dict[str, Any]
    _maxsize: int | None

    __slots__ = ("_state", "_kwargs", "_maxsize")

    def __init__(self, **kwargs: Any) -> None:
        self._kwargs = kwargs
        self._maxsize = kwargs.get("maxsize")
        self._state = OrderedDict()

    def sync_get(self, key: str) -> Any:
        register = self._state.get(key)
        if register is None:
            return MISS
        _ttl = register["ttl"]
        if _ttl is NO_TTL or (register["created_at"] + _ttl) >= time.time():
            self._state.move_to_end(key)
            return register["value"]
        # expired: purge so the store doesn't grow with dead entries
        del self._state[key]
        return MISS

    def sync_set(self, key: str, value: Any, ttl: Ttl = NO_TTL) -> None:
        self._state[key] = {
            "created_at": time.time(),
            "ttl": ttl,
            "value": value,
        }
        self._state.move_to_end(key)
        if self._maxsize is not None:
            while len(self._state) > self._maxsize:
                self._state.popitem(last=False)

    def sync_unset(self, key: str) -> None:
        self._state.pop(key, None)

    async def async_get(self, key: str) -> Any:
        return self.sync_get(key)

    async def async_set(self, key: str, value: Any, ttl: Ttl = NO_TTL) -> None:
        self.sync_set(key=key, value=value, ttl=ttl)

    async def async_unset(self, key: str) -> None:
        self.sync_unset(key)
