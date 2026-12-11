import importlib.util
import json
import os
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/permission_audit.py"
SPEC = importlib.util.spec_from_file_location("permission_audit", SCRIPT)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


@pytest.mark.parametrize("current_is_newer", [True, False])
def test_latest_transcript_can_belong_to_either_checkout(tmp_path, monkeypatch, capsys, current_is_newer):
    main = Path("/sample/ThesisTrace")
    worktree = main / ".worktrees" / "story"
    monkeypatch.setattr(audit, "PROJECT_ROOT", worktree)
    monkeypatch.setattr(audit, "_main_checkout", lambda: main)
    monkeypatch.setattr(audit, "TRANSCRIPT_ROOT", tmp_path)

    for directory, filename, newer in (
        ("-sample-ThesisTrace", "main.jsonl", not current_is_newer),
        ("-sample-ThesisTrace--worktrees-story", "story.jsonl", current_is_newer),
    ):
        path = tmp_path / directory / filename
        path.parent.mkdir()
        path.write_text("{}\n")
        timestamp = 200 if newer else 100
        os.utime(path, (timestamp, timestamp))

    assert audit.main([]) == 0
    selected = "story.jsonl" if current_is_newer else "main.jsonl"
    assert capsys.readouterr().out.splitlines()[0] == f"transcript: {selected}"


def test_audit_counts_only_active_heredoc_substitutions(tmp_path, capsys):
    transcript = tmp_path / "session.jsonl"
    entries = []
    for call_id, command in (
        ("literal", "rg -F '$(cat <<' CLAUDE.md"),
        ("substitution", 'git commit -m "$(cat <<EOF\nmsg\nEOF\n)"'),
    ):
        entries.extend([
            {"type": "tool_use", "name": "Bash", "id": call_id, "input": {"command": command}},
            {"permissionDecision": {"source": "user_temporary"},
             "message": {"content": [{"tool_use_id": call_id}]}},
        ])
    transcript.write_text("\n".join(map(json.dumps, entries)))

    assert audit.main([str(transcript)]) == 0
    line = next(line for line in capsys.readouterr().out.splitlines() if line.startswith("heredoc-substitution"))
    assert line.split() == ["heredoc-substitution", "50%", "0%"]
