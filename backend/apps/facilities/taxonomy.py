from .models import City, Sport

CITY_NAMES = {"almaty": "Almaty", "astana": "Astana", "shymkent": "Shymkent"}
SPORT_NAMES = {
    "football": "Football",
    "basketball": "Basketball",
    "volleyball": "Volleyball",
    "tennis": "Tennis",
    "padel": "Padel",
    "badminton": "Badminton",
}


def ensure_taxonomies():
    cities = {
        slug: City.objects.get_or_create(slug=slug, defaults={"name": name})[0]
        for slug, name in CITY_NAMES.items()
    }
    sports = {
        slug: Sport.objects.get_or_create(slug=slug, defaults={"name": name})[0]
        for slug, name in SPORT_NAMES.items()
    }
    return cities, sports
