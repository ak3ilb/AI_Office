# Rule: Evidence on Every Handoff

Each phase must deliver verifiable artifacts to the next phase — not opinions.

| Phase | Required artifact |
|-------|-------------------|
| Research | `research_report.md` with per-claim sources |
| Design | `design.md` + `task_plan.json` citing file paths |
| Development | `git_diff` of actual changes |
| Review | findings with file + line + failure mode |
| QA | `test_log` with command and exit code |

A phase that cannot produce its artifact is **blocked**, not "done". The
coordinator must not advance the workflow past a missing artifact.
