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
    manifest: str = Field()
    error: str


class UpgradeCase(BaseModel):
    configured_ref: str
    locked_ref: str | None = Field()
    tags: set[str]
    new_ref: str
    new_commit: str
