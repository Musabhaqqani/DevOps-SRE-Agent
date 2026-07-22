from app.sandbox.validator import SandboxValidator

from tests.integration.fakes import ScriptedSandboxHandle

REPRO_COMMAND = "npm test -- upload.spec.js"


def test_fix_that_reduces_passing_test_count_is_rejected_as_coverage_reduction():
    # The suite still exits 0 (nothing "fails"), but fewer tests ran than the
    # pre-fix baseline — the classic way a fix "passes" by deleting/skipping
    # the failing test rather than fixing it (FR-011).
    handle = ScriptedSandboxHandle(
        [
            (0, "patch applied"),
            (0, "1 passed"),  # repro no longer reproduces
            (0, "8 passed"),  # full suite: down from a baseline of 12
        ]
    )
    validator = SandboxValidator(test_command="npm test")

    outcome = validator.validate(
        handle, diff="--- a/x\n+++ b/x\n", repro_command=REPRO_COMMAND, baseline_test_count=12
    )

    assert outcome.validation_result == "failed_coverage_reduction"
    assert "12" in outcome.validation_notes
    assert "8" in outcome.validation_notes


def test_fix_with_equal_or_higher_test_count_passes():
    handle = ScriptedSandboxHandle([(0, "patch applied"), (0, "1 passed"), (0, "12 passed")])
    validator = SandboxValidator(test_command="npm test")

    outcome = validator.validate(
        handle, diff="--- a/x\n+++ b/x\n", repro_command=REPRO_COMMAND, baseline_test_count=12
    )

    assert outcome.validation_result == "passed"


def test_diff_that_fails_to_apply_is_rejected_as_failed_repro():
    handle = ScriptedSandboxHandle([(1, "patch does not apply")])
    validator = SandboxValidator()

    outcome = validator.validate(handle, diff="not a real diff", repro_command="npm test")

    assert outcome.validation_result == "failed_repro"
    assert "did not apply" in outcome.validation_notes


def test_repro_that_still_fails_is_rejected():
    handle = ScriptedSandboxHandle([(0, "patch applied"), (1, "still 500s")])
    validator = SandboxValidator()

    outcome = validator.validate(handle, diff="--- a/x\n+++ b/x\n", repro_command=REPRO_COMMAND)

    assert outcome.validation_result == "failed_repro"
    assert outcome.validation_notes == "still 500s"


def test_full_suite_failure_is_rejected_as_failed_tests():
    handle = ScriptedSandboxHandle([(0, "patch applied"), (0, "1 passed"), (1, "3 failing")])
    validator = SandboxValidator()

    outcome = validator.validate(handle, diff="--- a/x\n+++ b/x\n", repro_command=REPRO_COMMAND)

    assert outcome.validation_result == "failed_tests"
