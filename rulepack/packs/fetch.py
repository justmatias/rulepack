import contextlib
import ctypes
import hashlib
import io
import os
import signal
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Protocol, cast

from rulepack.config import ConfigError
from rulepack.utils import Settings

_PIPE_CLOSE_WAIT_SECONDS = 0.5
_JOB_OBJECT_EXTENDED_LIMIT_INFO = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_PROCESS_SET_QUOTA = 0x0100
_PROCESS_TERMINATE = 0x0001


class _JobObjectBasicLimitInformation(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _IoCounters(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class _JobObjectExtendedLimitInformation(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JobObjectBasicLimitInformation),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _Win32Call(Protocol):
    def __call__(self, *arguments: object) -> int: ...


class _PosixKillPg(Protocol):
    def __call__(self, pgid: int, sig: int) -> None: ...


def _win_kernel32() -> object | None:
    if sys.platform != "win32":
        return None
    windll = getattr(ctypes, "windll", None)
    return getattr(windll, "kernel32", None) if windll is not None else None


def _kernel32_call(kernel32: object, name: str, *arguments: object) -> int:
    fn = cast(_Win32Call, getattr(kernel32, name))
    return fn(*arguments)


def _assign_job_object(pid: int) -> int | None:
    kernel32 = _win_kernel32()
    if kernel32 is None or pid <= 0:
        return None
    job = _kernel32_call(kernel32, "CreateJobObjectW", None, None)
    if not job:
        return None
    limits = _JobObjectExtendedLimitInformation()
    limits.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    _kernel32_call(
        kernel32,
        "SetInformationJobObject",
        job,
        _JOB_OBJECT_EXTENDED_LIMIT_INFO,
        ctypes.byref(limits),
        ctypes.sizeof(limits),
    )
    process_handle = _kernel32_call(
        kernel32, "OpenProcess", _PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid
    )
    if not process_handle:
        _kernel32_call(kernel32, "CloseHandle", job)
        return None
    assigned = _kernel32_call(
        kernel32, "AssignProcessToJobObject", job, process_handle
    )
    _kernel32_call(kernel32, "CloseHandle", process_handle)
    if not assigned:
        _kernel32_call(kernel32, "CloseHandle", job)
        return None
    return job


def _terminate_process_tree(
    process: subprocess.Popen[bytes], job: int | None
) -> None:
    kernel32 = _win_kernel32()
    if kernel32 is not None and job is not None:
        _kernel32_call(kernel32, "TerminateJobObject", job, 1)
    elif (
        sys.platform != "win32"
        and process.pid > 0
        and hasattr(os, "killpg")
        and hasattr(signal, "SIGKILL")
    ):
        killpg = cast(_PosixKillPg, vars(os)["killpg"])
        sigkill = cast(int, vars(signal)["SIGKILL"])
        with contextlib.suppress(ProcessLookupError, PermissionError):
            killpg(process.pid, sigkill)
    with contextlib.suppress(OSError):
        process.kill()
    try:
        process.communicate(timeout=_PIPE_CLOSE_WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        for pipe in (process.stdout, process.stderr):
            if pipe is not None:
                with contextlib.suppress(OSError):
                    pipe.close()
        with contextlib.suppress(subprocess.TimeoutExpired, OSError):
            process.wait(timeout=_PIPE_CLOSE_WAIT_SECONDS)


def locate_cache_directory(url: str) -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    # 16 hex digits keep clone paths under Windows' 260-character limit.
    return base / "rulepack" / "sources" / hashlib.sha256(url.encode()).hexdigest()[:16]


def _start_git_process(
    command: list[str], cwd: Path | None
) -> subprocess.Popen[bytes]:
    if sys.platform == "win32":
        return subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    return subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )


def run_git(
    *arguments: str,
    cwd: Path | None = None,
    timeout: float | None = None,
    source: str | None = None,
) -> bytes:
    with _start_git_process(["git", *arguments], cwd) as process:
        job = _assign_job_object(process.pid) if timeout is not None else None
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            _terminate_process_tree(process, job)
            target = f" for {source}" if source is not None else ""
            raise ConfigError(
                f"git {' '.join(arguments)} failed{target}: "
                f"timed out after {error.timeout:g}s"
            ) from error
        finally:
            if job is not None:
                kernel32 = _win_kernel32()
                if kernel32 is not None:
                    _kernel32_call(kernel32, "CloseHandle", job)

    if process.returncode != 0:
        message = stderr.decode("utf-8", errors="replace").strip()
        raise ConfigError(f"git {' '.join(arguments)} failed: {message}")
    return stdout


def move_into_place(pending: Path, final: Path) -> None:
    """Publish `pending` unless a parallel run got there first.

    pre-commit runs hooks in parallel, so two runs can fetch the same thing at once.
    """
    try:
        pending.replace(final)
    except OSError:
        if not final.is_dir():
            raise


def fetch_clone(url: str) -> Path:
    """A blob-less bare clone of the source with every branch and tag, up to date."""
    clone = locate_cache_directory(url) / "clone.git"
    if not clone.is_dir():
        clone.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=clone.parent, prefix="clone-") as name:
            pending = Path(name)
            run_git(
                "clone",
                "--quiet",
                "--bare",
                "--filter=blob:none",
                "--",
                url,
                str(pending),
                timeout=Settings.RULEPACK_GIT_TIMEOUT,
                source=url,
            )
            move_into_place(pending, clone)
        return clone
    run_git(
        "fetch", "--quiet", "--prune", "--filter=blob:none", "origin",
        "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*",
        cwd=clone,
        timeout=Settings.RULEPACK_GIT_TIMEOUT,
        source=url,
    )  # fmt: skip
    return clone


def read_commit_id(clone: Path, ref: str) -> str:
    return (
        run_git(
            "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}", cwd=clone
        )
        .decode()
        .strip()
    )


def list_ref_names(clone: Path, namespace: str) -> set[str]:
    """The short names of the refs in `namespace`: `refs/heads` or `refs/tags`."""
    listing = run_git("for-each-ref", "--format=%(refname)", namespace, cwd=clone)
    return {
        line.removeprefix(f"{namespace}/") for line in listing.decode().splitlines()
    }


def resolve_ref(url: str, ref: str) -> str:
    return read_commit_id(fetch_clone(url), ref)


def fetch_commit(url: str, commit: str) -> Path:
    """The commit's files in the cache, extracted through a temporary folder."""
    final = locate_cache_directory(url) / commit
    if final.is_dir():
        return final
    clone = final.parent / "clone.git"
    try:
        resolved = read_commit_id(clone, commit)
    except (ConfigError, OSError):
        clone = fetch_clone(url)
        resolved = read_commit_id(clone, commit)
    if resolved != commit:
        raise ConfigError(f"locked object {commit} does not name its own commit")
    archive = run_git(
        "archive",
        "--format=tar",
        commit,
        cwd=clone,
        timeout=Settings.RULEPACK_GIT_TIMEOUT,
        source=url,
    )
    with tempfile.TemporaryDirectory(dir=final.parent, prefix="commit-") as name:
        pending = Path(name)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(pending, filter="data")
        move_into_place(pending, final)
    return final
