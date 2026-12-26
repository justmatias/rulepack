from rulepack.hook.harnesses.setup import ANTIGRAVITY_SETUP
from rulepack.hook.setup.uninstall import remove_hooks


def test_remove_hooks_drops_the_hook_set_when_removal_empties_it() -> None:
    handler = {"type": "command", "command": "rulepack hook stop"}
    document: dict[str, object] = {
        "empty": {},
        "rulepack": {"Stop": [handler]},
        "format": {"Stop": [{"command": "fmt"}, handler]},
    }

    stripped = remove_hooks(harness=ANTIGRAVITY_SETUP, document=document)

    assert stripped == {"empty": {}, "format": {"Stop": [{"command": "fmt"}]}}
    assert list(document) == ["empty", "rulepack", "format"]
