from collections.abc import Callable

from pydantic import BaseModel, Field

from rulepack.core.models.config import ResolvedConfig

type WriteTeamConfig = Callable[..., ResolvedConfig]


# The commit the fake source resolves each ref to.
COMMITS = {
    "main": "2" * 40,
    "v2.0.0": "3" * 40,
    "v10.0.0": "4" * 40,
}


class UnbuildablePack(BaseModel):
    manifest: str = Field(
        description="A packs.toml whose pack python-core the source cannot build."
    )
    error: str = Field(description="The error every command gives for that pack.")


class UpgradeCase(BaseModel):
    """An upgrade of source `team`, whose tags are `tags`."""

    configured_ref: str = Field(description="The ref in the config before.")
    locked_ref: str | None = Field(
        description="The ref the lock pins; None if unlocked."
    )
    tags: set[str] = Field(description="The source's tags; `main` is its branch.")
    new_ref: str = Field(description="The ref in the config and lock after.")
    new_commit: str = Field(description="The commit the lock pins after.")
