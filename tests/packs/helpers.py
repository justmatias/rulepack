from pathlib import Path

from pydantic import BaseModel, Field


class UnbuildablePack(BaseModel):
    manifest: str = Field(
        description="A packs.toml whose pack python-core the source cannot build."
    )
    error: str = Field(description="The error every command gives for that pack.")


class StalledGitScripts(BaseModel):
    stub: Path = Field(description="The script that runs in place of git.")
    child: Path = Field(description="The script of the process the stub starts.")
    child_ready: Path = Field(description="Where the child writes its process id.")
    stub_finished: Path = Field(description="Written only if the stub is not stopped.")
