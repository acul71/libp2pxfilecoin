# Multi-Agent Spawn Demo

This demo runs many concurrent negotiation sessions using the MVP stack.

- 1 pair = 2 agents (server + client)
- `--agents 100` => 50 concurrent pairs (bounded by `--max-concurrency`)

## Run

```bash
PYTHONPATH=src .venv/bin/python demo/spawn_agents.py --agents 100 --counter --max-concurrency 25
```

## Notes

- Uses real libp2p server/client flows from `cli.run_agent`.
- Uses unique per-pair secret and port.
- Emits aggregate success/failure summary only (no persistent traces).

## Topology demos

`topology_agents.py` adds two explicit network shapes:

- **Star (one-to-many)**: one coordinator negotiates with all other agents.
- **Mesh (many-to-many)**: each agent negotiates with every other agent.

### Star

```bash
PYTHONPATH=src .venv/bin/python demo/topology_agents.py --topology star --agents 12 --counter
```

### Mesh

```bash
PYTHONPATH=src .venv/bin/python demo/topology_agents.py --topology mesh --agents 12 --counter --max-concurrency 32
```

## Extreme chaos tests

Wrong secret (invalid signature / abort path):

```bash
PYTHONPATH=src .venv/bin/python demo/extreme_tests.py --mode wrong-secret --pairs 8 --max-concurrency 8
```

Timeout stress (forced inter-phase delays):

```bash
PYTHONPATH=src .venv/bin/python demo/extreme_tests.py --mode timeout --pairs 8 --max-concurrency 8
```

## Optional execution hook after COMMIT

You can trigger execution after successful negotiation using CLI flags.

Mock backend (safe local test):

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent local --counter --execute-backend mock
```

FEVM (requires RPC URL, and suitable action params):

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent client --destination "$DEST" \
  --execute-backend fevm --execute-rpc-url "http://127.0.0.1:8545" \
  --execute-action get_balance --execute-address "0xYourAddress"
```

Lotus:

```bash
PYTHONPATH=src .venv/bin/python -m cli.run_agent client --destination "$DEST" \
  --execute-backend lotus --execute-rpc-url "http://127.0.0.1:1234/rpc/v0" \
  --execute-token "$LOTUS_TOKEN"
```
