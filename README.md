# Architecture: Autonomous SRE & DevOps Incident Response Agents

This diagram is a redrawn, typeset version of the system design supplied
when this feature was specified. The flow and every label are preserved;
see [spec.md](./spec.md) for the requirements each step satisfies and
[plan.md](./plan.md) / [research.md](./research.md) for the technical
decisions behind each component.

```mermaid
flowchart LR
    Client["Client<br/>CRUD app for now —<br/>Live streaming / streaming application"]
    Gateway["API Gateway"]
    SigNoz["SigNoz<br/>Monitors Client"]
    Webhook["Webhook<br/>Queues the issue +<br/>Provisions sandbox"]
    Queue["Message Queue /<br/>Event Bus"]
    MCP["SigNoz MCP<br/>For logs"]
    Fixer["RCA + Fixer"]
    KB(("Knowledge Base<br/>Graphify"))
    Sandbox["Sandbox Validation"]
    PR["Raises PR<br/>on Git"]
    Reviewer["Reviewer Agent"]

    subgraph RCA["RCA Agent"]
        direction TB
        LogAgent["Log Agent"]
        ContextAgent["Context Agent"]
        DepAgent["Dependency Agent"]
    end

    subgraph WatchDog["WatchDog Agent"]
        direction TB
        GHA["GitHub Actions"]
    end

    Client -->|CRUD requests| Gateway
    Client -.->|monitored by| SigNoz
    Gateway --> Webhook
    SigNoz -->|"On hitting threshold for<br/>response codes that need<br/>a code change"| Webhook
    Webhook --> Queue
    Queue --> Fixer
    RCA --> Fixer
    MCP --> Fixer
    Fixer --> MCP
    Fixer --> KB
    KB --> Fixer
    Fixer --> Sandbox
    Sandbox -->|Failure| Fixer
    Sandbox --> PR
    PR --> Reviewer
    Reviewer -->|Feedback Notes| Fixer
    Reviewer -->|Update KB if Approved| KB
    Reviewer -->|Triggers| WatchDog
    WatchDog -->|"Deployment failure caused<br/>by configurations etc"| Fixer
    WatchDog -.->|"Deployment failure caused<br/>by revised code"| Queue
```

## Component reference

| Diagram component | Role | Where it's specified |
|---|---|---|
| Client | The Video-Streaming-App itself — the monitored/remediated system | spec.md Assumptions |
| API Gateway | Existing entry point for the Video-Streaming-App's own traffic; unchanged by this feature | plan.md Project Structure |
| SigNoz | External observability platform; fires the webhook only for alert rules explicitly tagged code-related | FR-001 |
| Webhook | `POST /webhooks/signoz` — creates the Incident/Alert Signal and provisions the sandbox | FR-001–FR-004, [contracts/signoz-webhook.md](./contracts/signoz-webhook.md) |
| Message Queue / Event Bus | Redis Streams, decoupling intake from analysis; also the re-entry point for code-caused deploy failures | FR-003, FR-020, research.md §3 |
| RCA Agent (Log / Context / Dependency) | Gathers log evidence, code/service context, and dependency graph for the incident | FR-005–FR-007 |
| SigNoz MCP | Log retrieval interface the RCA/Fixer step queries directly | FR-005 |
| Knowledge Base — Graphify | Graph of the codebase (AST-level, via Graphify) plus historical incident/fix outcomes; read during RCA, written on review decisions | FR-008, FR-017, FR-026, research.md §1 |
| RCA + Fixer | Orchestrator: synthesizes sub-agent findings + knowledge base into a root cause and a concrete fix | FR-008, FR-009 |
| Sandbox Validation | Applies the fix in isolation, reproduces the original failure, runs the full test suite; failures loop back to the Fixer | FR-010–FR-012, research.md §4 |
| Raises PR on Git | Opens the pull request with root cause summary + evidence once validation passes | FR-014 |
| Reviewer Agent | Automated review gate; rejection sends feedback back to the Fixer, approval updates the knowledge base and triggers WatchDog | FR-015–FR-017 |
| WatchDog Agent / GitHub Actions | Deploys the approved, merged fix to dev automatically and classifies any deployment failure | FR-018–FR-021, [contracts/watchdog-callback.md](./contracts/watchdog-callback.md) |

## Feedback loops

- **Failure** (Sandbox Validation → RCA + Fixer): a fix that doesn't
  reproduce-and-resolve the original incident, or that fails the test
  suite, is never raised as a PR — it goes back for another attempt
  (FR-012), capped at 3 attempts total (FR-013).
- **Feedback Notes** (Reviewer Agent → RCA + Fixer): a rejected PR's
  rationale feeds the next fix attempt, same 3-attempt cap (FR-016).
- **Update KB if Approved** (Reviewer Agent → Knowledge Base): every
  resolved incident's root cause and fix is written back so future,
  similar incidents resolve faster (FR-017, SC-005).
- **Deployment failure caused by configurations etc** (WatchDog → RCA +
  Fixer): environment/config-caused deploy failures skip a full RCA
  re-run and go straight back to the fixer (FR-021).
- **Deployment failure caused by revised code** (WatchDog → Message
  Queue): code-caused deploy failures re-open the original incident as a
  brand-new cycle through the whole pipeline (FR-020).

The full incident state machine these loops drive is in
[data-model.md](./data-model.md#incident).
