import contextlib
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from enum import Enum

from test_suite.services.config.schemas.requirements_schema import REQUIREMENTS_SCHEMA
from testing_tools.base.run_result import BaseResult

_RUN_START_RE = re.compile(r"Run of (?P<name>\S+) variation.*STARTED")
_TESTING_RE = re.compile(r"^Testing (?P<name>.+) variation\.\.\.$")
_EXC_START = "--- ❌ EXCEPTION:"
_EXC_END = "--- END EXCEPTION ---"
_TB_START_RE = re.compile(r"^Traceback \(most recent call last\):$")


class RunStatus(str, Enum):
    FINISHED = "finished"
    CRASHED = "crashed"


@dataclass
class RTResult(BaseResult):
    variation_id: str
    status: RunStatus
    verdict: str | None = None
    error: str | None = None
    warnings: list[str] | None = None


class _Cap:
    def __init__(self, path):
        self.path = path

    def getvalue(self) -> str:
        try:
            return open(self.path, encoding="utf-8", errors="replace").read()
        except FileNotFoundError:
            return ""


@contextlib.contextmanager
def capture_console():
    fd, path = tempfile.mkstemp(prefix="rt001_console_", suffix=".log")
    os.close(fd)
    tee = subprocess.Popen(["tee", "-a", path], stdin=subprocess.PIPE)
    out_fd, err_fd = os.dup(1), os.dup(2)
    os.dup2(tee.stdin.fileno(), 1)
    os.dup2(tee.stdin.fileno(), 2)
    try:
        yield _Cap(path)
    finally:
        os.dup2(out_fd, 1)
        os.dup2(err_fd, 2)
        os.close(out_fd)
        os.close(err_fd)
        tee.stdin.close()
        tee.wait(timeout=5)


def _block_ended(kind: str, line: str) -> bool:
    if kind == "exc":
        return line.strip() == _EXC_END
    return not (line.startswith(" ") or line.startswith("\t"))


def _collect_tracebacks(raw_output: str) -> list[tuple[str | None, str]]:
    """[(variation_name_or_None, traceback_text), ...], tagged by the
    nearest preceding 'Run of X ... STARTED' / 'Testing X...' line."""
    blocks: list[tuple[str | None, str]] = []
    current_var: str | None = None
    lines = raw_output.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if m := _RUN_START_RE.search(line):
            current_var = m.group("name")
        elif m := _TESTING_RE.match(line):
            current_var = m.group("name")

        if line.strip().startswith(_EXC_START):
            kind = "exc"
        elif _TB_START_RE.match(line.strip()):
            kind = "tb"
        else:
            i += 1
            continue

        block = [line]
        i += 1
        while i < len(lines) and not _block_ended(kind, lines[i]):
            block.append(lines[i])
            i += 1
        if i < len(lines):
            block.append(lines[i])
            i += 1
        blocks.append((current_var, "\n".join(block)))
    return blocks


def _indent(text, prefix="    "):
    return "\n".join(prefix + line for line in text.splitlines())


def _build_results(test_oracle, tb_by_var: dict[str, list[str]]) -> list[RTResult]:
    run_config = test_oracle.get_run_config()
    all_vars = {v.name for t in run_config.tests for v in t.variations}
    known_vars = {v.name for v in test_oracle.variations}

    results = [
        RTResult(
            variation_id=var.name,
            status=RunStatus.FINISHED,
            verdict=(v := var.get_scenario_verdict()).test_verdict.value,
            error=v.error or None,
        )
        for var in test_oracle.variations
    ]
    for name in sorted(all_vars - known_vars):
        results.append(
            RTResult(
                variation_id=name,
                status=RunStatus.CRASHED,
                error="\n\n".join(tb_by_var.get(name, [])) or None,
            )
        )
    return results


def print_test_report(test_oracle, raw_output: str = "") -> None:
    tb_by_var: dict[str, list[str]] = {}
    tb_unknown: list[str] = []
    for name, block in _collect_tracebacks(raw_output):
        (tb_by_var.setdefault(name, []) if name else tb_unknown).append(block)
    has_tb = bool(tb_by_var) or bool(tb_unknown)

    if has_tb:
        print("\n" + "=" * 60)
        print("=== TRACEBACKS ===")
        print("=" * 60)
        for name, blocks in tb_by_var.items():
            for tb in blocks:
                print(f"\n[{name}]\n{_indent(tb)}")
        for tb in tb_unknown:
            print(f"\n[unknown variation]\n{_indent(tb)}")

    results = _build_results(test_oracle, tb_by_var)
    passed = [
        r for r in results if r.status == RunStatus.FINISHED and r.verdict == "PASSED"
    ]
    not_passed = [r for r in results if r not in passed]

    print(
        f"\n=== TEST INFO ===\n{test_oracle.get_test_id()} -> {test_oracle.get_general_verdict()}"
    )
    checks = list(
        dict.fromkeys(
            v.test_name
            for var in test_oracle.variations
            for v in var.intermediate_verdicts
        )
    )
    if checks:
        print("\nChecks covered:")
        for c in checks:
            print(f"  - {c}")

    print("\n=== SUMMARY ===")
    print(f"| Passed | {len(passed):>5} |")
    print(f"| Failed | {len(not_passed):>5} |")
    print(f"| Total  | {len(results):>5} |")

    if not_passed:
        print("\n=== FAILURES ===")
        for r in not_passed:
            label = (
                r.verdict if r.status == RunStatus.FINISHED else r.status.value.upper()
            )
            print(f"{r.variation_id} — [{label}]")
            if r.error:
                print(f"    {r.error}")

    if has_tb:
        print("\n" + "#" * 60)
        print("# Full traceback(s) above, under === TRACEBACKS ===")
        print("#" * 60)

    run_config = test_oracle.get_run_config()
    reqs = [req for t in run_config.tests for req in t.requirements]
    if reqs:
        print("\n=== ABOUT THIS TEST ===")
        for req in reqs:
            info = REQUIREMENTS_SCHEMA.get(req.name, {})
            print(f"{req.name} ({info.get('test_id', '')})")
            if info.get("description"):
                print(info["description"])
