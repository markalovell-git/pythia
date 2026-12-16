"""Pure chart maths shared by the backend (app.astrology) and the frontend."""

# (name, exact angle, orb) in degrees. The orbs don't overlap, so a pair of
# longitudes is in at most one aspect.
ASPECTS = (
    ("conjunction", 0, 8),
    ("sextile", 60, 6),
    ("square", 90, 8),
    ("trine", 120, 8),
    ("opposition", 180, 8),
)

# Points that are always exactly opposite each other by definition, so their
# "aspect" carries no information.
_FIXED_OPPOSITIONS = ({"North Node", "South Node"}, {"ASC", "DSC"}, {"MC", "IC"})


def angular_difference(lon1: float, lon2: float) -> float:
    """Shortest angle between two longitudes, 0-180."""
    diff = abs(lon1 - lon2) % 360
    return diff if diff <= 180 else 360 - diff


def find_aspect(lon1: float, lon2: float) -> tuple[str, float, float] | None:
    """(aspect name, exact angle, orb) for two longitudes, or None."""
    diff = angular_difference(lon1, lon2)
    for name, angle, max_orb in ASPECTS:
        orb = abs(diff - angle)
        if orb <= max_orb:
            return name, angle, orb
    return None


def is_fixed_opposition(name1: str, name2: str) -> bool:
    """True for pairs that are opposite by construction (the nodes, ASC-DSC, MC-IC)."""
    return {name1, name2} in _FIXED_OPPOSITIONS


def house_number(longitude: float, cusps: list[float] | None) -> int | None:
    """Return 1-based house number for a longitude given 12 house cusps, or None."""
    if not cusps or len(cusps) != 12:
        return None
    for i in range(12):
        start = cusps[i]
        end = cusps[(i + 1) % 12]
        if end > start:
            if start <= longitude < end:
                return i + 1
        else:
            if longitude >= start or longitude < end:
                return i + 1
    return 1
