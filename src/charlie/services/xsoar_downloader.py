from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

_REQUIRED_ENV = ("DEMISTO_BASE_URL", "DEMISTO_API_KEY")

# demisto-sdk download requires the output path to be inside a Packs/ directory.
# We create this structure under the content root so callers don't need to know
# about the constraint.
_PACK_SUBDIR = Path("Packs") / "Custom"

log = logging.getLogger(__name__)


def download_xsoar_content(content_root: Path, insecure: bool = False) -> None:
    missing = [v for v in _REQUIRED_ENV if not os.environ.get(v)]
    if missing:
        raise RuntimeError(
            f"set {' and '.join(missing)} first (XSOAR 8 also needs XSIAM_AUTH_ID, the ID column of the API key)"
        )

    sdk_path = shutil.which("demisto-sdk")
    if sdk_path is None:
        raise RuntimeError("demisto-sdk not found; install it with: uv tool install demisto-sdk")
    log.debug("demisto-sdk found at %s", sdk_path)

    pack_dir = content_root / _PACK_SUBDIR
    log.debug("pack_dir: %s (exists=%s)", pack_dir, pack_dir.exists())
    # The last good download stays in place until a new one succeeds.
    staging_root = content_root.with_name(f"{content_root.name}.downloading")
    staging = staging_root / _PACK_SUBDIR
    shutil.rmtree(staging_root, ignore_errors=True)
    staging.mkdir(parents=True)

    cmd = ["demisto-sdk", "download", "--all-custom-content", "--output", str(staging)]
    if insecure:
        cmd.append("--insecure")
    log.debug("running: %s", " ".join(cmd))
    log.debug("DEMISTO_BASE_URL=%s", os.environ.get("DEMISTO_BASE_URL", "<not set>"))

    result = subprocess.run(cmd, capture_output=True, text=True)
    log.debug("return code: %d", result.returncode)
    if result.stdout.strip():
        log.debug("stdout:\n%s", result.stdout.strip())
    if result.stderr.strip():
        log.debug("stderr:\n%s", result.stderr.strip())

    if result.returncode != 0:
        successful = _parse_successful_count(result.stdout)
        if successful > 0:
            # Partial failure — some items couldn't be downloaded (e.g. unsupported type).
            # Log a warning and continue; the successfully downloaded content is usable.
            log.warning(
                "demisto-sdk download completed with errors (%d succeeded). Run with -v for details.",
                successful,
            )
        else:
            raise RuntimeError(_failure_message(result.stderr or result.stdout, insecure))

    # The whole folder goes, because it may hold a clone from an earlier git setup.
    shutil.rmtree(content_root, ignore_errors=True)
    pack_dir.parent.mkdir(parents=True, exist_ok=True)
    staging.replace(pack_dir)
    shutil.rmtree(staging_root, ignore_errors=True)


def _failure_message(output: str, insecure: bool) -> str:
    message = f"demisto-sdk download failed:\n{output.strip()}"
    if not insecure and "certificate" in output.lower():
        message += "\nIf your server uses a self-signed certificate, run: charlie setup xsoar --insecure"
    return message


def _parse_successful_count(stdout: str) -> int:
    for line in stdout.splitlines():
        if line.startswith("Successful downloads:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError:
                return 0
    return 0
