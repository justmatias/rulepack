from tests.helpers.integration import point_origin_head_at, run_git

from .helpers import QUIET, HookProject


def test_stop_reports_an_uncommitted_edit_when_it_restores_the_base_branch(
    hook_project: HookProject,
) -> None:
    run_git(hook_project.root, "checkout", "--quiet", "-b", "develop")
    hook_project.write_text("target.py", "print(1)\n")
    hook_project.commit()
    run_git(hook_project.root, "update-ref", "refs/remotes/origin/develop", "HEAD")
    run_git(hook_project.root, "checkout", "--quiet", "-b", "feature")
    point_origin_head_at(hook_project.root, "develop")
    warning_source = hook_project.read_text("target.py")
    hook_project.write_text("target.py", "value = 1\n")
    hook_project.commit("fix warning on feature")
    before = hook_project.hook(event="stop", session_id="one")
    hook_project.write_text("target.py", warning_source)

    result = hook_project.hook(event="stop", session_id="one")

    assert (before.returncode, before.stdout, before.stderr) == QUIET
    assert result.returncode == 2
    assert "sample-warning" in result.stderr
