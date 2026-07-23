import pytest
from app.agents.fixer import GeminiFixGenerator, build_fix_prompt
from app.integrations.gemini_client import _extract_text
from app.models.incident import Incident


class FakeGeminiClient:
    def __init__(self, response_text: str) -> None:
        self.response_text = response_text
        self.prompts: list[str] = []

    def generate_text(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.response_text


def _incident() -> Incident:
    return Incident(service="video-streaming-app-backend")


EVIDENCE = {
    "logs": [{"message": "TypeError: Cannot read properties of undefined (reading 'id')"}],
    "context": {"matched_nodes": ["routes/upload.js"]},
    "dependencies": {"upstream": ["auth-service"], "downstream": ["storage-service"]},
    "similar_incidents": ["upload-500-2026-06-01: fixed null check in upload handler"],
}


def test_prompt_includes_the_real_evidence_not_a_fabricated_summary():
    prompt = build_fix_prompt(_incident(), EVIDENCE, previous_attempt_notes=None)

    assert "video-streaming-app-backend" in prompt
    assert "TypeError: Cannot read properties of undefined (reading 'id')" in prompt
    assert "routes/upload.js" in prompt
    assert "auth-service" in prompt
    assert "storage-service" in prompt
    assert "upload-500-2026-06-01" in prompt


def test_prompt_omits_revision_section_on_first_attempt():
    prompt = build_fix_prompt(_incident(), EVIDENCE, previous_attempt_notes=None)

    assert "previous attempt" not in prompt.lower()


def test_prompt_includes_prior_failure_notes_on_retry():
    prompt = build_fix_prompt(_incident(), EVIDENCE, previous_attempt_notes="git: not found")

    assert "previous attempt failed validation with: git: not found" in prompt.lower()


def test_propose_fix_returns_the_model_response_as_the_diff():
    client = FakeGeminiClient("--- a/routes/upload.js\n+++ b/routes/upload.js\n@@ -40,3 +40,3 @@\n")
    generator = GeminiFixGenerator(client)

    diff = generator.propose_fix(_incident(), EVIDENCE, previous_attempt_notes=None)

    assert diff.startswith("--- a/routes/upload.js")
    assert len(client.prompts) == 1
    assert "TypeError" in client.prompts[0]


def test_propose_fix_strips_markdown_code_fences():
    client = FakeGeminiClient("```diff\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n```")
    generator = GeminiFixGenerator(client)

    diff = generator.propose_fix(_incident(), EVIDENCE, previous_attempt_notes=None)

    assert "```" not in diff
    assert diff.startswith("--- a/x")


def test_gemini_client_extracts_text_from_a_real_response_shape():
    payload = {
        "candidates": [
            {"content": {"parts": [{"text": "part one "}, {"text": "part two"}]}},
        ]
    }

    assert _extract_text(payload) == "part one part two"


def test_gemini_client_raises_on_no_candidates():
    with pytest.raises(ValueError, match="no candidates"):
        _extract_text({"candidates": []})


class FakeSandboxHandleForReads:
    def __init__(self, files: dict[str, str]) -> None:
        self.files = files
        self.commands: list[str] = []

    def write_file(self, path, content):
        pass

    def run(self, command: str) -> tuple[int, str]:
        self.commands.append(command)
        for path, content in self.files.items():
            if command == f"cat {path}":
                return 0, content
        return 1, "cat: No such file or directory"


TRACE_EVIDENCE = {
    "logs": [
        {
            "message": "TypeError: Cannot read properties of undefined (reading 'path')",
            "trace": "at handleUpload (routes/uploadRoute.js:29:24)",
        }
    ],
    "context": {"matched_nodes": []},
    "dependencies": {"upstream": [], "downstream": []},
    "similar_incidents": [],
}


def test_propose_fix_reads_the_real_file_named_in_the_evidence_when_a_sandbox_is_available():
    handle = FakeSandboxHandleForReads({"routes/uploadRoute.js": "const x = req.file.path;\n"})
    client = FakeGeminiClient("--- a/routes/uploadRoute.js\n+++ b/routes/uploadRoute.js\n")
    generator = GeminiFixGenerator(client)

    generator.propose_fix(
        _incident(), TRACE_EVIDENCE, previous_attempt_notes=None, sandbox_handle=handle
    )

    assert handle.commands == ["cat routes/uploadRoute.js"]
    assert "const x = req.file.path;" in client.prompts[0]
    assert "--- routes/uploadRoute.js ---" in client.prompts[0]


def test_propose_fix_normalizes_an_absolute_in_container_path_to_relative():
    # Traces carry the absolute in-container path (/app/...); git apply and
    # `cat` both need it relative to the sandbox workdir — reading the wrong
    # path here means the diff fails to apply for a reason that has nothing
    # to do with the fix itself.
    evidence = {
        "logs": [
            {
                "message": "TypeError: Cannot read properties of undefined (reading 'path')",
                "trace": "at handleUpload (/app/routes/uploadRoute.js:29:30)",
            }
        ],
        "context": {"matched_nodes": []},
        "dependencies": {"upstream": [], "downstream": []},
        "similar_incidents": [],
    }
    handle = FakeSandboxHandleForReads({"routes/uploadRoute.js": "const x = req.file.path;\n"})
    client = FakeGeminiClient("--- a/routes/uploadRoute.js\n+++ b/routes/uploadRoute.js\n")
    generator = GeminiFixGenerator(client)

    generator.propose_fix(_incident(), evidence, previous_attempt_notes=None, sandbox_handle=handle)

    assert handle.commands == ["cat routes/uploadRoute.js"]


def test_propose_fix_works_without_a_sandbox_handle():
    client = FakeGeminiClient("--- a/x\n+++ b/x\n")
    generator = GeminiFixGenerator(client)

    diff = generator.propose_fix(_incident(), TRACE_EVIDENCE, previous_attempt_notes=None)

    assert diff.startswith("--- a/x")
    assert "diff context MUST match this exactly" not in client.prompts[0]
