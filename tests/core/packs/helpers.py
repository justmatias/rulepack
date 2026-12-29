from pydantic import BaseModel, Field


class UnbuildablePack(BaseModel):
    manifest: str = Field(
        description="A packs.toml whose pack python-core the source cannot build."
    )
    error: str = Field(description="The error every command gives for that pack.")
