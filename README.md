# Architecture: Autonomous SRE & DevOps Incident Response Agents

A redrawn, typeset version of the system design supplied when this feature
was specified — same nodes, same flow, same labels. It's laid out
top-to-bottom (the pipeline's natural read order), color-coded by stage,
and every node links to the spec/contract section that defines it — click
a node to jump straight to its requirements. See [spec.md](./spec.md) for
what each step must do and [plan.md](./plan.md) / [research.md](./research.md)
for how it's built.

```mermaid
flowchart TD
    classDef ingress fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#e0f2fe;
    classDef queue fill:#312e81,stroke:#818cf8,stroke-width:2px,color:#e0e7ff;
    classDef rca fill:#4c1d95,stroke:#c084fc,stroke-width:2px,color:#f3e8ff;
    classDef fixer fill:#155e75,stroke:#22d3ee,stroke-width:2px,color:#cffafe;
    classDef kb fill:#78350f,stroke:#fbbf24,stroke-width:3px,color:#fef3c7;
    classDef validate fill:#7c2d12,stroke:#fb923c,stroke-width:2px,color:#ffedd5;
    classDef review fill:#14532d,stroke:#4ade80,stroke-width:2px,color:#dcfce7;
    classDef deploy fill:#134e4a,stroke:#2dd4bf,stroke-width:2px,color:#ccfbf1;

    Client["Client<br/>Video-Streaming-App<br/>(CRUD + streaming)"]:::ingress
    Gateway["API Gateway"]:::ingress
    SigNoz["SigNoz<br/>Monitors Client"]:::ingress
    Webhook["Webhook<br/>Queues the issue +<br/>Provisions sandbox"]:::ingress
    Queue["Message Queue / Event Bus"]:::queue

    subgraph RCA["RCA Agent"]
        direction LR
        LogAgent["Log Agent"]:::rca
        ContextAgent["Context Agent"]:::rca
        DepAgent["Dependency Agent"]:::rca
    end

    MCP["SigNoz MCP<br/>for logs"]:::fixer
    Fixer["RCA + Fixer"]:::fixer
    KB(("Knowledge Base<br/>Graphify")):::kb
    Sandbox["Sandbox Validation"]:::validate
    PR["Raises PR on Git"]:::review
    Reviewer["Reviewer Agent"]:::review

    subgraph WatchDog["WatchDog Agent"]
        direction LR
        GHA["GitHub Actions"]:::deploy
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
    Sandbox --> PR
    PR --> Reviewer
    Reviewer -->|Update KB if Approved| KB
    Reviewer -->|Triggers| WatchDog

    Sandbox -.->|Failure| Fixer
    Reviewer -.->|Feedback Notes| Fixer
    WatchDog -.->|"Deployment failure caused<br/>by configurations etc"| Fixer
    WatchDog ==>|"Deployment failure caused<br/>by revised code"| Queue

    style RCA fill:#2e1065,stroke:#a78bfa,stroke-width:2px
    style WatchDog fill:#042f2e,stroke:#2dd4bf,stroke-width:2px

    click Webhook "./contracts/signoz-webhook.md" "SigNoz webhook contract"
    click Fixer "./spec.md" "RCA + Fixer — FR-008, FR-009"
    click KB "./research.md" "Knowledge Base — Graphify (research.md §1)"
    click Sandbox "./data-model.md" "Sandbox — FR-004, FR-010–FR-012"
    click PR "./data-model.md" "Pull Request entity"
    click Reviewer "./data-model.md" "Reviewer Agent — FR-015–FR-017"
    click WatchDog "./contracts/watchdog-callback.md" "WatchDog callback contract"
```

> Color key: **blue** = ingress/intake, **indigo** = queue, **purple** =
> RCA sub-agents, **cyan** = fixer/knowledge-retrieval, **amber** =
> knowledge base, **orange** = sandbox validation, **green** = PR/review,
> **teal** = deploy. Dashed/thick arrows are the feedback loops (below).
> Node clicks require a Mermaid-aware viewer (GitHub, VS Code preview,
> Mermaid Live Editor); plain markdown viewers still show the diagram, just
> without the links.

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
  Queue, drawn as the thick loop-back arrow): code-caused deploy failures
  re-open the original incident as a brand-new cycle through the whole
  pipeline (FR-020).

The full incident state machine these loops drive is in
[data-model.md](./data-model.md#incident).
