from pathlib import Path

from pydantic import ConfigDict, Field

from rulepack.core.shared import BoundaryModel


class ToolInput(BoundaryModel):
    file_path: Path | None = Field(default=None)
    path: Path | None = Field(default=None)
    command: str | None = Field(default=None)

    def parse_patch_paths(self) -> list[str]:
        paths: list[str] = []
        updating = False
        for line in (self.command or "").split("\n"):
            # Leading whitespace in an update hunk marks unchanged file content.
            header, _, path = (line.rstrip() if updating else line.strip()).partition(
                ": "
            )
            if not path:
                continue
            match header:
                case "*** Update File":
                    paths.append(path)
                    updating = True
                case "*** Add File":
                    paths.append(path)
                    updating = False
                case "*** Delete File":
                    updating = False
                case "*** Move to" if updating:
                    paths[-1] = path
        return paths


class HookPayload(BoundaryModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)

    hook_event_name: str | None = Field(default=None)
    cwd: Path | None = None
    workspace_roots: list[Path] = Field(
        default_factory=list,
    )
    file_path: Path | None = Field(
        default=None,
    )
    tool_name: str | None = None
    tool_input: ToolInput = Field(default_factory=ToolInput)
    session_id: str = Field(default="")
    conversation_id: str = Field(default="")
    stop_hook_active: bool = Field(
        default=False,
    )
    loop_count: int = Field(
        default=0,
    )

    def is_stop_continuation(self) -> bool:
        return self.stop_hook_active or self.loop_count > 0

    def resolve_directory(self) -> Path:
        """The agent's cwd, else the workspace root that holds the edited file."""
        if self.cwd is not None:
            return self.cwd.resolve()
        if self.file_path is not None:
            edited = self.file_path.resolve()
            for workspace in self.workspace_roots:
                if edited.is_relative_to(root := workspace.resolve()):
                    return root
        return Path.cwd()

    def list_edited_paths(self, directory: Path) -> list[Path]:
        if self.tool_name == "apply_patch":
            return [
                (directory / path).resolve()
                for path in self.tool_input.parse_patch_paths()
            ]
        path = self.tool_input.file_path or self.tool_input.path or self.file_path
        return [(directory / path).resolve()] if path else []
