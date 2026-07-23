import re
from dataclasses import dataclass
from typing import Protocol

_TEST_COUNT_RE = re.compile(r"(\d+)\s+(?:passed|passing)", re.IGNORECASE)

VALIDATION_RESULTS = ("passed", "failed_repro", "failed_tests", "failed_coverage_reduction")


class SandboxHandle(Protocol):
    """Minimal surface `SandboxValidator` needs from a running sandbox — a
    real Docker container (`sandbox/provisioner.py`'s `DockerSandboxHandle`)
    in production, a fake in tests, so validation logic is testable without a
    Docker daemon (Constitution Principle II)."""

    def write_file(self, path: str, content: str) -> None: ...

    def run(self, command: str) -> tuple[int, str]: ...


@dataclass
class ValidationOutcome:
    validation_result: str
    validation_notes: str | None = None


class SandboxValidator:
    """Applies a Fix Proposal diff inside a sandbox and validates it (FR-010,
    FR-011): confirms the original failure no longer reproduces, runs the
    full test suite, and rejects fixes that reduce test coverage of the
    failing scenario — a passing-test count for the full suite that drops
    below the pre-fix baseline is treated as coverage having been gamed away
    (e.g. the failing test deleted or skipped) rather than genuinely fixed."""

    def __init__(self, test_command: str = "npm test") -> None:
        self._test_command = test_command

    def validate(
        self,
        sandbox: SandboxHandle,
        diff: str,
        repro_command: str,
        baseline_test_count: int | None = None,
    ) -> ValidationOutcome:
        sandbox.write_file("fix.patch", diff)
        # --recount + --ignore-whitespace: LLM-generated diffs are frequently
        # correct in substance but slightly off on hunk line-count headers or
        # incidental whitespace — these make `git apply` tolerant of exactly
        # that class of near-miss without weakening what actually matters
        # (the content of the change).
        apply_exit, apply_output = sandbox.run(
            "git apply --recount --ignore-whitespace fix.patch"
        )
        if apply_exit != 0:
            return ValidationOutcome("failed_repro", f"Fix diff did not apply: {apply_output}")

        repro_exit, repro_output = sandbox.run(repro_command)
        if repro_exit != 0:
            return ValidationOutcome("failed_repro", repro_output)

        suite_exit, suite_output = sandbox.run(self._test_command)
        if suite_exit != 0:
            return ValidationOutcome("failed_tests", suite_output)

        if baseline_test_count is not None:
            match = _TEST_COUNT_RE.search(suite_output)
            post_fix_count = int(match.group(1)) if match else 0
            if post_fix_count < baseline_test_count:
                return ValidationOutcome(
                    "failed_coverage_reduction",
                    f"Test count dropped from {baseline_test_count} to {post_fix_count}",
                )

        return ValidationOutcome("passed")
