"""Land each clip in the output folder already stamped.

The engine saves into a hidden staging folder inside the output folder (same
disk, so the last step is one atomic rename). As each prompt's results come
back they are stamped and only then moved into place, keeping ``relative_dir``
subfolders. Once a file is visible in the output folder the run never touches
it again: the user may be editing it (flagging) while later prompts still run.
"""

import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from loguru import logger

from .markdown_parser import _FENCE_RE

STAGING = ".staging"


def _move(path: Path, src: Path, dst: Path) -> Path:
    target = dst / path.relative_to(src)
    if target != path:
        target.parent.mkdir(parents=True, exist_ok=True)
        path.replace(target)
    return target


def _generated_text(text: str) -> str:
    """``text`` with ``generated: true`` in its front matter, nothing else changed."""
    lines = text.split("\n")
    eol = "\r" if lines[0].endswith("\r") else ""
    fences = [i for i, line in enumerate(lines) if _FENCE_RE.match(line.strip())]
    if len(fences) < 2 or fences[0] != 0:
        return (eol + "\n").join(["---", "generated: true", "---", "", ""]) + text
    block = range(1, fences[1])
    for i in block:
        if lines[i].startswith("generated:"):
            lines[i] = re.sub(
                r"^generated:([ \t]*)[^\s#]*", lambda m: f"generated:{m[1] or ' '}true", lines[i]
            )
            break
    else:
        at = next((i + 1 for i in block if lines[i].startswith("version:")), 1)
        lines.insert(at, "generated: true" + eol)
    return "\n".join(lines)


def _mark_generated(prompt_file: Path) -> None:
    """Mark the prompt file as generated; a failure never fails the run."""
    try:
        old = prompt_file.read_bytes()
        new = _generated_text(old.decode("utf-8")).encode("utf-8")
        if new != old:
            prompt_file.write_bytes(new)
    except (OSError, UnicodeError) as exc:
        logger.error(f"Could not mark {prompt_file.name} as generated: {exc}")


def _land(result: Any, src: Path, dst: Path, stamp: Callable[[Any], None] | None) -> Any:
    """Stamp and move one result out of ``src``; results already out are left as is."""
    metadata = getattr(result, "metadata", None)
    log = metadata.get("error_log") if isinstance(metadata, dict) else None
    if log and Path(log).is_file() and Path(log).is_relative_to(src):
        metadata["error_log"] = str(_move(Path(log), src, dst))
    path = getattr(result, "path", None)
    if getattr(result, "status", "") != "ok" or not path or not Path(path).is_relative_to(src):
        return result
    if stamp is not None:
        stamp(result)
    result.path = _move(Path(path), src, dst)
    _mark_generated(Path(result.source_path))
    return result


def run_landed(
    engine: Any, inputs: list[Any], output_dir: Path, stamp: Callable[[Any], None] | None
) -> list[Any]:
    """``engine.run(inputs)`` with every clip landing finished as its prompt returns.

    An engine without ``_output_dir`` saves straight into the output folder; its
    clips are stamped in place once the run is over, as before.
    """
    if not hasattr(engine, "_output_dir"):
        results = engine.run(inputs)
        for result in results:
            if getattr(result, "status", "") == "ok" and getattr(result, "path", None):
                if stamp is not None:
                    stamp(result)
                _mark_generated(Path(result.source_path))
        return results
    staging = output_dir / STAGING
    original_dir = engine._output_dir
    run_one = getattr(engine, "_run_one", None)
    engine._output_dir = staging

    def land(result: Any) -> Any:
        return _land(result, staging, output_dir, stamp)

    if run_one is not None:
        # The serial loop and the batch runner both call _run_one, so wrapping it
        # lands each prompt while the others are still running.
        engine._run_one = lambda *a, **k: [land(r) for r in run_one(*a, **k)]
    try:
        # Skipped or crashed prompts never pass through _run_one.
        return [land(r) for r in engine.run(inputs)]
    finally:
        engine._output_dir = original_dir
        if run_one is not None:
            engine._run_one = run_one
        if staging.is_dir():
            for left in sorted(staging.rglob("*")):
                if left.is_file() and not left.name.endswith(".part"):
                    _move(left, staging, output_dir)
        shutil.rmtree(staging, ignore_errors=True)
