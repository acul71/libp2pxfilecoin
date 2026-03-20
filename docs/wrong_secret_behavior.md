# Wrong Secret Behavior (When It Fails vs When It Does Not)

This document explains when `wrong-secret` causes negotiation failure in the current MVP, and when it does not.

## What "secret" means in this MVP

The `secret` is used for HMAC signing and verification of negotiation envelopes.

- Sender signs envelope payload with `secret`.
- Receiver verifies signature with its local `secret`.
- If verification fails, receiver returns `ABORT` with `reason_code=INVALID_SIG`.

## Where this check happens

In the current flow, signature verification is performed on every incoming envelope:

- `HELLO`
- `PROPOSE`
- `COUNTER` (if present)
- `COMMIT`

If any one of these fails verification, the session terminates.

## When `wrong-secret` fails

`wrong-secret` fails whenever client and server are not using the same signing key.

Typical examples:

- Server starts with `--secret alpha`, client uses `--secret beta`.
- In chaos mode `wrong-secret`, each pair intentionally uses mismatched client/server secrets.

Observed behavior in tests:

- Session aborts quickly.
- Client receives: `Negotiation aborted by peer: INVALID_SIG`.

## When it does NOT fail

It does not fail when both peers use the same `secret`.

Typical examples:

- Live demo where client and server share the same secret value.
- Topology runs (star/mesh) where each session uses a matched per-pair/per-target secret.

Observed behavior:

- Session proceeds through negotiation phases.
- Ends in `COMMIT` on success path.

## Practical matrix

| Client secret | Server secret | Expected result |
| --- | --- | --- |
| Same value | Same value | Signature checks pass; negotiation can continue |
| Different value | Different value | `ABORT` with `INVALID_SIG` |
| Empty/missing while peer uses non-empty | Non-empty | Signature verification failure (`INVALID_SIG`) |

## How to reproduce quickly

### Success case (same secret)

```bash
# Terminal 1
PYTHONPATH=src .venv/bin/python -m cli.run_agent server --port 9011 --secret demo-shared-secret --write-addr server_addr.txt

# Terminal 2
DEST=$(cat server_addr.txt)
PYTHONPATH=src .venv/bin/python -m cli.run_agent client --destination "$DEST" --secret demo-shared-secret
```

### Failure case (wrong secret)

```bash
# Terminal 1
PYTHONPATH=src .venv/bin/python -m cli.run_agent server --port 9011 --secret server-secret --write-addr server_addr.txt

# Terminal 2
DEST=$(cat server_addr.txt)
PYTHONPATH=src .venv/bin/python -m cli.run_agent client --destination "$DEST" --secret client-secret
```

Expected failure:

- Negotiation stops with `ABORT`.
- Reason code: `INVALID_SIG`.

## Relation to py-libp2p transport security

This `secret` is **application-layer envelope signing** in your MVP.
It is separate from libp2p transport security mechanisms (Noise/TLS), which still protect the connection channel.

In other words:

- Transport security protects peer channel.
- This `secret` protects protocol-message authenticity inside your negotiation logic.
