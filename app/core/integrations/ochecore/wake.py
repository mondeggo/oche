"""Wake OcheCore's cameras for a game and tell when the board is ready for it.

OcheCore closes its cameras after its detection standby time (``standby_seconds``)
and then waits for its start command. Its Autodarts-compatible ``/api/state`` still
reports a running board ready for a throw, also while the board is too dark or not
empty, so its own ``/api/v1/status`` tells whether it can score.
"""

import asyncio

import httpx

ASLEEP = {"stopped", "standby"}


async def status(http: httpx.AsyncClient, url: str) -> dict:
    response = await http.get(f"{url}/api/v1/status", timeout=2)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Invalid OcheCore status")
    return data


async def command(http: httpx.AsyncClient, url: str, name: str) -> None:
    response = await http.post(f"{url}/api/v1/command", json={"command": name}, timeout=5)
    response.raise_for_status()


async def correct(http: httpx.AsyncClient, url: str, dart: int, label: str,
                  position: list[float] | None = None) -> bool:
    """Correct a dart of OcheCore's visit, as its own page does; True if it took it.

    A position (mm, y towards the 20) is where the dart really is: OcheCore keeps it with
    the correction, and with its pictures when it saves corrections for later study."""
    current = await status(http, url)
    if dart > len(current.get("throws") or []):
        return False
    command = {
        "command": "correct_throw", "dart": dart, "label": label,
        "expected_revision": current.get("revision"), "expected_session_id": current.get("session_id"),
    }
    if position is not None:
        command["position"] = position
    response = await http.post(f"{url}/api/v1/command", timeout=5, json=command)
    return response.is_success


async def asleep(http: httpx.AsyncClient, url: str) -> bool:
    """Whether OcheCore's cameras are closed for standby (or stopped) while it runs."""
    return (await status(http, url)).get("state") in ASLEEP


async def wake(http: httpx.AsyncClient, url: str) -> bool:
    """Send OcheCore's start command when its cameras are stopped or in standby; True if sent.

    A running OcheCore gets its wake command instead, which only counts as activity: a game
    calls this every few seconds, so a long pause between darts never lets the cameras fall
    into standby mid-game."""
    state = (await status(http, url)).get("state")
    if state not in ASLEEP:
        if state == "running":
            await command(http, url, "wake")
        return False
    await command(http, url, "start")
    return True


async def clear_stale_visit(http: httpx.AsyncClient, url: str, *, seconds: float = 6) -> bool:
    """Reset OcheCore's visit when it lists darts the board does not hold; True if sent.

    OcheCore keeps its visit through standby and restarts, and a dart it could not
    place can stay listed after the board is empty. A new game would wait for that
    dart to be cleared and score nothing. Darts still on the board are kept: they
    need a takeout, and a reset would make OcheCore ignore the next throws.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    # The cameras count the darts on the board a moment after they open.
    while True:
        current = await status(http, url)
        if current.get("state") == "running" and type(current.get("physical_darts")) is int:
            break
        if loop.time() >= deadline:
            return False
        await asyncio.sleep(0.25)
    if current["physical_darts"] or not current.get("throws"):
        return False
    await command(http, url, "reset")
    return True


def hold_reason(snapshot: dict) -> str | None:
    """What players must fix before the first dart, or None when OcheCore can score.

    Follows OcheCore's board activity: cameras that cannot see the board read TOO
    DARK, and a board that was not empty when the cameras started reads CLEAR THE
    BOARD. Nothing counts until every camera sees an empty board.
    """
    # Demo and control modes have no scene.
    if snapshot.get("mode") != "live":
        return None
    # The game wakes a sleeping board; its first dart waits for the cameras to see the board,
    # or it would land in the picture of the empty board and never be counted.
    if snapshot.get("state") != "running":
        return "Starting OcheCore's cameras."
    assigned = [
        camera.get("slot") for camera in snapshot.get("config", {}).get("cameras", []) if camera.get("device")
    ]
    cameras = {camera.get("slot"): camera.get("state") for camera in snapshot.get("cameras", [])}
    if any(cameras.get(slot) == "error" for slot in assigned):
        return "An OcheCore camera has an error. Check OcheCore's page in Integrations."
    if any(cameras.get(slot) != "streaming" for slot in assigned):
        return "Waiting for OcheCore's cameras to start."
    if not snapshot.get("capabilities", {}).get("vision"):
        return "Calibrate OcheCore before playing."
    if snapshot.get("blind_cameras"):
        return "Too dark. Turn on the light so OcheCore's cameras can see the board."
    scene = snapshot.get("scene")
    if scene == "empty":
        return None
    if scene == "unknown":
        return "Waiting for OcheCore to see the board."
    return "Clear the board. OcheCore sees something on it."


async def hold(http: httpx.AsyncClient, url: str) -> str | None:
    return hold_reason(await status(http, url))
