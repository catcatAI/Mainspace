"""Mainspace Runtime — software-level lifecycle skeleton.

This package implements the *software* side of system boot/shutdown:
state machine, journal/checkpoint, mechanism self-check, policy/resmgr stubs,
session skeleton, and an explicitly software-only PowerAdapter.

It deliberately does NOT touch machine power, system services, or kernel
configuration. Those are separate, opt-in adapters.
"""

__version__ = "0.1.0"
