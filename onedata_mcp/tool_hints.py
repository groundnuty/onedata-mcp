"""What each tool tells clients of itself: the hints of MCP's `ToolAnnotations` (design/54).

The specification (2025-11-25, and the same words in 2026-07-28):

- `readOnlyHint`: "the tool does not modify its environment". Default: false.
- `destructiveHint`: "may perform destructive updates … If false, the tool performs only additive
  updates." Default: true.
- `idempotentHint`: "calling the tool repeatedly with the same arguments will have no additional
  effect on its environment". Default: false.
- `openWorldHint`: "may interact with an "open world" of external entities. If false, the tool's
  domain of interaction is closed." Default: true.

The second and third mean something only for a tool that does not only read, so reads leave them
out. A tool without hints is taken for one that writes, destroys and reaches anywhere.

No tool here reaches beyond the Onedata services that the deploy configured, and none takes an
address, so the world of all of them is closed. That says nothing of who wrote what they return: a
shared space holds other people's files.

Hints are part of a tool's surface (its hash covers them), and clients act on them: Claude Code
runs reads side by side and may repeat a read or an idempotent call whose answer was lost; Codex
asks before a call that is destructive or open. So a hint must be true of every input.
"""

from mcp.types import ToolAnnotations

READS = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

# Only adds, and the same call again adds nothing more: what is there is refused or kept
ADDS_ONCE = ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=False)

# Only adds, and the same call again adds once more: a second requirement, a second transfer
ADDS_AGAIN = ToolAnnotations(destructiveHint=False, idempotentHint=False, openWorldHint=False)

# Replaces or removes, and the same call again changes nothing more
REPLACES_OR_REMOVES = ToolAnnotations(
    destructiveHint=True, idempotentHint=True, openWorldHint=False
)

# Takes something from its place; what the same call would do then depends on what is there
MOVES = ToolAnnotations(destructiveHint=True, idempotentHint=False, openWorldHint=False)
