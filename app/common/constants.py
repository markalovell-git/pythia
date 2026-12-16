# The four chart angles; computed alongside the planets and stored in the same
# positions dict, but drawn and scored differently.
ANGLE_NAMES = frozenset({"ASC", "DSC", "MC", "IC"})

# The twelve signs in zodiac order; sign index = int(longitude // 30).
ZODIAC_SIGNS = (
    "Aries",
    "Taurus",
    "Gemini",
    "Cancer",
    "Leo",
    "Virgo",
    "Libra",
    "Scorpio",
    "Sagittarius",
    "Capricorn",
    "Aquarius",
    "Pisces",
)

VALID_ZODIAC_SYSTEMS = {"sidereal", "tropical"}
DEFAULT_ZODIAC_SYSTEM = "sidereal"

# Display names, in the order the UI offers them.
HOUSE_SYSTEM_LABELS = {"placidus": "Placidus", "whole_sign": "Whole Sign"}
VALID_HOUSE_SYSTEMS = set(HOUSE_SYSTEM_LABELS)
DEFAULT_HOUSE_SYSTEM = "placidus"

# Placidus is undefined above ~66.5° latitude (Arctic/Antarctic circles)
PLACIDUS_MAX_LATITUDE = 66.5


def placidus_latitude_error(house_system: str, lat: float) -> str | None:
    """Why this house system can't be used at this latitude, or None if it can.

    One rule for the account wizard and every backend path that sets either
    the latitude or the house system.
    """
    if house_system == "placidus" and abs(lat) > PLACIDUS_MAX_LATITUDE:
        return (
            f"Placidus is undefined this far from the equator (latitude {lat:.1f}°). "
            f"Please choose Whole Sign."
        )
    return None


# Diary categories: (slug, display name). Slugs are the storage form, joined
# as a pipe-delimited string ("|a|b|") matching the legacy diary.xml format.
DIARY_CATEGORIES: list[tuple[str, str]] = [
    ("spiritual_quest_and_experiences", "Spiritual Quest and experiences"),
    ("doing_in_the_world", "Doing in the World"),
    ("studies_and_arts", "Studies and Arts"),
    ("friends_and_relationships", "Friends and Relationships"),
    ("outing", "Outing"),
    ("travel", "Travel"),
    ("landmark", "Landmark"),
    ("health_and_physical_body", "Health and Physical Body"),
    ("family", "Family"),
    ("adversity_and_windfalls", "Adversity and Windfalls"),
    ("world", "World"),
    ("unsorted", "Unsorted"),
]

_CATEGORY_DISPLAY = dict(DIARY_CATEGORIES)


def category_display(slug: str) -> str:
    """Display name for a category slug; unknown slugs (e.g. a legacy 'gardening')
    fall back to a title-cased version."""
    return _CATEGORY_DISPLAY.get(slug, slug.replace("_", " ").title())


# AI providers offered in Settings (the stored ai_provider value)
# Display names, in the order the UI offers them.
AI_PROVIDER_LABELS = {
    "ollama": "Ollama (local)",
    "anthropic": "Claude (Anthropic)",
    "openai": "ChatGPT (OpenAI)",
}
VALID_AI_PROVIDERS = set(AI_PROVIDER_LABELS)
DEFAULT_AI_PROVIDER = "ollama"

# AI provider defaults — used as DB column defaults and frontend fallbacks
DEFAULT_ANTHROPIC_MODEL = "claude-opus-4-8"
DEFAULT_OPENAI_MODEL = "gpt-4o"
DEFAULT_OLLAMA_MODEL = "qwen3:14b"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
