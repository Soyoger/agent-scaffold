"""Compatibility shim; import from `tracing` to avoid the stdlib `trace` module."""

from tracing import JsonlSpanExporter, Tracing

__all__ = ["JsonlSpanExporter", "Tracing"]
