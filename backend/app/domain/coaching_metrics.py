"""Exact threshold rule shared by report generation and progression."""


def is_low_kd(kills: int, deaths: int) -> bool:
    """Apply the approved 0.90 heuristic before display rounding."""
    return deaths > 0 and kills * 10 < deaths * 9
