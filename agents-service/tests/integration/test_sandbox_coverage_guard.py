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
    # git apply AND both patch --fuzz strip-level fallbacks (-p1, -p0) all
    # fail — a genuinely inapplicable diff, not just a formatting quirk.
    handle = ScriptedSandboxHandle(
        [
            (1, "patch does not apply"),
            (1, "patch: also no match"),
            (1, "patch: still no match"),
        ]
    )
    validator = SandboxValidator()

    outcome = validator.validate(handle, diff="not a real diff", repro_command="npm test")

    assert outcome.validation_result == "failed_repro"
    assert "did not apply" in outcome.validation_notes


def test_diff_git_apply_rejects_on_line_drift_still_applies_via_patch_fuzz_fallback():
    # Realistic scenario: the LLM's diff content is correct but its guessed
    # hunk line number is a few lines off (e.g. it undercounted an earlier
    # edit) — git apply rejects this outright, but the content is still
    # unique and findable nearby, which `patch --fuzz` is built to find.
    handle = ScriptedSandboxHandle(
        [
            (1, "error: patch failed: routes/authorizeRoute.js:59"),
            (0, "patching file routes/authorizeRoute.js"),
            (0, "1 passed"),
            (0, "5 passed"),
        ]
    )
    validator = SandboxValidator(test_command="npm test")

    outcome = validator.validate(handle, diff="--- a/x\n+++ b/x\n", repro_command=REPRO_COMMAND)

    assert outcome.validation_result == "passed"
    run_commands = [cmd for kind, *cmd in handle.commands if kind == "run"]
    assert any("git apply" in cmd[0] for cmd in run_commands)
    assert any("patch" in cmd[0] and "-p1" in cmd[0] for cmd in run_commands)


def test_diff_missing_the_a_b_prefix_applies_via_the_p0_fallback():
    # Realistic scenario: the LLM omitted the standard `a/`/`b/` path
    # prefix (`--- routes/foo.js` instead of `--- a/routes/foo.js`) — both
    # git apply and `patch -p1` then strip part of the real path off
    # ("routes/" instead of "a/"), failing with "no such file". `-p0` (no
    # strip) is what a prefix-less diff actually needs.
    handle = ScriptedSandboxHandle(
        [
            (1, "error: authorizeRoute.js: No such file or directory"),
            (1, "patch: **** Only garbage was found"),  # -p1 also misparses it
            (0, "patching file routes/authorizeRoute.js"),  # -p0 finds it
            (0, "1 passed"),
            (0, "5 passed"),
        ]
    )
    validator = SandboxValidator(test_command="npm test")

    outcome = validator.validate(
        handle, diff="--- routes/x\n+++ routes/x\n", repro_command=REPRO_COMMAND
    )

    assert outcome.validation_result == "passed"
    run_commands = [cmd for kind, *cmd in handle.commands if kind == "run"]
    assert any("-p0" in cmd[0] for cmd in run_commands)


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
