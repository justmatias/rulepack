from rulepack.config import ResolvedConfig

from .planning import plan_source_lock, select_git_sources
from .sources import LockEntry, read_lock, write_lock


def render_pin_heading(
    *, source: str, old_entry: LockEntry | None, new_entry: LockEntry
) -> str:
    old_label = old_entry.commit if old_entry else "(unlocked)"
    new_label = new_entry.commit
    if old_entry and old_entry.ref != new_entry.ref:
        old_label = f"{old_entry.ref} ({old_label})"
        new_label = f"{new_entry.ref} ({new_label})"
    return f"{source}: {old_label} -> {new_label}"


def upgrade_sources(*, config: ResolvedConfig, names: list[str], dry_run: bool) -> str:
    """Re-resolve the named git sources to their ref; return the commit changes."""
    git_sources = select_git_sources(config, names)
    previous = read_lock(config.lock_file)
    planned = plan_source_lock(
        config=config,
        update=set(git_sources),
        selected_only=True,
        previous=previous,
    )
    lines = [
        f"- {render_pin_heading(source=source, old_entry=planned.previous.sources.get(source), new_entry=planned.lock.sources[source])}\n"
        for source in sorted(planned.changed_sources)
    ]
    rendered = "".join(lines) if lines else "Nothing to upgrade.\n"
    if not dry_run and planned.changed_sources:
        write_lock(config.lock_file, planned.lock)
    return rendered
