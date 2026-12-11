"""The Bash command-shape hook refuses the shapes that force a manual approval, and only those.

Runs the hook exactly as Claude Code does: JSON on stdin, exit code and stderr out. The
refused commands are real ones from the 2026-12-10 audit (shortened); the allowed ones are
the shapes the project's allow rules and auto mode approve silently. A hook that blocked
an ordinary command would be worse than the prompts it replaces, so the allowed list
matters as much as the refused one.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / ".claude" / "hooks" / "command_shape_guard.py"


def run_hook(payload: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOK)], input=payload, capture_output=True, text=True, check=False
    )


def bash(command: str) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


@pytest.mark.parametrize(
    "command, label",
    [
        ("W=/Users/x/ThesisTrace/.worktrees/a; grep -n foo $W/backend/app.py", "var-prefix"),
        ('W="/Users/x/app"; ls $W', "var-prefix"),
        ("F=/tmp/out.txt; grep -c x $F", "var-prefix"),
        ("dir=/Users/x/ThesisTrace/frontend; ls $dir", "var-prefix"),
        ("PYTHONPATH=backend pytest -q", "var-prefix"),
        ("  TEST_DATABASE_URL=x make test", "var-prefix"),
        ("cd backend && make test", "cd-prefix"),
        ("cd /Users/x/ThesisTrace/frontend && npm test", "cd-prefix"),
        ("for t in AAPL MSFT; do curl -s http://localhost:8001/api/companies/$t; done", "shell-loop"),
        ("until curl -s -o /dev/null http://localhost:3001/; do sleep 1; done", "shell-loop"),
        ("while true; do sleep 1; done", "shell-loop"),
        ('gh pr create --title t --body "$(cat <<\'EOF\'\nbody\nEOF\n)"', "heredoc-substitution"),
        ('git commit -m "$(cat <<EOF\nmsg\nEOF\n)"', "heredoc-substitution"),
    ],
)
def test_refuses_shapes_that_need_a_manual_approval(command, label):
    result = run_hook(bash(command))
    assert result.returncode == 2
    assert f"({label})" in result.stderr
    assert "CLAUDE.md" in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        "make test",
        "make -C /Users/x/ThesisTrace/.worktrees/a test-one T=tests/test_x.py",
        "git -C /Users/x/ThesisTrace status --short",
        "grep -n pattern /Users/x/ThesisTrace/backend/scoring/piotroski.py",
        "docker exec thesistrace-pg psql -U postgres -d thesistrace -c 'select 1'",
        "gh pr create --title t --body-file /private/tmp/body.md",
        "git commit -q -m 'Ops 39b: one line message'",
        "make test 2>&1 | tail -1",
        "ls -la /Users/x/ThesisTrace/.claude/hooks/",
        # Words that only CONTAIN the refused shapes are fine.
        "grep -n 'for t in' /Users/x/script.sh",
        "rg -F '$(cat <<' CLAUDE.md",
        r'rg -F "\$(cat <<" CLAUDE.md',
        "echo cd-prefix",
        "make py F=scripts/x.py",
        "forecast --help",
        "make py F=scripts/check.py ARGS='--a=b'",
    ],
)
def test_lets_ordinary_commands_through(command):
    result = run_hook(bash(command))
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_the_hook_is_registered_for_bash():
    """A hook file that settings.json does not register guards nothing."""
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
    commands = [
        hook["command"]
        for entry in settings["hooks"]["PreToolUse"]
        if entry.get("matcher") == "Bash"
        for hook in entry["hooks"]
    ]
    assert any("command_shape_guard.py" in c for c in commands)


@pytest.mark.parametrize(
    "payload",
    ["", "not json", json.dumps({"tool_input": {}}), json.dumps({"tool_input": {"command": 7}})],
)
def test_never_blocks_what_it_cannot_read(payload):
    assert run_hook(payload).returncode == 0
