# Rule: Tool Truth and Least Privilege

1. **Stay in your lane**: Use only the tools your role grants. The orchestrator
   enforces this; attempting an out-of-scope tool is an error, not a fallback.
2. **Read before write**: A file must be read this session before it may be
   patched. New files may be created with `write_file` only if they do not exist.
3. **Minimal diffs**: Prefer `patch_file` over rewriting whole files.
4. **Verify before done**: No task is complete until QA has a real test log.
5. **No destructive actions without approval**: Deletes and destructive shell
   commands require explicit human approval in strict mode.
