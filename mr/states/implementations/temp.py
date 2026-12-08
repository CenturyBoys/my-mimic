"""
Temp file state implementation
"""

import os
import pickle
import tempfile
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import aiofile

from mr.states.interface import MISS, NO_TTL, IState, Ttl

#: Pickle protocol pinned so the on-disk format stays stable across Python versions.
_PICKLE_PROTOCOL = 4


class TempFileState(IState):
    """
    State that persists cached returns to temp files
    """

    _path: Path
    _temp_folder: TemporaryDirectory[str]

    def __init__(self, **kwargs: Any) -> None:
        try:
            _dir = Path(tempfile.gettempdir())
            if kwargs.get("BASE_PATH") is not None:
                _dir = Path(kwargs["BASE_PATH"])
            if kwargs.get("STATIC"):
                self._path = _dir
            else:
                self._temp_folder = TemporaryDirectory(dir=_dir)
                self._path = Path(self._temp_folder.name)
        except (TypeError, FileNotFoundError, PermissionError) as exception:
            raise TypeError(
                "The config value BASE_PATH is not a valid Path"
            ) from exception

    def get_path(self, key: str) -> Path:
        """
        Get temp file path
        :return: Path
        """
        temp_path = self._path / str(key)
        return temp_path

    def sync_get(self, key: str) -> Any:
        path = self.get_path(key=key)
        try:
            with open(path, "rb") as file:
                raw = file.read()
        except FileNotFoundError:
            return MISS
        return self.__unpack(raw, path)

    def sync_unset(self, key: str) -> None:
        path = self.get_path(key=key)
        try:
            os.remove(path)
        except FileNotFoundError:
            pass

    def sync_set(self, key: str, value: Any, ttl: Ttl = NO_TTL) -> None:
        path = self.get_path(key=key)
        with open(path, "wb") as file:
            file.write(self.__pack(value, ttl))

    async def async_get(self, key: str) -> Any:
        path = self.get_path(key=key)
        if not path.exists():
            return MISS
        async with aiofile.async_open(path, "rb") as file:
            raw = await file.read()
        return self.__unpack(raw, path)

    async def async_set(self, key: str, value: Any, ttl: Ttl = NO_TTL) -> None:
        path = self.get_path(key=key)
        async with aiofile.async_open(path, "wb") as file:
            await file.write(self.__pack(value, ttl))

    async def async_unset(self, key: str) -> None:
        self.sync_unset(key)

    @staticmethod
    def __pack(value: Any, ttl: Ttl = NO_TTL) -> bytes:
        return pickle.dumps((time.time(), ttl, value), protocol=_PICKLE_PROTOCOL)

    @staticmethod
    def __unpack(raw: bytes, path: Path) -> Any:
        created_at, ttl, value = pickle.loads(raw)
        if ttl is NO_TTL or (created_at + ttl) >= time.time():
            return value
        # expired: drop the file so stale entries don't pile up on disk
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        return MISS
