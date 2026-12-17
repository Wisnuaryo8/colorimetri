"""Incubation timers.

While the app runs, timers count on the monotonic clock, so a clock jump (the
Pi has no RTC and may sync its time mid-incubation) cannot shorten a reaction.
Start times are also stored in UTC; after a restart they rebuild the timers.
"""
from __future__ import annotations

from dataclasses import dataclass

IDENTITY, PREREACTION, AWAIT_SAMPLE, INCUBATING, READY, DONE = (
    "identity", "prereaction", "await_sample", "incubating", "ready", "done")


@dataclass
class Phase:
    name: str
    remaining_s: float = 0.0     # for prereaction and incubating
    elapsed_s: float | None = None  # since the sample was added


class TimerBook:
    def __init__(self, clock, pre_reaction_s: float, reaction_s: float):
        self.clock = clock
        self.pre_reaction_s = float(pre_reaction_s)
        self.reaction_s = float(reaction_s)
        self._pre: dict[int, float] = {}
        self._inc: dict[int, float] = {}

    def mark_prereaction(self, run_id: int) -> None:
        self._pre[run_id] = self.clock.mono()

    def mark_incubation(self, run_id: int) -> None:
        self._inc[run_id] = self.clock.mono()

    def _elapsed(self, book: dict, run_id: int, utc_start: str | None) -> float | None:
        if utc_start is None:
            return None
        if run_id not in book:  # recovered after a restart
            book[run_id] = self.clock.mono() - max(0.0, self.clock.since(utc_start))
        return self.clock.mono() - book[run_id]

    def incubation_elapsed(self, run: dict) -> float | None:
        return self._elapsed(self._inc, run["id"], run["incubation_start"])

    def phase(self, run: dict) -> Phase:
        if run["status"] is not None:
            return Phase(DONE)
        inc = self.incubation_elapsed(run)
        if inc is not None:
            if inc >= self.reaction_s or run["timing_skipped"]:
                return Phase(READY, 0.0, inc)
            return Phase(INCUBATING, self.reaction_s - inc, inc)
        pre = self._elapsed(self._pre, run["id"], run["prereaction_start"])
        if pre is None:
            return Phase(IDENTITY)
        if pre >= self.pre_reaction_s:
            return Phase(AWAIT_SAMPLE)
        return Phase(PREREACTION, self.pre_reaction_s - pre)
