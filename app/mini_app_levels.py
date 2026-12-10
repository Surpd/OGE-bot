"""Player levels derived solely from lifetime XP."""
from math import isqrt


def level_start(level: int) -> int:
    return 25 * (level - 1) * (level + 10) // 2


def player_level(xp: int) -> dict[str, int]:
    # Invert the sum of the arithmetic sequence with exact integer rounding.
    level = 1 + (isqrt(121 + 8 * xp // 25) - 11) // 2
    progress = xp - level_start(level)
    target = level_start(level + 1) - level_start(level)
    return {"number": level, "progress": progress, "target": target, "remaining": target - progress}
