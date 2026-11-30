"""Shared helpers for the course checks in this work/ directory.

Everything here works on temporary copies: the exercise is copied (including
dotfiles) into a fresh temporary directory, the maintained reference is
substituted for the learner stub *only in that copy*, and the track's own
entry point ``bin/validate_one_exercise`` is run there.  Nothing in the
working tree is rewritten.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent

TAP_PLAN = re.compile(r"^1\.\.(\d+)\s*$")
TAP_LINE = re.compile(r"^(ok|not ok) (\d+) (.*?)(?: # (skip|SKIP)\b.*)?$")


class CheckFailed(Exception):
    """Raised when an assertion in a check does not hold."""


# --------------------------------------------------------------------------
# environment


def find_bash4() -> str:
    """Return a bash >= 4 (validate_one_exercise uses ``readarray``)."""
    candidates = [shutil.which("bash"), "/opt/homebrew/bin/bash",
                  "/usr/local/bin/bash", "/usr/bin/bash", "/bin/bash"]
    for cand in candidates:
        if not cand or not os.path.exists(cand):
            continue
        out = subprocess.run([cand, "-c", "echo ${BASH_VERSINFO[0]}"],
                             capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip().isdigit() and int(out.stdout) >= 4:
            return cand
    raise CheckFailed("bash >= 4 is required (bin/validate_one_exercise uses readarray)")


def child_env(extra_path: list[str] | None = None) -> dict:
    env = dict(os.environ)
    bash_dir = os.path.dirname(find_bash4())
    env["PATH"] = os.pathsep.join((extra_path or []) + [bash_dir, env.get("PATH", "")])
    env.pop("BATS_RUN_SKIPPED", None)  # validate_one_exercise sets it itself
    return env


def require_tools(*tools: str) -> None:
    missing = [t for t in tools if shutil.which(t) is None]
    if missing:
        raise CheckFailed(f"missing required tools: {', '.join(missing)}")


def _first_line(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except Exception as exc:  # pragma: no cover - informational only
        return f"unavailable ({exc})"


def tool_versions() -> dict:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "gawk": _first_line(["gawk", "--version"]),
        "bats": _first_line(["bats", "--version"]),
        "bash": _first_line([find_bash4(), "--version"]),
        "jq": _first_line(["jq", "--version"]),
        "git_head": _first_line(["git", "-C", str(REPO), "rev-parse", "HEAD"]),
    }


# --------------------------------------------------------------------------
# exercise metadata


def exercise_dir(slug: str) -> pathlib.Path:
    path = REPO / "exercises" / "practice" / slug
    if not path.is_dir():
        raise CheckFailed(f"no such exercise: {path}")
    return path


def load_config(slug: str) -> dict:
    """Resolve solution/test/example paths from .meta/config.json."""
    ex = exercise_dir(slug)
    files = json.loads((ex / ".meta" / "config.json").read_text())["files"]
    example = (files.get("example") or files.get("exemplar"))[0]
    return {
        "dir": ex,
        "solution": files["solution"][0],
        "test": files["test"][0],
        "example": example,
        "editor": list(files.get("editor", [])),
    }


def learner_files(cfg: dict) -> list[pathlib.Path]:
    return [cfg["dir"] / cfg["solution"], cfg["dir"] / cfg["test"]] + \
        [cfg["dir"] / e for e in cfg["editor"]]


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hash_learner_files(cfg: dict) -> dict:
    return {str(p.relative_to(REPO)): sha256(p) for p in learner_files(cfg)}


def stub_is_unsolved(cfg: dict) -> dict:
    """Run the learner stub (read-only) and confirm it still refuses to work."""
    with tempfile.TemporaryDirectory(prefix="stub-") as tmp:
        stub = pathlib.Path(tmp) / cfg["solution"]
        shutil.copy2(cfg["dir"] / cfg["solution"], stub)
        out = subprocess.run(["gawk", "-f", str(stub)], stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, cwd=tmp, timeout=30)
    return {
        "returncode": out.returncode,
        "stderr": out.stderr.strip(),
        "unsolved": out.returncode != 0 and "Implement this solution" in out.stderr,
    }


# --------------------------------------------------------------------------
# running the track's validator on an isolated copy


def parse_tap(text: str) -> dict:
    plan = None
    tests = []
    for line in text.splitlines():
        m = TAP_PLAN.match(line)
        if m:
            plan = int(m.group(1))
            continue
        m = TAP_LINE.match(line)
        if m:
            tests.append({
                "status": m.group(1),
                "number": int(m.group(2)),
                "name": m.group(3).strip(),
                "skipped": m.group(4) is not None,
            })
    executed = [t for t in tests if not t["skipped"]]
    return {
        "plan": plan,
        "executed": len(executed),
        "passed": sum(t["status"] == "ok" for t in executed),
        "failed": sum(t["status"] == "not ok" for t in executed),
        "skipped": sum(t["skipped"] for t in tests),
        "tests": tests,
    }


def run_validator(slug: str, reference: pathlib.Path | None = None,
                  bats_filter: str | None = None, timeout: int = 300) -> dict:
    """Copy the exercise, substitute ``reference`` in the copy and run
    ``bin/validate_one_exercise exercises/practice/<slug>`` there.

    ``bats_filter`` narrows the test selection through a tiny ``bats`` shim
    placed first on PATH, so the real track entry point is still used.
    """
    cfg = load_config(slug)
    reference = pathlib.Path(reference) if reference else cfg["dir"] / cfg["example"]
    with tempfile.TemporaryDirectory(prefix=f"{slug}-") as tmp:
        root = pathlib.Path(tmp)
        (root / "bin").mkdir()
        shutil.copy2(REPO / "bin" / "validate_one_exercise", root / "bin")
        copy = root / "exercises" / "practice" / slug
        shutil.copytree(cfg["dir"], copy)  # copytree keeps dotfiles (.meta, .docs)
        # substitute the reference only inside the copy
        shutil.copy2(reference, copy / cfg["example"])
        shutil.copy2(reference, copy / cfg["solution"])
        extra = []
        if bats_filter is not None:
            shim_dir = root / "shim"
            shim_dir.mkdir()
            real_bats = shutil.which("bats")
            shim = shim_dir / "bats"
            shim.write_text("#!/bin/sh\nexec " + json.dumps(real_bats) +
                            " --filter " + json.dumps(bats_filter) + ' "$@"\n')
            shim.chmod(0o755)
            extra.append(str(shim_dir))
        proc = subprocess.run(
            [find_bash4(), "bin/validate_one_exercise", f"exercises/practice/{slug}"],
            cwd=root, env=child_env(extra), capture_output=True, text=True,
            timeout=timeout,
        )
    result = parse_tap(proc.stdout)
    result.update({
        "command": f"bin/validate_one_exercise exercises/practice/{slug}",
        "reference": str(reference.relative_to(REPO)) if reference.is_relative_to(REPO) else str(reference),
        "filter": bats_filter,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    })
    return result


def verdict(result: dict, named_cases: list[str] = ()) -> list[str]:
    """Return a list of problems; empty means the run is a real, full pass."""
    problems = []
    if result["returncode"] != 0:
        problems.append(f"child exit status {result['returncode']}")
    if not result["plan"] or result["executed"] == 0:
        problems.append("zero tests executed")
    if result["plan"] is not None and result["plan"] != len(result["tests"]):
        problems.append(f"TAP plan {result['plan']} != {len(result['tests'])} reported")
    if result["failed"]:
        problems.append(f"{result['failed']} assertion failure(s)")
    if result["skipped"]:
        problems.append(f"{result['skipped']} test(s) skipped")
    passed = {t["name"] for t in result["tests"] if t["status"] == "ok" and not t["skipped"]}
    for name in named_cases:
        if name not in passed:
            problems.append(f"named case did not pass: {name!r}")
    return problems


# --------------------------------------------------------------------------
# reporting


class Report:
    """Collects named assertions and writes evidence next to check.py."""

    def __init__(self, task: str):
        self.task = task
        self.items: list[dict] = []
        self.evidence: dict = {"task": task, "tool_versions": tool_versions()}

    def check(self, name: str, ok: bool, expected=None, actual=None) -> bool:
        self.items.append({"check": name, "ok": bool(ok),
                           "expected": expected, "actual": actual})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        if not ok:
            print(f"       expected: {expected!r}\n       actual:   {actual!r}")
        return bool(ok)

    def save(self, name: str, content) -> None:
        path = HERE / name
        if isinstance(content, (dict, list)):
            content = json.dumps(content, indent=2, sort_keys=True) + "\n"
        path.write_text(content)

    def finish(self) -> int:
        failed = [i for i in self.items if not i["ok"]]
        self.evidence["checks"] = self.items
        self.evidence["summary"] = {"total": len(self.items), "failed": len(failed)}
        self.save("results.json", self.evidence)
        self.save("tool-versions.json", self.evidence["tool_versions"])
        print(f"\n{self.task}: {len(self.items) - len(failed)}/{len(self.items)} checks passed")
        if not self.items:
            print("no checks ran", file=sys.stderr)
            return 1
        return 1 if failed else 0


def strip_output(result: dict) -> dict:
    """A compact, deterministic view of a run for the evidence files."""
    return {k: result[k] for k in
            ("command", "reference", "filter", "returncode", "plan", "executed",
             "passed", "failed", "skipped", "tests")}
