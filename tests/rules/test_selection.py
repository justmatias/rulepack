from collections.abc import Callable

import yaml

from rulepack.core.models.config import PackOverrides
from rulepack.core.models.rules import PackCheck, RuleSelection
from rulepack.rules import merged_sgconfig


def test_rendered_checks_omit_disabled_and_replaced_checks_when_some_are_excluded(
    *, pack_checks: Callable[..., dict[str, PackCheck]]
) -> None:
    overrides = PackOverrides(disable=["disabled"], severity={"kept": "warning"})
    selected = RuleSelection.select(
        project_checks=[],
        local_ids={"replaced"},
        checks=pack_checks("kept", "disabled", "replaced"),
        user_checks=[],
        overrides=overrides,
    )

    rendered_checks = [
        yaml.safe_load(text) for text in merged_sgconfig.render_pack_checks(selected)
    ]

    assert rendered_checks == [{"id": "kept", "severity": "warning"}]
