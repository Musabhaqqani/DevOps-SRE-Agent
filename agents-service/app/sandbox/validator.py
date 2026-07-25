import re
from dataclasses import dataclass
from typing import Protocol

from app.tracing import tracer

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


def apply_diff(
    sandbox: SandboxHandle, diff: str, patch_filename: str = "fix.patch"
) -> tuple[bool, str]:
    """Writes `diff` into `sandbox` and applies it, trying progressively
    more tolerant strategies. LLM-generated diffs vary in exactly how
    they're imperfect: `git apply --recount --ignore-whitespace` tolerates
    a miscounted hunk line-count header or incidental whitespace, but
    rejects outright a hunk whose declared line position is a few lines
    off (e.g. it didn't fully account for an earlier, unrelated edit
    elsewhere in the file) — `patch -p1 --fuzz` searches past that instead
    of giving up. Separately, a diff sometimes omits the standard `a/`/`b/`
    path prefix (`--- routes/foo.js` instead of `--- a/routes/foo.js`),
    which makes `-p1`'s one-component strip remove part of the real path
    instead — `-p0` (no strip) is what that shape of diff actually needs.
    Shared by sandbox validation (`SandboxValidator`) and the real deploy
    step (`app/agents/live_deploy.py`'s `LiveDeployer`) so both apply a
    candidate fix the exact same, equally-tolerant way — a fix that
    validates is guaranteed to also be deployable.

    Returns `(applied, detail)`; `detail` is git apply's error output on
    failure (useful as a human-readable failure reason), empty on success.
    """
    sandbox.write_file(patch_filename, diff)
    apply_exit, apply_output = sandbox.run(
        f"git apply --recount --ignore-whitespace {patch_filename}"
    )
    if apply_exit == 0:
        return True, ""

    for strip_level in (1, 0):
        patch_exit, _patch_output = sandbox.run(
            f"patch -p{strip_level} --fuzz=5 --no-backup-if-mismatch -i {patch_filename}"
        )
        if patch_exit == 0:
            return True, ""

    return False, apply_output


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
        with tracer.start_as_current_span(
            "sandbox.validate",
            attributes={
                "sandbox.repro_command": repro_command,
                "sandbox.test_command": self._test_command,
            },
        ) as span:
            outcome = self._validate(sandbox, diff, repro_command, baseline_test_count)
            span.set_attribute("sandbox.validation_result", outcome.validation_result)
            return outcome

    def _validate(
        self,
        sandbox: SandboxHandle,
        diff: str,
        repro_command: str,
        baseline_test_count: int | None,
    ) -> ValidationOutcome:
        applied, apply_output = apply_diff(sandbox, diff)
        if not applied:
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
