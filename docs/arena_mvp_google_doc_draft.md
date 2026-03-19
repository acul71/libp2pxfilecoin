# ARENA-Aligned MVP Plan (py-libp2p)

## 1) Context and Goal

This document defines a practical MVP that implements only the highest-value slice of the broader `libp2p x Filecoin` vision.

The MVP goal is to prove that multiple agents can:
- discover each other over decentralized networking,
- negotiate and agree on a constrained protocol,
- execute that protocol over secure libp2p streams,
- produce auditable traces suitable for adversarial evaluation.

This aligns with ARIA's Trust Everything, Everywhere (TWE) direction and the upcoming ARENA model of competitive evaluation for multi-agent coordination.

## 2) What We Build in MVP (and What We Cut)

### In scope (MVP)
- Agent-to-agent networking over `py-libp2p`.
- Secure messaging and protocol negotiation.
- Protocol execution for one concrete scenario.
- Signed interaction logs and basic trust/reputation counters.
- Adversarial test harness (malicious peer behaviors).

### Explicitly out of scope (for MVP speed)
- Tokenomics, payments, and score-as-pay mechanisms.
- Full Filecoin/FVM onchain settlement.
- Complex incentive layers.
- Full protocol marketplace.

This follows your direction that pay/score is cut.

## 3) py-libp2p Codebase Analysis (What is ready now)

From `py-libp2p` README and examples/tests, core capabilities are production-leaning and suitable for MVP:

- **Transports:** TCP, QUIC, WebSocket are available.
- **Security:** Noise and TLS are available.
- **Peer discovery/routing:** bootstrap, mDNS/random-walk/rendezvous, and Kademlia DHT.
- **Messaging patterns:** request/response with custom stream handlers and pub/sub via GossipSub.
- **NAT traversal:** relay v2 + AutoNAT + hole punching support.
- **Operational examples:** working demos for pubsub, kademlia, relay/NAT, websocket MVP, ping/echo.
- **Adversarial testing signals:** attack simulation tests exist and can be adapted for ARENA-style scenarios.

## 4) Core Modules Used by the Agent System

Use one agent role per module (logical separation, can run in one process at first).

### A. Network Agent (Connectivity + Discovery)
- `libp2p.new_host()`
- `libp2p.discovery.rendezvous`
- `libp2p.kad_dht.kad_dht`
- `libp2p.host.autonat` and relay/circuit v2

Responsibilities:
- bootstrapping peers, connectivity health checks, peer metadata sync.

### B. Security Agent (Identity + Session Trust)
- `libp2p.security.noise.transport` (primary)
- `libp2p.security.tls.transport` (fallback/interoperability)
- peer ID + signed message envelopes

Responsibilities:
- session setup, identity validation, signature checks, replay protection.

### C. Protocol Negotiation Agent
- custom protocol IDs over streams (`host.set_stream_handler`, `host.new_stream`)
- optional GossipSub topic for broadcast negotiation intents

Responsibilities:
- exchanging constraints/capabilities,
- selecting a protocol template,
- producing a deterministic negotiation result.

### D. Execution Agent
- stream-based execution messages (phase-based state machine)
- optional DHT/IPFS pointer publication for shared state

Responsibilities:
- run agreed protocol steps, ack/nack handling, timeout/retry logic.

### E. Audit/Scoring Agent (non-financial)
- structured logs + local scoring counters
- security/utility metrics for ARENA evaluation

Responsibilities:
- compute trust metrics (no payment), detect anomalies, export reports.

## 5) Protocol Design (MVP)

Define one versioned protocol family:

- Negotiation: `/arena/negotiation/1.0.0`
- Execution: `/arena/execute/1.0.0`
- Audit export: `/arena/audit/1.0.0`

Message envelope:
- `msg_id`, `protocol_id`, `phase`, `sender_peer_id`, `timestamp`,
- `payload`, `signature`, `trace_id`, `ttl_ms`.

Minimal finite state machine:
1. `HELLO` (capability exchange)
2. `PROPOSE` (constraints/protocol proposal)
3. `COUNTER` (optional)
4. `COMMIT` (agreement hash + signatures)
5. `EXECUTE` (task steps + status)
6. `FINALIZE` (result + audit digest)
7. `ABORT` (if policy/security violation)

Hard requirements:
- deterministic serialization for signed fields,
- idempotent handling by `msg_id`,
- timeout windows per phase,
- explicit error codes (`INVALID_SIG`, `POLICY_DENIED`, `TIMEOUT`, `REPLAY_DETECTED`).

## 6) ARENA / TWE Alignment

The MVP maps to ARENA intent by testing secure multi-agent coordination under adversarial conditions:

- Honest/honest negotiation and execution (baseline utility).
- Honest/malicious protocol tampering attempts (security robustness).
- Network stress: partition/delay/replay/flooding conditions.

Primary benchmark axes:
- utility success rate,
- negotiation latency,
- protocol completion rate,
- rejection of invalid/malicious messages,
- resilience under connectivity degradation.

## 7) Bluetooth Transport Note

`py-libp2p` currently does not expose a native Bluetooth transport module.

MVP approach:
- keep libp2p transport on TCP/QUIC/WebSocket,
- if Bluetooth is mandatory for demos, build a small BLE-to-libp2p gateway process (edge bridge), not a core transport rewrite.

This keeps scope realistic and avoids transport-level R&D in MVP.

## 8) Suggested MVP Scenario (Single Vertical Slice)

Scenario: "Secure data exchange deal"

- Agent A requests a dataset transformation under policy constraints.
- Agent B negotiates allowed operations.
- Both commit a signed protocol transcript.
- Execution runs in steps over `/arena/execute/1.0.0`.
- Final result hash + trace exported for evaluation.

Why this scenario:
- concrete business meaning,
- exercises discovery, negotiation, execution, and audit,
- easy to turn adversarial by injecting malformed proposals or replayed commits.

## 9) 6-Week Delivery Plan

Week 1-2:
- host bootstrap, peer discovery, secure stream baseline,
- message envelope + signature utilities.

Week 3-4:
- negotiation protocol FSM + execution protocol FSM,
- trace logging and trust counters.

Week 5:
- adversarial test harness (replay, invalid sig, message flooding, peer poisoning-lite).

Week 6:
- metrics dashboard/report,
- end-to-end demo + ARENA-style evaluation writeup.

## 10) Risks and Mitigations

- **Scope creep:** lock to one scenario and one protocol version.
- **Non-deterministic LLM output:** constrain generation to schema + rule validation before commit.
- **Network instability:** use relay/bootstrap fallback and bounded retries.
- **Security regressions:** mandatory signature verification + replay cache + strict phase transitions.

## 11) Definition of Done (MVP)

- 3+ agents negotiate and execute one protocol end-to-end over `py-libp2p`.
- Malicious message injection is detected/rejected in test runs.
- A reproducible report shows utility/security metrics for baseline and adversarial runs.
- A short ARENA-facing narrative explains what was proven and what remains for full system scale.

## 12) Immediate Next Actions (this week)

- Finalize protocol schemas (`negotiation`, `execution`, `audit`).
- Implement minimal "one-agent-per-module" skeleton.
- Reuse `py-libp2p` examples (`pubsub`, `kademlia`, `nat`, `websocket_mvp`) as code starting points.
- Run first adversarial smoke tests and capture metrics.

