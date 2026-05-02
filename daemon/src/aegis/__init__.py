"""
Aegis Daemon Package.

The main package for the Aegis daemon, providing:
- Daemon entry point (main)
- Configuration management (config)
- RPC server
- Heartbeat scheduler
- Safety policy engine
- Goal Mode Master Agent
- Skill Manager
"""

from aegis.daemon import main

__all__ = ["main"]
