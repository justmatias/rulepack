# Maintaining

The GitHub settings that the release workflows, the branch rules and the [community files](../.github/) rely on, applied with `gh` where the API allows it.

- **Public**, so branch rulesets work on the free plan and consumers can install the CLI and its hooks without a token.
- **Squash merge only.** The squash commit title is the PR title (`COMMIT_OR_PR_TITLE`), and head branches are deleted on merge:

  ```bash
  gh api -X PATCH repos/justmatias/rulepack \
    -F allow_squash_merge=true -F allow_merge_commit=false -F allow_rebase_merge=false \
    -f squash_merge_commit_title=COMMIT_OR_PR_TITLE -f squash_merge_commit_message=COMMIT_MESSAGES \
    -F delete_branch_on_merge=true
  ```

- **A `main` ruleset**: no deletion, no force push, and changes only through a pull request merged with squash:

  ```bash
  gh api -X POST repos/justmatias/rulepack/rulesets --input - <<'EOF'
  {"name": "main", "target": "branch", "enforcement": "active",
   "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
   "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
     {"type": "pull_request", "parameters": {"allowed_merge_methods": ["squash"],
       "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": false,
       "require_code_owner_review": false, "require_last_push_approval": false,
       "required_review_thread_resolution": false}}]}
  EOF
  ```

- **Private vulnerability reporting**, where [SECURITY.md](../.github/SECURITY.md) sends reporters:

  ```bash
  gh api -X PUT repos/justmatias/rulepack/private-vulnerability-reporting
  ```

- **Reported content** accepted from prior contributors, so the "Report content" route in the [Code of Conduct](../.github/CODE_OF_CONDUCT.md) reaches the maintainer: Settings → Moderation options → Reported content. The API doesn't expose it, so set it in the web UI.
- **A `GH_TOKEN` secret**: a fine-grained token with contents and pull requests write access on this repo only. `release-prepare.yml` and `pre-commit-autoupdate.yml` push with it, and `rulepack-upgrade.yml` also opens its PR with it, because a push made with `GITHUB_TOKEN` does not start CI on the pushed commit.
- **Rule upgrade PRs are merged by hand.** To let `rulepack-upgrade.yml` merge a PR that passes CI, allow auto-merge on the repo, require the CI checks in the `main` ruleset, then set `auto-merge: true` in the workflow. New mstack rules then merge without review.
