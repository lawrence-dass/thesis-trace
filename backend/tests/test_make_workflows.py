"""Run workflow targets in disposable repositories with no external services."""

import os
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
def stub_tools(tmp_path):
    directory = tmp_path / "bin"
    directory.mkdir()

    def install(**tools):
        for name, body in tools.items():
            path = directory / name
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o755)
        return {**os.environ, "PATH": f"{directory}{os.pathsep}{os.environ['PATH']}"}

    return install


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path, BASE_ENV)


def make_repo(tmp_path, committed_env):
    path = tmp_path / "main"
    path.mkdir()
    shutil.copyfile(ROOT / "Makefile", path / "Makefile")
    (path / "frontend").mkdir()
    (path / "backend").mkdir()
    (path / NEXT_ENV).write_text(committed_env)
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


# This repository's main commits the `next dev` form, and `next build` rewrites it to the
# `.next/types` form: the direction the fixtures above do not cover. Reproduced 2026-12-11
# with `make web-build` in a fresh worktree, which worktree-rm then refused to remove.
def test_worktree_rm_removes_the_build_rewrite_of_a_dev_committed_file(tmp_path):
    repo = make_repo(tmp_path, DEV_ENV)
    worktree = repo / ".worktrees/story"
    command(repo, "git", "worktree", "add", "-qb", "story", str(worktree))
    (worktree / NEXT_ENV).write_text(
        'import "./.next/types/routes.d.ts";\nimport "./.next/types/root-params.d.ts";\n'
    )

    command(repo, "make", "worktree-rm", "NAME=story")

    assert not worktree.exists()


def test_worktree_rm_preserves_a_manual_edit_to_a_dev_committed_file(tmp_path):
    repo = make_repo(tmp_path, DEV_ENV)
    worktree = repo / ".worktrees/story"
    command(repo, "git", "worktree", "add", "-qb", "story", str(worktree))
    edited = (
        'import "./.next/types/routes.d.ts";\nimport "./.next/types/root-params.d.ts";\n'
        "// manual change\n"
    )
    (worktree / NEXT_ENV).write_text(edited)

    result = command(repo, "make", "worktree-rm", "NAME=story", check=False)

    assert result.returncode != 0
    assert (worktree / NEXT_ENV).read_text() == edited


@pytest.mark.parametrize("web_ok", [True, False])
def test_wait_up_requires_a_successful_bounded_web_probe(repo, stub_tools, web_ok):
    env = stub_tools(
        date='if [ -f probed-web ]; then echo 1120; else echo 1000; fi',
        curl=(
            'echo "$*" >> probe-log\n'
            'case "$*" in */health) exit 0;; esac\n'
            'touch probed-web\n'
            'case "$*" in *--fail*) exit "$WEB_STATUS";; esac'
        ),
        sleep="exit 0",
    )
    env["WEB_STATUS"] = "0" if web_ok else "22"

    result = command(repo, "make", "wait-up", check=False, env=env)

    assert (result.returncode == 0) is web_ok
    assert ("up: api" in result.stdout) is web_ok
    assert ("not up after 120s" in result.stdout) is not web_ok
    assert (repo / "probe-log").read_text().splitlines() == [
        "--noproxy localhost --fail --silent --max-time 3 -o /dev/null http://localhost:8001/health",
        "--noproxy localhost --fail --silent --max-time 3 -o /dev/null http://localhost:3001/",
    ]


def test_wait_up_rejects_invalid_ports_before_probing(repo, stub_tools):
    env = stub_tools(curl="touch unexpected-probe")

    result = command(repo, "make", "wait-up", "WEB_PORT=65536", check=False, env=env)

    assert result.returncode != 0
    assert "valid TCP ports" in result.stdout
    assert not (repo / "unexpected-probe").exists()


def test_worktree_retries_setup_in_the_same_checkout_after_a_failed_install(repo, worktree, stub_tools):
    command(repo, "git", "remote", "add", "origin", str(repo))
    env = stub_tools(
        date="echo 2026-12-10",
        npm="test -f ../retry-ready",
        uv="touch ../backend-ready",
    )

    failed = command(worktree, "make", "worktree", "NAME=retry", check=False, env=env)

    target = repo / ".worktrees/retry"
    assert failed.returncode != 0
    assert (target / ".env").readlink() == Path("../../.env")
    before = command(target, "git", "rev-parse", "HEAD").stdout
    (target / "retry-ready").touch()
    env = stub_tools(date="echo 2026-12-11")

    result = command(worktree, "make", "worktree", "NAME=retry", env=env)

    assert "claude/retry-2026-12-10" in result.stdout
    assert command(target, "git", "rev-parse", "HEAD").stdout == before
    assert (target / "backend-ready").is_file()


def test_worktree_does_not_install_in_an_unregistered_directory(repo, stub_tools):
    directory = repo / ".worktrees/unregistered/frontend"
    directory.mkdir(parents=True)
    env = stub_tools(npm="touch unexpected-install")

    result = command(repo, "make", "worktree", "NAME=unregistered", check=False, env=env)

    assert result.returncode != 0
    assert "not a worktree of this repository" in result.stdout
    assert not (directory / "unexpected-install").exists()
