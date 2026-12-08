"""
Config for Mr Mime
"""

from dataclasses import dataclass, field
from typing import Any

from mr.states.interface import IState


@dataclass(slots=True, frozen=True)
class Config:
    """
    Config class
    """

    state: type[IState]
    state_kwargs: dict[str, Any] = field(default_factory=dict)
    #: Prefix mixed into every cache key. Use it to isolate tenants/apps that
    #: share a backend, and to force a clean cutover on deploys that change the
    #: shape of cached values (bump the namespace -> old keys are never read).
    namespace: str = ""
    _state: IState | None = None

    def __post_init__(self) -> None:
        if not issubclass(self.state, IState):
            raise TypeError("State class does not implement IState interface")

    @property
    def initialized_state(self) -> IState:
        """
        The state instance, created lazily on first access and reused after.
        """
        if self._state is None:
            state = self.state(**self.state_kwargs)
            object.__setattr__(self, "_state", state)
            return state
        return self._state
