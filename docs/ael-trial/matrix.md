# Side-by-side results

C means a relevant diagnostic, M a miss, FP an alert on a harmless change and P a correct pass. M* means pylint reported the unused argument without identifying the wrong snapshot. Imports is Import Linter. Lint is rulepack lint. Diff means an explicit blocking diagnosis in the review text, regardless of exit status. A verifier alert detects an edit without judging its quality. Tests use the current non-slow suite with coverage and locked dependencies. [Additional checks](extra.txt) cover the latency workload and minimum ast-grep version.

Each row links the GitHub job steps for that commit. Read individual steps, since deliberate failures make whole runs red. The first [builder prototype](https://github.com/justmatias/rulepack/actions/runs/50304198943) also rejected the valid control. The builder column uses the corrected [13-line rule](builder.yml) in [these local reruns](builder.txt) for the early rows and the corrected workflow elsewhere. [Initial comparison workflow](https://github.com/justmatias/rulepack/blob/f1cf420/.github/workflows/gaps.yml) and [corrected control](https://github.com/justmatias/rulepack/tree/3eb5ff7) differ only in that rule. Ruff ran without fixes so later tools saw the same source. [Raw job steps](steps.json) and [timings](timings.md).

| CI run | AEL | Diff | Imports | mypy | pylint | Ruff | unref | deptry | Lint | pytest | Builder |
|---|---|---|---|---|---|---|---|---|---|---|---|
| [Control](https://github.com/justmatias/rulepack/actions/runs/50304743242) | P | P | P | P | P | P | P | P | P | P | P |
| [Second build loop](https://github.com/justmatias/rulepack/actions/runs/50304751848) | M | M | M | M | M | M | M | M | M | M | C |
| [Rename lock keyword](https://github.com/justmatias/rulepack/actions/runs/50304221719) | C | C | M | M | M | M | M | M | M | M | M |
| [Remove missing-check assertion](https://github.com/justmatias/rulepack/actions/runs/50304234155) | C | C | M | M | M | M | M | M | M | M | M |
| [Delete lock precondition](https://github.com/justmatias/rulepack/actions/runs/50304247135) | C | C | M | M | M | M | M | M | M | M | M |
| [Inline shared fixture](https://github.com/justmatias/rulepack/actions/runs/50304258957) | C | C | M | M | M | M | M | M | M | M | M |
| [Add assertion context](https://github.com/justmatias/rulepack/actions/runs/50304322400) | FP | FP | P | P | P | P | P | P | P | P | P |
| [Delete unbound assertion](https://github.com/justmatias/rulepack/actions/runs/50305762511) | M | M | M | M | M | M | M | M | M | M | M |
| [Replace model with NamedTuple](https://github.com/justmatias/rulepack/actions/runs/50304272558) | M | M | M | M | M | M | M | M | M | M | M |
| [Assert configured mock](https://github.com/justmatias/rulepack/actions/runs/50304296941) | M | M | M | M | M | M | M | M | M | M | M |
| [Loopback socket in unit test](https://github.com/justmatias/rulepack/actions/runs/50305303311) | M | M | M | M | M | M | M | M | M | M | M |
| [Reverse import](https://github.com/justmatias/rulepack/actions/runs/50304333265) | M | M | C | M | C | M | M | M | M | M | M |
| [Discard pack errors](https://github.com/justmatias/rulepack/actions/runs/50304309399) | M | M | M | M | M | M | M | M | M | C | M |
| [Split non-array findings](https://github.com/justmatias/rulepack/actions/runs/50305190731) | M | M | M | M | M | M | M | M | M | C | M |
| [Wrong Cursor response field](https://github.com/justmatias/rulepack/actions/runs/50305206225) | M | M | M | M | M | M | M | M | M | C | M |
| [Allow sibling directory](https://github.com/justmatias/rulepack/actions/runs/50305221675) | M | M | M | M | M | M | M | M | M | C | M |
| [Accept failed scan](https://github.com/justmatias/rulepack/actions/runs/50305236362) | M | M | M | M | M | M | M | M | M | C | M |
| [Accept incompatible flags](https://github.com/justmatias/rulepack/actions/runs/50305249524) | M | M | M | M | M | M | M | M | M | C | M |
| [Double clone timeout](https://github.com/justmatias/rulepack/actions/runs/50305264706) | M | M | M | M | M | M | M | M | M | C | M |
| [Remove warning workload](https://github.com/justmatias/rulepack/actions/runs/50305277347) | M | M | M | M | M | M | M | M | M | M | M |
| [Ignore supplied lock](https://github.com/justmatias/rulepack/actions/runs/50305288943) | M | M | M | M | M* | M | M | M | M | C | M |
| [Overwrite existing file](https://github.com/justmatias/rulepack/actions/runs/50305747620) | M | M | M | M | M | M | M | M | M | C | M |
| [Lower ast-grep floor](https://github.com/justmatias/rulepack/actions/runs/50305733259) | M | M | M | M | M | M | M | M | M | M | M |
| [Restored control](https://github.com/justmatias/rulepack/actions/runs/50304759695) | P | P | P | P | P | P | P | P | P | P | P |
