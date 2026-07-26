import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from app.agents.rca.context_agent import ContextAgent
from app.agents.rca.dependency_agent import DependencyAgent
from app.agents.rca.log_agent import LogAgent
from app.integrations.gemini_client import GeminiClient
from app.knowledge_base.incident_history import IncidentHistoryRepository
from app.models.fix_proposal import FixProposal
from app.models.incident import Incident
from app.tracing import tracer

logger = logging.getLogger("agents_service.fixer")

EVIDENCE_WINDOW = timedelta(hours=1)


class FixGenerator(Protocol):
    """Produces a concrete diff from RCA evidence (FR-009). The real
    implementation is an LLM call; kept pluggable so this module's actual
    responsibility — orchestration, evidence-gathering, and the
    revise-on-failure retry loop — is testable deterministically without one
    (Constitution Principle II). `sandbox_handle`, when given, is the
    already-provisioned sandbox for this attempt — a real implementation can
    read real file content through it to ground the diff in the actual
    source rather than guessing."""

    def propose_fix(
        self,
        incident: Incident,
        evidence: dict[str, Any],
        previous_attempt_notes: str | None,
        sandbox_handle: Any | None = None,
    ) -> str: ...


class HeuristicFixGenerator:
    """Placeholder `FixGenerator` used until a real LLM-backed implementation
    is wired in — no LLM provider is a dependency of this service yet. Keeps
    the orchestration/retry pipeline around it fully exercisable end-to-end
    ahead of that integration landing."""

    def propose_fix(
        self,
        incident: Incident,
        evidence: dict[str, Any],
        previous_attempt_notes: str | None,
        sandbox_handle: Any | None = None,
    ) -> str:
        revision_note = (
            f" — revised after: {previous_attempt_notes}" if previous_attempt_notes else ""
        )
        return f"# fix proposal for {incident.service}{revision_note}\n"


_DIFF_FENCE_RE = re.compile(r"^```(?:diff|patch)?\s*\n?|\n?```\s*$", re.MULTILINE)
_FILE_REF_RE = re.compile(r"[\w./-]+\.(?:js|jsx|ts|tsx|py|mjs|cjs)")
MAX_FILES_TO_READ = 3

FIX_PROMPT_TEMPLATE = """\
You are an automated SRE fixer agent. Given evidence about a production
incident, propose a fix as a single unified diff (git-apply-compatible:
`--- a/path`, `+++ b/path`, `@@ ... @@` hunks, paths relative to the repo
root exactly as given in "Source files below").

Rules:
- Output ONLY the diff. No explanation, no markdown code fences, no commentary.
- Base the diff strictly on the file paths and errors named in the evidence below.
- If source file content is provided below, the diff's context lines MUST
  match that content exactly — do not invent surrounding code.
- Keep the change minimal and scoped to the described failure.

Incident service: {service}

Log evidence:
{logs}

Related code context (matched nodes):
{context}

Dependencies:
  upstream: {upstream}
  downstream: {downstream}

Similar prior incidents:
{similar_incidents}
{source_files_section}{revision_section}"""


def _normalize_sandbox_path(path: str) -> str:
    """Traces carry absolute in-container paths (e.g.
    `/app/routes/uploadRoute.js`), but `git apply` (and `cat`, relative to
    the sandbox's cwd) need the path relative to `SANDBOX_WORKDIR` (`/app`) —
    otherwise a diff header built from the raw traced path silently doesn't
    match anything `git apply` can find, and the fix fails to apply for a
    reason that has nothing to do with the fix itself."""
    path = path.lstrip("/")
    if path.startswith("app/"):
        path = path[len("app/") :]
    return path


def _extract_referenced_files(evidence: dict[str, Any]) -> list[str]:
    """Pulls file paths mentioned in log messages/traces (e.g. "at
    handleUpload (routes/uploadRoute.js:29:24)") so the real file content can
    be read and handed to the model — grounding the diff in actual source
    instead of a guess."""
    text_parts = []
    for log in evidence.get("logs") or []:
        if isinstance(log, dict):
            text_parts.append(str(log.get("message", "")))
            text_parts.append(str(log.get("trace", "")))
    text = "\n".join(text_parts)

    seen: list[str] = []
    for match in _FILE_REF_RE.finditer(text):
        path = _normalize_sandbox_path(match.group(0))
        if path not in seen:
            seen.append(path)
    return seen[:MAX_FILES_TO_READ]


def _read_referenced_files(evidence: dict[str, Any], sandbox_handle: Any) -> dict[str, str]:
    contents: dict[str, str] = {}
    for path in _extract_referenced_files(evidence):
        exit_code, output = sandbox_handle.run(f"cat {path}")
        if exit_code == 0:
            contents[path] = output
    return contents


def _format_source_files(file_contents: dict[str, str] | None) -> str:
    if not file_contents:
        return ""
    sections = "\n\n".join(f"--- {path} ---\n{content}" for path, content in file_contents.items())
    return f"\nSource files below (diff context MUST match this exactly):\n{sections}\n"


def _format_logs(evidence: dict[str, Any]) -> str:
    logs = evidence.get("logs") or []
    if not logs:
        return "(none)"
    lines = []
    for log in logs:
        message = log.get("message") if isinstance(log, dict) else str(log)
        trace = log.get("trace") if isinstance(log, dict) else None
        lines.append(f"- {message}" + (f"\n  {trace}" if trace else ""))
    return "\n".join(lines)


def _format_matched_nodes(evidence: dict[str, Any]) -> str:
    nodes = (evidence.get("context") or {}).get("matched_nodes") or []
    return "\n".join(f"- {node}" for node in nodes) if nodes else "(none)"


def _format_list(values: list[str]) -> str:
    return ", ".join(values) if values else "(none)"


def build_fix_prompt(
    incident: Incident,
    evidence: dict[str, Any],
    previous_attempt_notes: str | None,
    file_contents: dict[str, str] | None = None,
) -> str:
    dependencies = evidence.get("dependencies") or {}
    revision_section = (
        f"\nA previous attempt failed validation with: {previous_attempt_notes}\n"
        "Produce a revised diff that addresses this failure specifically.\n"
        if previous_attempt_notes
        else ""
    )
    return FIX_PROMPT_TEMPLATE.format(
        service=incident.service,
        logs=_format_logs(evidence),
        context=_format_matched_nodes(evidence),
        upstream=_format_list(dependencies.get("upstream") or []),
        downstream=_format_list(dependencies.get("downstream") or []),
        similar_incidents=_format_list(evidence.get("similar_incidents") or []),
        source_files_section=_format_source_files(file_contents),
        revision_section=revision_section,
    )


class GeminiFixGenerator:
    """LLM-backed `FixGenerator` (FR-009) using Gemini: turns RCA evidence
    into a concrete unified diff, reading the real source of any file named
    in the evidence (via `sandbox_handle`) so the diff is grounded in actual
    code rather than a guess. Requires `GEMINI_API_KEY` — see
    `integrations/gemini_client.py`."""

    def __init__(self, client: GeminiClient | None = None) -> None:
        self._client = client or GeminiClient()

    def propose_fix(
        self,
        incident: Incident,
        evidence: dict[str, Any],
        previous_attempt_notes: str | None,
        sandbox_handle: Any | None = None,
    ) -> str:
        file_contents = (
            _read_referenced_files(evidence, sandbox_handle) if sandbox_handle is not None else {}
        )
        prompt = build_fix_prompt(incident, evidence, previous_attempt_notes, file_contents)
        response = self._client.generate_text(prompt)
        return _DIFF_FENCE_RE.sub("", response).strip() + "\n"


@dataclass
class RootCauseAnalysis:
    summary: str
    evidence: dict[str, Any]


class FixerOrchestrator:
    """RCA+Fixer orchestrator (FR-008, FR-009, FR-012): combines Log/Context/
    Dependency Agent output + incident history into a root cause hypothesis,
    produces a Fix Proposal diff, and on sandbox-validation or reviewer
    failure resubmits a revised fix using the failure detail."""

    def __init__(
        self,
        log_agent: LogAgent,
        context_agent: ContextAgent,
        dependency_agent: DependencyAgent,
        incident_history: IncidentHistoryRepository,
        fix_generator: FixGenerator | None = None,
    ) -> None:
        self._log_agent = log_agent
        self._context_agent = context_agent
        self._dependency_agent = dependency_agent
        self._incident_history = incident_history
        self._fix_generator = fix_generator or HeuristicFixGenerator()

    def analyze(self, incident: Incident, now: datetime | None = None) -> RootCauseAnalysis:
        with tracer.start_as_current_span(
            "fixer.analyze",
            attributes={"incident.id": str(incident.id), "incident.service": incident.service},
        ):
            until = now or datetime.now(UTC)
            since = until - EVIDENCE_WINDOW

            logs = self._log_agent.gather_evidence(incident.service, since, until)
            context = self._context_agent.gather_context(incident.service)
            dependencies = self._dependency_agent.gather_dependencies(incident.service)
            history = self._incident_history.similar_incidents(incident.service)

            evidence = {
                "logs": logs,
                "context": context,
                "dependencies": dependencies,
                "similar_incidents": [entry.summary for entry in history],
            }
            analysis = RootCauseAnalysis(
                summary=self._summarize(incident, evidence), evidence=evidence
            )
            logger.info("RCA for incident %s: %s", incident.id, analysis.summary)
            return analysis

    def _summarize(self, incident: Incident, evidence: dict[str, Any]) -> str:
        dependency_count = len(evidence["dependencies"].get("upstream", [])) + len(
            evidence["dependencies"].get("downstream", [])
        )
        return (
            f"{incident.service}: {len(evidence['logs'])} log signal(s) gathered, "
            f"{len(evidence['context'].get('matched_nodes', []))} related code node(s), "
            f"{dependency_count} dependency edge(s) inspected, "
            f"{len(evidence['similar_incidents'])} similar prior incident(s) considered."
        )

    def propose_fix(
        self,
        incident: Incident,
        analysis: RootCauseAnalysis,
        sandbox_id: uuid.UUID,
        attempt_number: int,
        previous_attempt_notes: str | None = None,
        sandbox_handle: Any | None = None,
    ) -> FixProposal:
        with tracer.start_as_current_span(
            "fixer.propose_fix",
            attributes={
                "incident.id": str(incident.id),
                "incident.service": incident.service,
                "fixer.attempt_number": attempt_number,
                "fixer.generator_type": type(self._fix_generator).__name__,
            },
        ) as span:
            logger.info(
                "Generating fix for incident %s attempt %s using %s",
                incident.id,
                attempt_number,
                type(self._fix_generator).__name__,
            )
            try:
                diff = self._fix_generator.propose_fix(
                    incident,
                    analysis.evidence,
                    previous_attempt_notes,
                    sandbox_handle=sandbox_handle,
                )
            except Exception as exc:
                # A FixGenerator failure (LLM API error, malformed response, ...)
                # must not crash the whole incident cycle — that would leave the
                # incident stuck forever, since the triggering event is still
                # acked either way (worker.py). Degrade to an empty diff instead:
                # sandbox validation will cleanly reject it as failed_repro
                # (nothing to apply), which the normal retry/escalation loop
                # already handles. The span reflects the failure without going
                # ERROR, matching that degrade-and-continue behavior.
                span.record_exception(exc, escaped=False)
                span.set_attribute("fixer.fix_generator_failed", True)
                logger.exception(
                    "Fix generator failed for incident %s attempt %s — treating as a "
                    "failed attempt",
                    incident.id,
                    attempt_number,
                )
                diff = (
                    f"# fix generation failed for {incident.service} "
                    f"(attempt {attempt_number})\n"
                )
            else:
                logger.info(
                    "Fix proposal ready for incident %s attempt %s (%d line(s))",
                    incident.id,
                    attempt_number,
                    diff.count("\n"),
                )
            return FixProposal(
                incident_id=incident.id,
                attempt_number=attempt_number,
                diff=diff,
                sandbox_id=sandbox_id,
                validation_result="pending",
            )
