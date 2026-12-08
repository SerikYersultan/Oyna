from .models import Level

WEIGHTS = {"city": 30, "availability": 25, "level": 20, "positions": 15, "sport": 10}


def overlap(need, have, weight, label):
    if not need:
        return 0, f"The team has no preferred {label}s."
    if not have:
        return 0, f"The player has not shared {label}s."
    matched = len(set(need) & set(have))
    label = label + "s" if len(need) != 1 else label
    return weight * matched // len(need), f"Matched {matched} of {len(need)} preferred {label}."


def compatibility(team, profile):
    if not profile.show_details:
        return dict.fromkeys(WEIGHTS, 0), dict.fromkeys(WEIGHTS, "The player keeps this preference private.")

    same_city = team.city_id == profile.city_id
    sports = list(profile.sports.all())
    same_sport = any(sport.pk == team.sport_id for sport in sports)
    level = 0
    if team.level and profile.level:
        distance = abs(Level.values.index(team.level) - Level.values.index(profile.level))
        level = WEIGHTS["level"] * (2 - distance) // 2
        level_reason = ("Same playing level.", "One playing level apart.", "Two playing levels apart.")[
            distance
        ]
    else:
        level_reason = "The team or player has not specified a playing level."

    availability, availability_reason = overlap(
        team.availability, profile.availability, WEIGHTS["availability"], "time window"
    )
    positions, position_reason = overlap(team.positions, profile.positions, WEIGHTS["positions"], "position")
    points = {
        "city": WEIGHTS["city"] if same_city else 0,
        "availability": availability,
        "level": level,
        "positions": positions,
        "sport": WEIGHTS["sport"] if same_sport else 0,
    }
    reasons = {
        "city": "Same city."
        if same_city
        else ("Different cities." if profile.city_id else "The player has not shared a city."),
        "availability": availability_reason,
        "level": level_reason,
        "positions": position_reason,
        "sport": "The team sport is among the player's preferences."
        if same_sport
        else (
            "The player prefers other sports." if sports else "The player has not shared preferred sports."
        ),
    }
    return points, reasons
