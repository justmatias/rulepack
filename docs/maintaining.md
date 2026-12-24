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

- **A `main` ruleset**: no deletion, no force push, and changes only through a pull request merged with squash. Repository admins may bypass it, so the `versioning` job can push the release commit with `GH_TOKEN`:

  ```bash
  gh api -X POST repos/justmatias/rulepack/rulesets --input - <<'EOF'
  {"name": "main", "target": "branch", "enforcement": "active",
   "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
   "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
   "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
     {"type": "pull_request", "parameters": {"allowed_merge_methods": ["squash"],
       "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": false,
       "require_code_owner_review": false, "require_last_push_approval": false,
       "required_review_thread_resolution": false}}]}
  EOF
  ```

- **Required status checks** on the `main` ruleset, with branches kept up to date before merging: `Lint (Python 3.12)`, `Lint (Python 3.13)`, `Lint (Python 3.14)`, `Rulepack lint`, `AEL check`, `Tests (Python 3.12)`, `Tests (Python 3.13)`, `Tests (Python 3.14)`, `Documentation`, `Portability (windows-latest)`, `Dependency vulnerability scan`, `Conventional PR title`, `Upgrade rule sources` and `Autoupdate pre-commit hooks`. A job that CI adds or renames must be added here and in Settings → Rules → main, or it stops blocking merges.
- **Private vulnerability reporting**, where [SECURITY.md](../.github/SECURITY.md) sends reporters:

  ```bash
  gh api -X PUT repos/justmatias/rulepack/private-vulnerability-reporting
  ```

- **Reported content** accepted from prior contributors, so the "Report content" route in the [Code of Conduct](../.github/CODE_OF_CONDUCT.md) reaches the maintainer: Settings → Moderation options → Reported content. The API doesn't expose it, so set it in the web UI.
- **A `GH_TOKEN` secret**: a repository admin's fine-grained token with contents write access on this repo only. The `versioning` job in `ci.yml`, `pre-commit-autoupdate.yml` and `rulepack-upgrade.yml` push with it, because a push made with `GITHUB_TOKEN` does not start CI on the pushed commit. `rulepack-upgrade.yml` fails without it. For Dependabot pull requests, add it as a Dependabot secret too.
