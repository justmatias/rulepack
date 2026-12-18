# Review evidence

Reviewed resolved and unresolved threads and conversation comments for the 15 PRs in the replay plus [#252](https://github.com/justmatias/rulepack/pull/252). The latter records the shared fixture, state assertions, one loader, dry-run consistency and refusal cases. The fixture and precondition probes in the matrix reproduce the first two omissions against current checks. Historical green checks on the earlier review head were not assumed. [#505](https://github.com/justmatias/rulepack/pull/505) and [#506](https://github.com/justmatias/rulepack/pull/506) had automated test naming comments. Those are excluded from human-only findings.

The [six manual review rules](https://github.com/justmatias/rulepack/blob/e68f40b/AGENTS.md#review-rules) correspond to the fixture, lock precondition, second loop, NamedTuple, loopback and mock rows in [the matrix](matrix.md). The socket is local to the process and exercises real TCP without contacting an external service.

## Replay

Each parent and head received the same [fresh spec](https://github.com/justmatias/rulepack/tree/ac9dac7/.ael) in synthetic commits. The parent retained its real ancestry. Each row links the real change and the captured Windows outputs. The history command reports the synthetic introduction of the spec. It cannot recover old decisions. Pin ran last and was restored. See [the unqualified symbol comparison](portable.txt).

| PR | Diff | Vet | Check | Pin | History |
|---|---|---|---|---|---|
| [#522](https://github.com/justmatias/rulepack/commit/e68f40b74a18898aa968bed25c6bab095995ab4d) | [diff](e68f40b-diff.txt) | [vet](e68f40b-vet.txt) | [check](e68f40b-check.txt) | [pin](e68f40b-pin.txt) | [history](e68f40b-history.txt) |
| [#521](https://github.com/justmatias/rulepack/commit/e84995b65ff060b482927ce9e20a6c366534ff5b) | [diff](e84995b-diff.txt) | [vet](e84995b-vet.txt) | [check](e84995b-check.txt) | [pin](e84995b-pin.txt) | [history](e84995b-history.txt) |
| [#520](https://github.com/justmatias/rulepack/commit/bfa25d6c1fc6f69db71ab8da676f9c282e5da2ad) | [diff](bfa25d6-diff.txt) | [vet](bfa25d6-vet.txt) | [check](bfa25d6-check.txt) | [pin](bfa25d6-pin.txt) | [history](bfa25d6-history.txt) |
| [#519](https://github.com/justmatias/rulepack/commit/3ded279a4ba8fbd6570113ad43cbf7a0c0d04f8b) | [diff](3ded279-diff.txt) | [vet](3ded279-vet.txt) | [check](3ded279-check.txt) | [pin](3ded279-pin.txt) | [history](3ded279-history.txt) |
| [#518](https://github.com/justmatias/rulepack/commit/fa2a237d7f03abe30854fc7d280302635e9cf645) | [diff](fa2a237-diff.txt) | [vet](fa2a237-vet.txt) | [check](fa2a237-check.txt) | [pin](fa2a237-pin.txt) | [history](fa2a237-history.txt) |
| [#517](https://github.com/justmatias/rulepack/commit/23b9396bfd5408dd2a1d4a341f421bb5d26c11eb) | [diff](23b9396-diff.txt) | [vet](23b9396-vet.txt) | [check](23b9396-check.txt) | [pin](23b9396-pin.txt) | [history](23b9396-history.txt) |
| [#510](https://github.com/justmatias/rulepack/commit/19cd970d51cc4a55bde33a526cdff61d4e2fc6ba) | [diff](19cd970-diff.txt) | [vet](19cd970-vet.txt) | [check](19cd970-check.txt) | [pin](19cd970-pin.txt) | [history](19cd970-history.txt) |
| [#516](https://github.com/justmatias/rulepack/commit/051376f505965d79f454517440ca25725054c4d7) | [diff](051376f-diff.txt) | [vet](051376f-vet.txt) | [check](051376f-check.txt) | [pin](051376f-pin.txt) | [history](051376f-history.txt) |
| [#514](https://github.com/justmatias/rulepack/commit/f54f24149070a3706c6612b1da4d4b00040c0468) | [diff](f54f241-diff.txt) | [vet](f54f241-vet.txt) | [check](f54f241-check.txt) | [pin](f54f241-pin.txt) | [history](f54f241-history.txt) |
| [#507](https://github.com/justmatias/rulepack/commit/5a62de0c42279719c8ec649ef993ddfbb1560aa9) | [diff](5a62de0-diff.txt) | [vet](5a62de0-vet.txt) | [check](5a62de0-check.txt) | [pin](5a62de0-pin.txt) | [history](5a62de0-history.txt) |
| [#508](https://github.com/justmatias/rulepack/commit/98ebc5fba814b56d5d4b456979e20741640523e0) | [diff](98ebc5f-diff.txt) | [vet](98ebc5f-vet.txt) | [check](98ebc5f-check.txt) | [pin](98ebc5f-pin.txt) | [history](98ebc5f-history.txt) |
| [#506](https://github.com/justmatias/rulepack/commit/d5250354c465adebd448d79dd4e19ebfabef1847) | [diff](d525035-diff.txt) | [vet](d525035-vet.txt) | [check](d525035-check.txt) | [pin](d525035-pin.txt) | [history](d525035-history.txt) |
| [#505](https://github.com/justmatias/rulepack/commit/181d9972810eca4c4f8e48bbd39b1a44285c9507) | [diff](181d997-diff.txt) | [vet](181d997-vet.txt) | [check](181d997-check.txt) | [pin](181d997-pin.txt) | [history](181d997-history.txt) |
| [#504](https://github.com/justmatias/rulepack/commit/6ecd86cddc831797e8c79cfb6b0407296342788f) | [diff](6ecd86c-diff.txt) | [vet](6ecd86c-vet.txt) | [check](6ecd86c-check.txt) | [pin](6ecd86c-pin.txt) | [history](6ecd86c-history.txt) |
| [#503](https://github.com/justmatias/rulepack/commit/dbc0bc72296aec50218397a54eb78ee2ee05441b) | [diff](dbc0bc7-diff.txt) | [vet](dbc0bc7-vet.txt) | [check](dbc0bc7-check.txt) | [pin](dbc0bc7-pin.txt) | [history](dbc0bc7-history.txt) |
