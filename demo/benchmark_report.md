# Negotiation MVP Demo Report

Date: 2026-03-19

This report summarizes topology-scale and chaos/timeout test runs executed against the current MVP implementation.

## Environment

- Runtime: Python 3.13 `.venv`
- Transport/runtime stack: `py-libp2p` + Trio
- Protocol flow: `HELLO -> PROPOSE -> COUNTER -> PROPOSE -> COMMIT` (when counter enabled)

## Scale benchmark

Command:

```bash
PYTHONPATH=src .venv/bin/python demo/topology_agents.py --topology mesh --agents 100 --counter --max-concurrency 128
```

Observed output:

- Topology: mesh (many-to-many)
- Agents: 100
- Sessions: 9900
- Success: 9900
- Failed: 0
- Elapsed: 117.15s

## Chaos tests

### 1) Wrong secret (invalid signatures / abort path)

Command:

```bash
PYTHONPATH=src .venv/bin/python demo/extreme_tests.py --mode wrong-secret --pairs 4 --max-concurrency 4 --start-port 9800
```

Observed output:

- Pairs: 4
- Successful pairs: 0
- Failed pairs: 4
- Failure reason: `Negotiation aborted by peer: INVALID_SIG`
- Elapsed: 0.04s

Interpretation:

- Signature verification and ABORT signaling are functioning correctly.

### 2) Forced timeout (inter-phase delay > timeout window)

Command:

```bash
PYTHONPATH=src .venv/bin/python demo/extreme_tests.py --mode timeout --pairs 4 --max-concurrency 4 --start-port 9900
```

Observed output:

- Pairs: 4
- Successful pairs: 0
- Failed pairs: 4
- Failure reason: `Session ... timed out after 15000ms`
- Elapsed: 16.08s

Interpretation:

- FSM timeout guard is functioning correctly under delayed client behavior.

## Additional topology smoke runs

Commands:

```bash
PYTHONPATH=src .venv/bin/python demo/topology_agents.py --topology star --agents 6 --counter
PYTHONPATH=src .venv/bin/python demo/topology_agents.py --topology mesh --agents 6 --counter --max-concurrency 12
```

Observed:

- Star: 5/5 sessions success
- Mesh: 30/30 sessions success

## Validation status

Regression tests were run after demo updates:

- `13 passed`

## Conclusion

The MVP currently supports:

- point-to-point negotiation sessions,
- one-to-many star orchestration,
- many-to-many mesh orchestration at 100-agent scale,
- explicit failure handling for invalid signatures and timeout conditions.

This provides a practical ARENA-style baseline for utility/security experiments under both normal and adversarial conditions.
