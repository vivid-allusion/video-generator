"""First-run wizard path — engine check, interactive wizard, STANDBY seeding."""

import sys
import tempfile
from pathlib import Path
from typing import Any

from loguru import logger

from ..auth import get_api_key_interactive
from ..engine_helpers import load_engine_or_install, print_engine_not_found


def handle_first_run(
    platform: str,
    search_paths: list[Path],
    dry_run: bool,
    auto_install: str | None,
) -> tuple[str, str | None] | None:
    """Check for engine, launch wizard if missing, seed STANDBY profiles.

    Profiles are seeded into 02.STANDBY/ only — 03.PROFILES/ is never
    auto-populated; the user copies a standby YAML there to activate it.

    Returns (platform, api_key) on success, None on non-TTY
    failure (caller should exit).
    """
    has_engine = False
    for sp in search_paths:
        try:
            for entry in sp.iterdir():
                if entry.is_dir() and entry.name.startswith("engine-"):
                    has_engine = True
                    platform = entry.name.removeprefix("engine-")
                    break
        except OSError:
            continue
        if has_engine:
            break

    api_key: str | None = None
    if not dry_run and not has_engine:
        if sys.stdin.isatty():
            platform, api_key = get_api_key_interactive()
            auto_install = platform
        else:
            print_engine_not_found(platform)
            return None

    profile: dict[str, Any] = {"platform": platform}
    engine_output_dir = Path(tempfile.gettempdir())

    try:
        load_engine_or_install(
            platform, search_paths, profile, engine_output_dir, api_key, auto_install
        )
    except FileNotFoundError:
        print_engine_not_found(platform)
        logger.info(
            "Re-run with --install-default-engine=replicate to auto-install the default Engine."
        )
        return None

    return platform, api_key
