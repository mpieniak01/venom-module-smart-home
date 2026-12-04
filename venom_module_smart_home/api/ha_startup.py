from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from shutil import which

import httpx

logger = logging.getLogger(__name__)
CONTAINER = "home-assistant"


async def _docker(*command: str, timeout: float = 8) -> tuple[bool, str]:
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout)
        return process.returncode == 0, stdout.decode(errors="replace").strip()
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.wait()


async def _start_container() -> None:
    desktop = which("docker.exe")
    if desktop:
        docker = (desktop, "--context", "desktop-linux")
        ready = False
        with suppress(TimeoutError):
            ready, _ = await _docker(*docker, "info", "--format", "{{.ServerVersion}}")
        if not ready:
            started, _ = await _docker(desktop, "desktop", "start", "--timeout", "45", timeout=48)
            if not started:
                logger.warning("Smart Home could not start Docker Desktop.")
                return
    else:
        executable = which("docker")
        if executable is None:
            logger.warning("Smart Home could not find a local Docker client.")
            return
        docker = (executable, "--host", "unix:///var/run/docker.sock")

    found, running = await _docker(
        *docker, "container", "inspect", "--format", "{{.State.Running}}", CONTAINER
    )
    if not found:
        logger.warning("Smart Home could not find the %s container on local Docker.", CONTAINER)
        return
    if running == "true":
        return

    started, _ = await _docker(*docker, "container", "start", CONTAINER)
    if started:
        logger.info("Smart Home started the existing %s container.", CONTAINER)
    else:
        logger.warning("Smart Home could not start the %s container.", CONTAINER)


async def start_home_assistant(client: httpx.AsyncClient) -> None:
    try:
        await client.get("", timeout=1.5)
        return
    except httpx.RequestError:
        pass

    try:
        await _start_container()
    except (OSError, TimeoutError):
        logger.warning("Smart Home could not reach local Docker during startup.")
