"""Backward-compatible re-exports of :mod:`ble` handoff I/O."""

from __future__ import annotations

from ble.handoff_io import read_handoff_json, read_handoff_json_sync

__all__ = ["read_handoff_json", "read_handoff_json_sync"]
