from pathlib import Path

from pydantic import BaseModel


class StalledGitScripts(BaseModel):
    stub: Path
    child: Path
    child_ready: Path
    stub_finished: Path
