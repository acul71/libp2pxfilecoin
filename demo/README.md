# Demo Guide (All Demos)

This document covers all runnable demos in `demo/` plus the base CLI demo entrypoint used by those scripts.

## Quick Start

From repo root:

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent local --counter
```

If `.venv` is missing, create it and install dependencies first.

## Which Demo Should I Run?

| Goal | Run |
| --- | --- |
| Quick single-process negotiation sanity check | `-m cli.run_agent local --counter` |
| Real two-process libp2p server/client check | `-m cli.run_agent server` and `-m cli.run_agent client` |
| Scale test with many independent pairs | `demo/spawn_agents.py` |
| One-to-many or many-to-many topology behavior | `demo/topology_agents.py` |
| Adversarial wrong-secret and timeout behavior | `demo/extreme_tests.py` |
| Rich "agentic" live logs with LLM backend selection | `demo/local_llmstudio_agents.py` |
| BLE gateway → multiaddr handoff (Pi / Termux notes) | See `docs/ble_gateway_examples.md` and `examples/ble_gateway/` |

## 1) Base CLI Demo (`cli.run_agent`)

The core runner has three modes: `local`, `server`, `client`.

Local deterministic flow:

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent local --counter --output-trace demo/local_trace.json
```

Live server (terminal A):

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent server --counter --port 9000 --write-addr demo/server_addr.txt
```

Live client (terminal B):

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent client --counter --destination "$(cat demo/server_addr.txt)"
```

Negotiator backend selection:

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent local --counter --negotiator rule
PYTHONPATH=src .venv/bin/python -m cli.run_agent local --counter --negotiator llm --llm-provider mock
PYTHONPATH=src .venv/bin/python -m cli.run_agent local --counter --negotiator llm --llm-provider lmstudio --llm-base-url "http://localhost:1234/v1" --llm-model "local-model"
```

Optional post-COMMIT execution hook:

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent local --counter --execute-backend mock
```

## 2) Many Pairs Scale Demo (`demo/spawn_agents.py`)

Runs many concurrent server/client pairs.

- `--agents` is total logical agents and must be even.
- Example: `--agents 100` means 50 pairs.

```bash
PYTHONPATH=src .venv/bin/python demo/spawn_agents.py --agents 100 --counter --max-concurrency 25
```

Outputs aggregate success/failure and elapsed time.

## 3) Topology Demo (`demo/topology_agents.py`)

Runs explicit network topologies:

- `star`: one coordinator negotiates with all others.
- `mesh`: each agent negotiates with every other agent.

Star:

```bash
PYTHONPATH=src .venv/bin/python demo/topology_agents.py --topology star --agents 12 --counter
```

Mesh:

```bash
PYTHONPATH=src .venv/bin/python demo/topology_agents.py --topology mesh --agents 12 --counter --max-concurrency 32
```

Outputs session counts, success/failure totals, elapsed time, and failure samples if any.

## 4) Chaos Demo (`demo/extreme_tests.py`)

Runs adversarial suites over multiple pairs.

Wrong secret (expected invalid-signature/abort behavior):

```bash
PYTHONPATH=src .venv/bin/python demo/extreme_tests.py --mode wrong-secret --pairs 8 --max-concurrency 8
```

Timeout stress (forced delay beyond timeout window):

```bash
PYTHONPATH=src .venv/bin/python demo/extreme_tests.py --mode timeout --pairs 8 --max-concurrency 8
```

Outputs ok/failed totals and failure samples.

## 5) Rich Two-Agent LLM Demo (`demo/local_llmstudio_agents.py`)

Runs a live server/client pair with verbose per-agent logs showing message flow and negotiation decisions.

LM Studio backend:

```bash
PYTHONPATH=src .venv/bin/python demo/local_llmstudio_agents.py --counter --llm-provider lmstudio --llm-base-url "http://localhost:1234/v1" --llm-model "local-model"
```

Mock backend:

```bash
PYTHONPATH=src .venv/bin/python demo/local_llmstudio_agents.py --counter --llm-provider mock
```

Persist logs and traces:

```bash
PYTHONPATH=src .venv/bin/python demo/local_llmstudio_agents.py --counter --llm-provider mock --save-logs demo/out_llm_logs
```

Artifacts created when `--save-logs` is set:

- `agent_a.log`
- `agent_b.log`
- `server_trace.json`
- `client_trace.json`
- `server_addr.txt`

## 6) Existing Benchmark Notes

See `demo/benchmark_report.md` for previously captured benchmark and chaos run summaries.

## 7) Sigma Prime Parity Demo

Runs a reproducibility/parity micro-benchmark for negotiation outcomes:

```bash
PYTHONPATH=src .venv/bin/python demo/sigma_prime_parity_demo.py --runs 10 --counter
```

Related spec: `docs/sigma_prime_alignment.md`.

## 8) ARENA Evaluation Report Pack

Generate ARIA-style report packs (`json` + `md`) under `demo/reports/`:

```bash
PYTHONPATH=src .venv/bin/python demo/run_arena_evaluation.py --profile small
PYTHONPATH=src .venv/bin/python demo/run_arena_evaluation.py --profile adversarial
```

## Troubleshooting

- If live demos fail immediately, verify `py-libp2p` dependency is installed in `.venv`.
- If LLM Studio mode fails, verify your local endpoint is running and model is loaded.
- If a port is busy, rerun with a different `--port` or `--start-port`.
