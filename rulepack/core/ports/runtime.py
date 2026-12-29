from collections.abc import Callable
from contextlib import AbstractContextManager

# Times the named phase of a command for as long as the context is open.
type PhaseObserver = Callable[[str], AbstractContextManager[None]]
