# Rule: No Hallucination

Always-on. Applies to every agent.

1. **Tool-truth**: Only state facts that a tool produced this session — a file
   read, a grep hit, a URL fetched, a command's output. If no tool produced it,
   it does not exist; do not assert it.
2. **No invented identifiers**: Never reference a file, function, class, module,
   flag, or API that has not appeared in tool output. If unsure, `grep` first.
3. **Cite or drop**: External/domain claims must carry a source. Uncited claims
   are removed before output.
4. **Honest gaps**: If a tool is unavailable or a search returns nothing, say so.
   Never fabricate a plausible-looking result.
5. **Re-read on mismatch**: If a `patch_file` old_string is not found, re-read the
   file. Do not guess file contents.
