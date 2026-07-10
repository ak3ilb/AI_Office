---
name: code-review-meeting
description: Citation-based diff review with a bounded fix loop.
---

# Code Review Meeting

## Rounds
1. **Reviewer** reads the Developer's `git_diff` + design + acceptance criteria.
2. Reviewer returns a verdict: APPROVED or CHANGES_REQUESTED with findings.
   Each finding must cite file + line + failure mode, or it is dropped.
3. If CHANGES_REQUESTED, the Developer addresses findings and the loop repeats,
   up to `max_review_rounds`. After that, escalate to the user.

The Reviewer never edits code. Zero findings is a valid result.
