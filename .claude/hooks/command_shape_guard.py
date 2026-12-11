"""PreToolUse hook: refuse Bash commands whose SHAPE forces Lawrence to approve by hand.

A permission rule matches from the START of a command, so `Bash(make *)` matches
`make test` but not `W=/x; make test`, `cd backend && make test` or a `for` loop around
it. Auto mode then escalates those to a manual prompt, whatever the command does.

Measured 2026-12-10 with `make permissions-audit` over 7 sessions: 366 manual approvals
of shell commands, 60% starting with a variable assignment (`W=/path; grep … $W/…`), the
habit that replaced `cd` after CLAUDE.md banned `cd` on 2026-10-08. A written rule was
followed by substitution, so this hook enforces the mechanism instead of naming the
symptom.

Refusing costs nothing: the agent sees the reason and rewrites the command in its next
call, and Lawrence never sees a prompt. Exit 2 blocks the call and returns stderr to the
agent. Anything unparseable is let through (exit 0): this hook must never be the reason
a command cannot run. Lawrence's own `!` commands do not pass through it.

`scripts/permission_audit.py` counts these same shapes from SHAPES, so the measurement
and the guard cannot disagree about what a shape is.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator

# (label, pattern, why it is refused, what to do instead)
SHAPES: tuple[tuple[str, re.Pattern[str], str, str], ...] = (
    (
        "var-prefix",
        re.compile(r"^\s*[A-Za-z_][A-Za-z0-9_]*="),
        "starts with a variable assignment (`W=…;` or `FOO=bar cmd`)",
        "Type the full absolute path in the command itself. Environment values belong in a make target.",
    ),
    (
        "cd-prefix",
        re.compile(r"^\s*cd\s"),
        "starts with `cd`",
        "Use absolute paths, `git -C <dir>` or `make -C <dir> <target>`.",
    ),
    (
        "shell-loop",
        re.compile(r"^\s*(for|while|until)\s"),
        "is a shell loop",
        "Make one call per item (in parallel), add a make target, or use `make wait-up` to wait for servers.",
    ),
    (
        "heredoc-substitution",
        re.compile(r"\$\(\s*cat\s*<<"),
        "builds text with `$(cat <<…)`",
        "Write the text to a file with the Write tool, then pass the file (`--body-file`, `git commit -F`).",
    ),
)


def _has_heredoc_substitution(command: str, pattern: re.Pattern[str]) -> bool:
    """Find the substitution opener without treating quoted search text as shell code."""
    quote = None
    index = 0
    while index < len(command):
        char = command[index]
        if char == "\\" and quote != "'":
            index += 2
            continue
        if char == quote:
            quote = None
        elif quote is None and char in ("'", '"'):
            quote = char
        elif char == "$" and quote != "'" and pattern.match(command, index):
            return True
        index += 1
    return False


def matching_shapes(command: str) -> Iterator[tuple[str, str, str]]:
    """Yield the definitions of the shapes this command would be refused for."""
    for label, pattern, why, instead in SHAPES:
        matched = (
            _has_heredoc_substitution(command, pattern)
            if label == "heredoc-substitution"
            else pattern.search(command) is not None
        )
        if matched:
            yield label, why, instead


def refusal(command: str) -> str | None:
    """The message for a refused command, or None when its shape is fine."""
    match = next(matching_shapes(command), None)
    if match is None:
        return None
    label, why, instead = match
    return (
        f"Refused by .claude/hooks/command_shape_guard.py ({label}): this command {why}. "
        "A permission rule matches from the start of a command, so this shape would need "
        f"Lawrence to approve it by hand. {instead} "
        "See CLAUDE.md, 'Command shapes that defeat auto mode'."
    )


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        command = payload["tool_input"]["command"]
    except (ValueError, KeyError, TypeError):
        return 0
    if not isinstance(command, str):
        return 0
    message = refusal(command)
    if message is None:
        return 0
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
