"""
Aegis Daemon Entry Point.

The main entry point for the Aegis agent daemon. Handles:
- Configuration loading and workspace bootstrapping
- Database initialization
- RPC server lifecycle
- Heartbeat scheduler
- Safety policy engine
- Unix domain socket server for JSON-RPC communication
- Graceful shutdown on SIGTERM/SIGINT

Usage:
    python -m aegis.daemon
    python -m aegis.daemon --socket /path/to/aegis.sock
    python -m aegis.daemon --debug
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys
from pathlib import Path

import structlog

from aegis.config import AegisConfig
from aegis.memory.db import Database
from aegis.rpc.server import AegisRPCServer
from aegis.workspace.bootstrap import Bootstrap
from aegis.heartbeat.scheduler import HeartbeatScheduler
from aegis.safety.policy import PolicyEngine
from aegis.skill_manager import SkillManager


def setup_logging(debug: bool = False) -> None:
    """
    Configure structured logging for the daemon.

    Args:
        debug: If True, set log level to DEBUG, otherwise INFO
    """
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer() if sys.stderr.isatty() else structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.DEBUG if debug else logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def _ensure_aegis_dirs(config: AegisConfig) -> None:
    """
    Ensure all required Aegis directories exist.

    Args:
        config: AegisConfig with paths to create
    """
    # Main aegis directory
    aegis_dir = config.socket_path.parent  # ~/.aegis
    aegis_dir.mkdir(parents=True, exist_ok=True)

    # Workspace subdirectories
    config.workspace_dir.mkdir(parents=True, exist_ok=True)
    (config.workspace_dir / "memory").mkdir(exist_ok=True)
    (config.workspace_dir / "projects").mkdir(exist_ok=True)
    (config.workspace_dir / "skills").mkdir(exist_ok=True)

    # Sessions directory
    sessions_dir = aegis_dir / "sessions"
    sessions_dir.mkdir(exist_ok=True)

    # Logs directory
    logs_dir = aegis_dir / "logs"
    logs_dir.mkdir(exist_ok=True)


def _load_or_create_config(config_path: Path, debug: bool = False) -> AegisConfig:
    """
    Load configuration from file, or create a default one.

    Args:
        config_path: Path to the config.yaml file
        debug: Debug flag for log level override

    Returns:
        Loaded or default AegisConfig
    """
    if config_path.exists():
        try:
            config = AegisConfig.load_from_file(config_path)
            if debug:
                config.log_level = "DEBUG"
            return config
        except Exception as e:
            print(f"Warning: Failed to load config from {config_path}: {e}")
            print("Using default configuration")

    # Create default config
    config = AegisConfig()
    if debug:
        config.log_level = "DEBUG"

    try:
        config.save_to_file(config_path)
        print(f"Created default config at {config_path}")
    except Exception as e:
        print(f"Warning: Could not save default config: {e}")

    return config


async def async_main(socket_path: Path, debug: bool = False) -> None:
    """
    Main async entry point for the Aegis daemon.

    Args:
        socket_path: Path to the Unix domain socket
        debug: Enable debug logging
    """
    log = structlog.get_logger()
    log.info("aegis_daemon_starting", socket=str(socket_path), debug=debug, pid=os.getpid())

    # Default config path
    config_path = Path.home() / ".aegis" / "config.yaml"

    # Load or create configuration
    config = _load_or_create_config(config_path, debug)

    # Ensure required directories exist
    _ensure_aegis_dirs(config)

    # Initialize database
    db = Database(config.db_path)
    await db.initialize()
    log.info("database_initialized", path=str(config.db_path))

    # Bootstrap workspace if needed
    bootstrap = Bootstrap(db, config.workspace_dir)
    if not await bootstrap.is_initialized():
        log.info("workspace_not_initialized", path=str(config.workspace_dir))
        await bootstrap.run()
    else:
        # Sync workspace files to database
        await bootstrap.update_from_files()

    # Initialize RPC server
    rpc_server = AegisRPCServer(db, socket_path, config)
    log.info("rpc_server_initialized", socket=str(socket_path))

    # Initialize heartbeat scheduler
    heartbeat = HeartbeatScheduler(
        db,
        agent=rpc_server.agent,
        config=_convert_to_heartbeat_config(config),
    )
    heartbeat.start()
    log.info("heartbeat_scheduler_configured", skills_dir=str(config.skills_dir))

    # Initialize skill manager
    skill_manager = SkillManager(config.skills_dir, config)
    log.info("skill_manager_initialized", skills_dir=str(config.skills_dir))

    # Initialize safety policy engine
    policy_engine = PolicyEngine()
    log.info("policy_engine_initialized", rules=policy_engine.get_rules_summary())

    # Setup signal handlers for graceful shutdown
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    shutdown_complete = asyncio.Event()

    def signal_handler(sig: int) -> None:
        """Handle shutdown signals."""
        log.info("shutdown_signal_received", signal=sig, signal_name=signal.Signals(sig).name)
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, lambda s=sig: signal_handler(s))
        except NotImplementedError:
            # Windows doesn't support add_signal_handler
            pass

    # Start RPC server as a task
    rpc_task = asyncio.create_task(rpc_server.serve())
    log.info("rpc_server_listening", socket=str(socket_path))

    # Wait for shutdown signal
    try:
        await stop_event.wait()
    except asyncio.CancelledError:
        pass

    # Graceful shutdown
    log.info("initiating_graceful_shutdown")

    # Cancel RPC server
    rpc_task.cancel()
    try:
        await asyncio.wait_for(rpc_task, timeout=5.0)
    except (asyncio.CancelledError, asyncio.TimeoutError):
        pass

    # Stop heartbeat
    await heartbeat.stop()

    # Close database
    await db.close()

    log.info("shutdown_complete")
    shutdown_complete.set()


def _convert_to_heartbeat_config(config: AegisConfig):
    """Convert AegisConfig to HeartbeatScheduler config format."""
    from aegis.heartbeat.scheduler import AegisConfig as HeartbeatConfig
    return HeartbeatConfig(
        workspace_path=config.workspace_dir,
        skills_path=config.skills_dir,
        model_name=config.model.model,
        model_endpoint=config.model.base_url,
        model_api_key=config.model.api_key,
    )


def main() -> None:
    """
    Main entry point for the Aegis daemon.

    Parses command-line arguments and starts the async event loop.
    """
    parser = argparse.ArgumentParser(
        description="Aegis Agent Daemon",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python -m aegis.daemon                    # Start with default settings
    python -m aegis.daemon --debug            # Start with debug logging
    python -m aegis.daemon --socket /tmp/aegis.sock  # Custom socket path
        """,
    )
    parser.add_argument(
        "--socket",
        type=Path,
        default=Path.home() / ".aegis" / "aegis.sock",
        help="Unix domain socket path (default: ~/.aegis/aegis.sock)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging (overrides config)",
    )
    args = parser.parse_args()

    # Setup logging
    setup_logging(debug=args.debug)

    # Ensure socket parent directory exists
    args.socket.parent.mkdir(parents=True, exist_ok=True)

    # Remove existing socket file if present
    if args.socket.exists():
        args.socket.unlink()

    try:
        asyncio.run(async_main(args.socket, args.debug))
    except KeyboardInterrupt:
        # Normal shutdown on Ctrl+C
        pass
    except Exception as e:
        log = structlog.get_logger()
        log.error("daemon_startup_failed", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
