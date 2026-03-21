# ARENA Framework (Project Guide)

## What ARENA is

In this project context, **ARENA** is the operating model for evaluating secure multi-agent coordination in untrusted environments.

At a practical level, it means building agent systems that can:
- discover and connect to unknown peers,
- negotiate constrained protocols safely,
- execute tasks with verifiable traces,
- resist adversarial behavior (replay, tampering, poisoning, flooding).

For our stack, ARENA is not just a benchmark. It is also a **design constraint**: everything we implement should be testable under adversarial conditions.

## What ARENA can be used for

ARENA-style architecture is useful when agents must coordinate without centralized trust.

Typical uses:
- **Multi-agent task negotiation:** agents agree on terms and execution steps before acting.
- **Secure data exchange:** policy-controlled transfer with signed transcript.
- **Autonomous orchestration:** dynamic protocol generation and execution across peers.
- **Adversarial simulation:** stress-testing coordination against malicious participants.
- **Trust analytics:** utility vs security metrics over repeated runs.

## Preferred choices status (TWE/ARENA brief)

Requested priority choices for this project:
- TWE context and ARENA target: https://aria.org.uk/opportunity-spaces/trust-everything-everywhere/scaling-trust/arena/
- Prefer Bluetooth transport investigation
- Review Sigma Prime-style LLM protocol generation examples

| Priority choice | Status | Current project state |
| --- | --- | --- |
| ARENA adversarial negotiation baseline | Implemented (MVP scope) | Signed envelopes, replay/TTL guards, strict FSM transitions, ABORT codes, adversarial tests, and trace/metrics export are implemented. |
| LLM protocol generation path | Partially implemented | Rule-based and LLM negotiators exist with schema guardrails, but no formal verification stage for generated protocol graphs yet. |
| Bluetooth transport | `src/ble/` + `src/gateway/` | BLE GATT handoff JSON → `py-libp2p` dial; see [ble_gateway_examples.md](ble_gateway_examples.md) and [py-libp2p discussion #1291](https://github.com/libp2p/py-libp2p/discussions/1291). |
| Sigma Prime alignment | Partially implemented | LLM-backed negotiation exists, but direct parity with Sigma Prime protocol-generation patterns is not complete. |

Priority order for next implementation steps:
1. Add ARENA traceability checklist (threat model, scenarios, pass/fail criteria).
2. Add constrained protocol validation before execution (schema + invariants).
3. Run Bluetooth feasibility spike and define integration plan.
4. Add Sigma Prime comparison notes and gap-closing tasks.

## High-level system schema

| Layer | Component | Purpose | Inputs | Outputs |
| --- | --- | --- | --- | --- |
| Participants | Agent A, Agent B, Agent C | Initiate coordination and tasks | Local goals, policies | Proposals, commits, execution requests |
| Network | py-libp2p Network Layer | Peer discovery, secure transport, stream handling | Agent messages | Routed protocol messages |
| Control | Negotiation Protocol | Capability and constraint agreement | Hello, propose, counter | Commit-ready agreement |
| Runtime | Execution Protocol | Execute agreed task flow | Committed plan | Task results/status |
| Observability | Audit + Trace Layer | Signed event log and trace export | Protocol events | Verifiable transcript |
| Evaluation | Utility/Security Metrics | Measure robustness and performance | Audit traces + outcomes | Benchmark scores |

| Adversarial input path | Injected into |
| --- | --- |
| Adversarial Harness | Negotiation Protocol, Execution Protocol |

## Module schema (one role per module)

| Order | Module/Agent Role | Main responsibility | Typical py-libp2p mapping |
| --- | --- | --- | --- |
| 1 | Network Agent | Discovery, transport, NAT handling | `new_host`, discovery, relay/autonat |
| 2 | Security Agent | Identity, signatures, replay protection | Noise/TLS + signed envelopes |
| 3 | Negotiation Agent | Policy/capability matching | Stream handlers on negotiation protocol |
| 4 | Execution Agent | State machine execution + timeouts | Stream handlers on execution protocol |
| 5 | Audit Agent | Trace persistence + scoring feed | Event logging + export endpoint |

## Protocol schema (MVP)

Use versioned protocol IDs:
- `/arena/negotiation/1.0.0`
- `/arena/execute/1.0.0`
- `/arena/audit/1.0.0`

Message envelope:

```json
{
  "msg_id": "uuid-v4",
  "trace_id": "uuid-v4",
  "protocol_id": "/arena/negotiation/1.0.0",
  "phase": "HELLO|PROPOSE|COUNTER|COMMIT|EXECUTE|FINALIZE|ABORT",
  "sender_peer_id": "12D3KooW...",
  "timestamp_ms": 1760000000000,
  "ttl_ms": 15000,
  "payload": {},
  "signature": "base64-signature"
}
```

Execution state machine:

| State | Allowed next state(s) | Notes |
| --- | --- | --- |
| `HELLO` | `PROPOSE`, `ABORT` | Session and capability init |
| `PROPOSE` | `COUNTER`, `COMMIT`, `ABORT` | Initial constraints and terms |
| `COUNTER` | `PROPOSE`, `ABORT` | Optional negotiation loop |
| `COMMIT` | `EXECUTE`, `ABORT` | Signed agreement lock-in |
| `EXECUTE` | `FINALIZE`, `ABORT` | Run agreed steps |
| `FINALIZE` | `END` | Emit final result and digest |
| `ABORT` | `END` | Terminate with reason code |

## API (proposed project API on top of py-libp2p)

The API below is the recommended surface for your agent framework.

### 1) Node lifecycle API

```python
class ArenaNode:
    async def start(self, listen_addrs: list[str]) -> None: ...
    async def stop(self) -> None: ...
    def peer_id(self) -> str: ...
    def add_bootstrap(self, addrs: list[str]) -> None: ...
```

### 2) Discovery and trust API

```python
class DiscoveryAPI:
    async def discover(self, topic: str) -> list[str]: ...
    async def connect(self, peer_multiaddr: str) -> bool: ...
    async def health(self, peer_id: str) -> dict: ...
```

### 3) Negotiation API

```python
class NegotiationAPI:
    async def propose(self, peer_id: str, proposal: dict) -> dict: ...
    async def counter(self, peer_id: str, proposal_id: str, changes: dict) -> dict: ...
    async def commit(self, peer_id: str, agreement: dict) -> dict: ...
    async def abort(self, peer_id: str, reason: str) -> None: ...
```

### 4) Execution API

```python
class ExecutionAPI:
    async def execute(self, peer_id: str, plan: dict) -> dict: ...
    async def status(self, trace_id: str) -> dict: ...
    async def finalize(self, trace_id: str, result: dict) -> dict: ...
```

### 5) Audit and metrics API

```python
class AuditAPI:
    async def append_event(self, trace_id: str, event: dict) -> None: ...
    async def export_trace(self, trace_id: str) -> dict: ...
    async def score_run(self, trace_id: str) -> dict: ...
```

## Mapping API to py-libp2p modules

- **Node start/stop:** `libp2p.new_host`, `host.run(...)`
- **Negotiation/Execution channels:** `host.set_stream_handler(...)`, `host.new_stream(...)`
- **PubSub announcements:** `GossipSub`, `Pubsub`
- **Peer routing/discovery:** `KadDHT`, rendezvous/bootstrap/mDNS
- **Security:** Noise/TLS + signed envelopes
- **Resilience:** relay v2, AutoNAT, hole punching

## Minimal endpoint-like contract (wire actions)

Even if transport is stream-based (not HTTP), define action names as a contract:

- `arena.hello`
- `arena.propose`
- `arena.counter`
- `arena.commit`
- `arena.execute.step`
- `arena.execute.result`
- `arena.abort`
- `arena.audit.export`

Each action uses the message envelope and must return:

```json
{
  "ok": true,
  "trace_id": "uuid-v4",
  "code": "OK|INVALID_SIG|TIMEOUT|POLICY_DENIED|REPLAY_DETECTED",
  "data": {}
}
```

## Example flow (end-to-end)

| Step | Sender | Receiver | Action | Expected result |
| --- | --- | --- | --- | --- |
| 1 | Agent A | py-libp2p network | discover/connect | Reachable peer route |
| 2 | Agent B | py-libp2p network | discover/connect | Reachable peer route |
| 3 | Agent A | Agent B | `HELLO` | Session context established |
| 4 | Agent B | Agent A | `HELLO_ACK` | Capability confirmation |
| 5 | Agent A | Agent B | `PROPOSE(policy, constraints)` | Candidate agreement |
| 6 | Agent B | Agent A | `COUNTER(optional)` | Revised terms (optional) |
| 7 | Agent A | Agent B | `COMMIT(agreement_hash, sig)` | Agreement lock request |
| 8 | Agent B | Agent A | `COMMIT_ACK(sig)` | Agreement lock confirmed |
| 9 | Agent A | Agent B | `EXECUTE(step_1..n)` | Task execution |
| 10 | Agent B | Agent A | `RESULT(status, output_hash)` | Output + status |
| 11 | Agent A | Audit layer | `audit.export(trace_id)` | Trace archived |
| 12 | Agent B | Audit layer | `audit.export(trace_id)` | Trace archived |

## Security requirements (non-negotiable)

- Verify signature on every state transition.
- Reject duplicate `msg_id` (replay cache).
- Enforce phase ordering (`COMMIT` cannot precede `PROPOSE`).
- Enforce TTL and timeout per phase.
- Log all rejects with reason code for later analysis.

## Bluetooth transport note

`py-libp2p` does not expose a first-class Bluetooth transport. The supported approach is a **BLE gateway/proxy** implemented in **`src/ble/`** (GATT/scan) and **`src/gateway/`** (handoff files + CLI): receive rendezvous data over BLE (e.g. JSON with a `multiaddr`), then dial with TCP/QUIC/WebSocket. See [ble_gateway_examples.md](ble_gateway_examples.md) and [py-libp2p discussion #1291](https://github.com/libp2p/py-libp2p/discussions/1291).

## Recommended first implementation slice

Build one vertical slice first:
1. Discovery + secure stream.
2. `HELLO -> PROPOSE -> COMMIT`.
3. One `EXECUTE` task.
4. `FINALIZE` + trace export.
5. Adversarial tests: invalid signature, replay, timeout.

This is enough to claim an ARENA-aligned MVP and expand iteratively.

