"""Run workflow targets in disposable repositories with no external services."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NEXT_ENV = Path("frontend/next-env.d.ts")
BASE_ENV = 'import "./.next/types/routes.d.ts";\nimport "./.next/types/root-params.d.ts";\n'
DEV_ENV = BASE_ENV.replace("./.next/types/", "./.next/dev/types/")


def command(cwd, *args, check=True, env=None):
    return subprocess.run(
        args, cwd=cwd, check=check, env=env, capture_output=True, text=True, timeout=15,
    )


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "main"
    path.mkdir()
    shutil.copyfile(ROOT / "Makefile", path / "Makefile")
    (path / "frontend").mkdir()
    (path / "backend").mkdir()
    (path / NEXT_ENV).write_text(BASE_ENV)
    (path / "backend/file").write_text("base\n")
    (path / ".gitignore").write_text(".worktrees/\n.env\n")
    command(path, "git", "init", "-qb", "main")
    command(path, "git", "add", ".")
    command(path, "git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
            "commit", "-qm", "Fixture")
    return path


@pytest.fixture
def worktree(repo):
    path = repo / ".worktrees/story"
    command(repo, "git", "worktree", "add", "-qb", "story", str(path))
    return path


@pytest.mark.parametrize("stage", [False, True])
def test_worktree_rm_preserves_edits_to_next_env(repo, worktree, stage):
    file = worktree / NEXT_ENV
    file.write_text(DEV_ENV + "// manual change\n")
    if stage:
        command(worktree, "git", "add", str(NEXT_ENV))

    result = command(repo, "make", "worktree-rm", "NAME=story", check=False)

    assert result.returncode != 0
    assert file.read_text() == DEV_ENV + "// manual change\n"


def test_worktree_rm_preserves_generated_file_when_other_edits_exist(repo, worktree):
    file = worktree / NEXT_ENV
    file.write_text(DEV_ENV)
    (worktree / "backend/file").write_text("manual change\n")

    result = command(repo, "make", "worktree-rm", "NAME=story", check=False)

    assert result.returncode != 0
    assert file.read_text() == DEV_ENV


def test_worktree_rm_never_restores_the_main_checkout(repo):
    (repo / ".worktrees/story").mkdir(parents=True)
    file = repo / NEXT_ENV
    file.write_text(DEV_ENV)

    result = command(repo, "make", "worktree-rm", "NAME=story", check=False)

    assert result.returncode != 0
    assert file.read_text() == DEV_ENV


def test_worktree_rm_removes_only_generated_changes_and_keeps_branch(repo, worktree):
    (worktree / NEXT_ENV).write_text(DEV_ENV)

    command(repo, "make", "worktree-rm", "NAME=story")

    assert not worktree.exists()
    command(repo, "git", "show-ref", "--verify", "refs/heads/story")
