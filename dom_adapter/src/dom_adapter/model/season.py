"""The month and season of a turn (RE_LOG E29).

A game starts in Spring of year 0 (the middle month of spring). The moves of turn N are resolved in month `N mod 12`
of year `N // 12`, counting from Early Spring = 0: turn 1 is Spring, turn 10 Winter, turn 16 Summer. Measured on
ai40: the events of the turn-N file are dated with turn N-1's month, on all 40 turns.

Manual (Heat/Cold scale variability): summer makes a province one step warmer and winter one step colder; caves
and outer planes have no seasons. The turn file's province scales leave the season out (ai40: capital 49 reads
Cold +1 in every summer and winter; the 42-41 river at cold [1, 0] was crossed on turn 10, in Winter), so the
temperature this turn is the stored scale plus `cold_shift`.
"""
from __future__ import annotations

MONTHS = ("Early Spring", "Spring", "Late Spring", "Early Summer", "Summer", "Late Summer",
          "Early Fall", "Fall", "Late Fall", "Early Winter", "Winter", "Late Winter")
SEASONS = ("spring", "summer", "fall", "winter")


def month(turn: int) -> int:
    """0 = Early Spring .. 11 = Late Winter: the month in which this turn's orders are carried out."""
    return turn % 12


def month_name(turn: int) -> str:
    return MONTHS[month(turn)]


def season(turn: int) -> str:
    return SEASONS[month(turn) // 3]


def year(turn: int) -> int:
    return turn // 12


def cold_shift(turn: int) -> int:
    """Cold added by the season on the surface: +1 in winter, -1 in summer (one step of heat), 0 otherwise."""
    return {"winter": 1, "summer": -1}.get(season(turn), 0)


def date(turn: int) -> dict:
    return {"month": month_name(turn), "season": season(turn), "year": year(turn),
            "cold_shift": cold_shift(turn), "evidence": "confirmed"}
