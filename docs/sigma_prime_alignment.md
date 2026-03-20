# Sigma Prime Alignment Notes

This document tracks practical alignment between this repository and Sigma Prime-style
LLM protocol-generation expectations (strict schema, deterministic fallback, and reproducible outcomes).

## Capability Matrix

| Capability | Status | Implementation |
| --- | --- | --- |
| Structured model output contract | Implemented | `LLMNegotiator` validates `phase` + `payload` and rejects malformed outputs. |
| Deterministic fallback | Implemented | Fallback path is explicitly deterministic and marks `decision_source=deterministic_fallback`. |
| Reproducibility modes | Implemented | CLI `--reproducibility-mode deterministic|balanced` toggles strictness and fallback mode. |
| Pre-execution invariants | Implemented | `ProtocolInvariantChecker` blocks unsafe terms before commit/execute. |
| Formal model artifact export | Implemented | Transition model JSON exported under `artifacts/formal_models/`. |
| Full formal verification pipeline | Planned | Hook artifacts exist; external checker integration is next. |

## Highest-Impact Parity Gaps Closed

1. Added strict output contracts for LLM negotiator decisions.
2. Added deterministic fallback behavior with explicit origin metadata.
3. Added reproducibility controls in runtime CLI.
4. Added invariant checks and transition artifact exports.

## Parity Demo Scenario

Use the parity benchmark demo:

```bash
PYTHONPATH=src .venv/bin/python demo/sigma_prime_parity_demo.py --runs 10 --counter
```

The demo executes deterministic and balanced reproducibility profiles and prints
success-rate deltas plus output report paths.
