---
name: open-pr
description: "Open a pull request that is fast to review: check the branch has no PR yet and the diff matches the goal, write a title in the repo's convention that says why the change matters, and a body that leads with the problem, then shows a Summary as the smallest useful visual (pseudocode, call tree, component tree, file tree, Mermaid or a diff sketch), and Evidence with a before and after. Use for /open-pr, open a PR, file a PR, create a pull request, write the PR body, or describe this PR."
license: MIT
metadata:
  adapted-from: "skills/engineering/pr in mattpocock/skills (https://github.com/mattpocock/skills/tree/abeeaf95660ba9e8b7c753eb38f441ca707a8823/skills/engineering/pr). Thanks to Matt Pocock for the original, which itself credits the show-me skill by Dex Horthy (HumanLayer)."
  adapted-from-file-pr: "skills/file-pr in t3dotgg/tstack (https://github.com/t3dotgg/tstack/tree/11e37a74d0a6868c121cd0910ab2b3bd9873b92a/skills/file-pr). Thanks to Theo Browne for the original."
  upstream-commit: "abeeaf95660ba9e8b7c753eb38f441ca707a8823"
  upstream-license: "MIT, Copyright (c) 2026 Matt Pocock, https://github.com/mattpocock/skills/blob/abeeaf95660ba9e8b7c753eb38f441ca707a8823/LICENSE"
  upstream-commit-file-pr: "11e37a74d0a6868c121cd0910ab2b3bd9873b92a"
  upstream-license-file-pr: "MIT, https://github.com/t3dotgg/tstack/blob/11e37a74d0a6868c121cd0910ab2b3bd9873b92a/LICENSE"
---

# Open PR

Open a pull request whose title and body let a reviewer see what changed and that it works, in that order. Write the text first; push the branch or run `gh pr create` only when the user asked to open the PR, otherwise stop at the text.

## Before writing

1. Check that no PR exists for this branch yet (`gh pr list --head <branch>`). If one does, update it instead of opening another.
2. Read the diff against the base branch (`git diff <default-branch>...HEAD`) and the commits (`git log --oneline <default-branch>..HEAD`). Make sure the contents match the goal, and describe what is in them, not what was intended.

## Title

PR titles usually become commit messages, so follow the repo's title convention (the `git-commits` rule when the repo has it; otherwise recent merged PRs and `git log`). Prefer a concise, human-readable title that says why the change matters, not how it was done: "cut websocket frame size by 70% with gzip" beats "negotiate permessage-deflate".

## Lead

Open the body, above `## Summary` and with no heading, with one or two plain sentences: the problem, from the user's original request, then the fix. Never lead with an inventory of what was removed or renamed. For example: "Retries ignored the configured timeout. Now the timeout always applies."

## Template

```markdown
<one or two plain sentences: the problem, then the fix>

## Summary

<diagram, diff-sketch, or tree>

## Evidence

- **Before:** <screenshot/output/failing test run>
  **After:** <screenshot/output/passing test run>
```

Skip filler preambles and keep prose brief. The lead is the first thing a reviewer reads, so it states the purpose of the PR. Use the repo's own domain terms, from its glossary or docs if it has one.

## Summary

Pick the smallest view that makes the key point (pseudocode, call tree, component tree, file tree, Mermaid, or a `diff` sketch of the existing shape) and place it next to the short text it supports. Keep only the calls, files, states and boundaries a reviewer needs.
## Evidence

Show that the change works, as a before and after.

- **Best: a screenshot**, when the environment can take one and the change is visual.
- **Next: executed output**: test results or console output. Name the exact test that failed before and passes now, and show it as pseudocode.
- If neither is possible, say so in one line and say what a reviewer can run to check it. Never invent output.

## No attribution footer

End the body with Evidence. Add no "Generated with ..." line or AI signature, and no `Co-Authored-By` trailer on commits: the `git-commits` rule forbids them and overrides any harness default.

## Before submitting

Check the title, body, quotes and attachments for secrets and private details (tokens, internal hostnames, customer data, personal paths), and remove them. Open the PR only after this check.
