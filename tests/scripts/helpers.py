import json
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field

PLATFORMS = ("ubuntu-latest", "macos-latest", "windows-latest")
ENVIRONMENT = "Linux, Python 3.13, ast-grep 0.51.1"
RUN_ID_OFFSET = 1000


class FakeGitHub(BaseModel):
    """Answers the `gh` commands the latency reporter runs, without the network."""

    artifacts: list[dict[str, str]] = Field(
        default_factory=list,
        description="latency.jsonl text by platform for each run, oldest first.",
    )
    issue_commands: list[list[str]] = Field(
        default_factory=list, description="`gh issue` commands the reporter ran."
    )

    def record_run(
        self,
        *,
        p95: float | None,
        platforms: tuple[str, ...] = PLATFORMS,
        environment: str = ENVIRONMENT,
    ) -> None:
        """Add the next main run; a run without a p95 uploaded no artifacts."""
        if p95 is None:
            self.artifacts.append({})
            return
        row = {
            "mode": "lint",
            "source": "working-tree",
            "cache": "warm",
            "files": 20,
            "rules": 2,
            "samples": 30,
            "milliseconds": {"wall": {"p95": p95}},
        }
        self.artifacts.append(
            dict.fromkeys(platforms, f"{environment}\n{json.dumps(row)}\n")
        )

    def check_output(self, command: list[str], encoding: str) -> str:
        assert encoding == "utf-8"
        match command[1:]:
            case ["run", "list", *_]:
                return json.dumps([
                    {
                        "number": number,
                        "databaseId": number + RUN_ID_OFFSET,
                        "url": f"https://github.test/runs/{number}",
                        "headSha": f"sha{number}",
                    }
                    for number in range(len(self.artifacts), 0, -1)
                ])
            case ["run", "download", run_id, *_, "-D", directory]:
                artifacts = self.artifacts[int(run_id) - RUN_ID_OFFSET - 1]
                if not artifacts:
                    raise subprocess.CalledProcessError(1, command)
                for platform, text in artifacts.items():
                    path = Path(directory, f"latency-{platform}", "latency.jsonl")
                    path.parent.mkdir(parents=True)
                    path.write_text(text, encoding="utf-8")
                return ""
            case ["api", *_]:
                return json.dumps([[]])
            case ["issue", *_]:
                self.issue_commands.append(command)
                return ""
        raise AssertionError(f"unexpected gh command: {command}")


class Report(BaseModel):
    summary: str = Field(description="What the reporter wrote to the job summary.")
    stdout: str = Field(description="What the reporter printed to the job log.")


def comparison_row(*, platform: str, latest_run: int, status: str, detail: str) -> str:
    latest = f"[#{latest_run}](https://github.test/runs/{latest_run}) `sha{latest_run}`"
    return f"| {platform} | {latest} | {status} | {detail} |"
