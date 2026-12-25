from __future__ import annotations

from fastapi import Request

from .state import SimState


def sim_state(request: Request) -> SimState:
    """Return the app's simulator state, settled to the current time."""
    sim: SimState = request.app.state.sim
    sim.refresh()
    return sim
