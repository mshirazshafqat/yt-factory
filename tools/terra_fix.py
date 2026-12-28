"""Rewrite QUEUED / CHECK Terra Drift posts: no animal sounds, calmer topics, titles max 60 chars.
CHECK posts are set back to QUEUED so they are produced again with the new sound filters."""
import json
import re

from factory import common as C

SWAP = {  # old keyword -> (new keyword, title, footage set, sound set, thumb)
    "forest sounds at night": ("rain sounds at night", "Rain Sounds at Night: Soft Rain in the Dark (12 Min)", "night", "rain", "RAIN AT\nNIGHT"),
    "birds chirping in the morning": ("gentle rain sounds", "Gentle Rain Sounds: Light Rain for Sleep (12 Min)", "rain", "rain", "GENTLE\nRAIN"),
    "forest sounds with birds": ("forest rain sounds", "Forest Rain Sounds: Rain Through the Trees (12 Min)", "forest", "rain", "FOREST\nRAIN"),
    "night sounds crickets": ("night rain sounds for sleeping", "Night Rain Sounds for Sleeping: Calm Rain (12 Min)", "night", "rain", "NIGHT\nRAIN"),
    "campfire sounds with crickets": ("fireplace sounds for sleeping", "Fireplace Sounds for Sleeping: Crackling Fire (12 Min)", "fire", "fire", "FIREPLACE\nSLEEP"),
    "night sounds in the woods": ("wind sounds in the forest", "Wind Sounds in the Forest: Trees in the Wind (12 Min)", "forest", "wind", "FOREST\nWIND"),
    "birds chirping and water sounds": ("creek sounds for sleeping", "Creek Sounds for Sleeping: Gentle Flowing Water (12 Min)", "water", "water", "CREEK\nSOUNDS"),
    "waterfall sounds and birds": ("waterfall white noise", "Waterfall White Noise: Steady Falling Water (12 Min)", "water", "water", "WATERFALL\nWHITE NOISE"),
}
FOOT = {
    "night": dict(footage_require=["night", "moon", "dark", "evening", "dusk", "rain", "stars"], footage_queries=["rain night", "night forest", "moon clouds", "dark rain", "night sky trees", "dusk forest"], footage_exclude=["city", "people", "car", "street", "party", "neon"]),
    "rain": dict(weather="rain", footage_require=["rain", "raindrops", "raindrop", "rainy", "rainfall", "drops", "wet"], footage_queries=["rain forest", "rain leaves", "raindrops leaves", "rainy forest", "rain trees", "rain moss"], footage_exclude=["snow", "street", "umbrella", "road", "window", "beach", "city", "people"]),
    "forest": dict(footage_require=["forest", "trees", "woods", "leaves", "nature", "moss"], footage_queries=["forest", "forest trees", "green forest", "forest path", "woods", "forest wind"], footage_exclude=["people", "city", "road", "car", "fire", "hiker", "bird"]),
    "fire": dict(footage_require=["fire", "fireplace", "campfire", "flames", "embers", "bonfire"], footage_queries=["fireplace", "fire flames", "campfire", "embers", "bonfire night"], footage_exclude=["people", "house fire", "city", "forest fire", "wildfire", "burning building"]),
    "water": dict(footage_require=["waterfall", "stream", "creek", "river", "water", "brook", "cascade"], footage_queries=["forest stream", "creek", "brook", "waterfall", "mountain stream", "river rocks"], footage_exclude=["people", "swimmer", "city", "boat", "bridge", "kayak"]),
}
SOUND = {
    "rain": [{"query": "rain", "gain_db": 0, "min_s": 60}, {"query": "light rain", "gain_db": -5, "min_s": 30}, {"query": "rain drops", "gain_db": -9, "min_s": 20}],
    "fire": [{"query": "fire crackling", "gain_db": 0, "min_s": 60}, {"query": "fireplace", "gain_db": -4, "min_s": 30}, {"query": "campfire", "gain_db": -8, "min_s": 30}],
    "wind": [{"query": "wind", "gain_db": 0, "min_s": 60}, {"query": "wind trees", "gain_db": -4, "min_s": 30}, {"query": "leaves rustling", "gain_db": -8, "min_s": 20}],
    "water": [{"query": "stream", "gain_db": 0, "min_s": 60}, {"query": "river", "gain_db": -4, "min_s": 30}, {"query": "waterfall", "gain_db": -8, "min_s": 30}],
}
ANIMAL_Q = ("bird", "cricket", "owl", "frog", "insect")
TITLES = {  # short titles for the ramp posts (keyword first, max 60)
    "thunderstorm sounds for sleeping": "Thunderstorm Sounds for Sleeping: Rain and Thunder (12 Min)",
    "ocean waves sounds for deep sleep": "Ocean Waves Sounds for Deep Sleep: Calm Sea (12 Min)",
    "waterfall sounds for sleeping": "Waterfall Sounds for Sleeping: No Music (12 Min)",
    "snow storm sounds for sleeping": "Snow Storm Sounds for Sleeping: Blizzard Wind (12 Min)",
}


def main():
    cfg = C.config()
    cal = cfg["calendar"]
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc)
    evs = C.events(cal, (now - dt.timedelta(days=1)).isoformat(), (now + dt.timedelta(days=40)).isoformat())
    changed = 0
    for ev in evs:
        st = C.state(ev)
        sp = C.spec(ev)
        if not sp or sp.get("channel") != "terra" or st not in ("QUEUED", "CHECK", "FAILED"):
            continue
        kw = sp["keyword"]
        if kw in SWAP:
            nk, title, fset, sset, thumb = SWAP[kw]
            for k in ("weather",):
                sp.pop(k, None)
            sp.update(FOOT[fset])
            sp["sound_layers"] = SOUND[sset]
            sp.update(keyword=nk, title=title, slug=nk.replace(" ", "-"), overlay_text=title.split(":")[0], thumb_text=thumb,
                      tags=[nk] + [t for t in sp["tags"] if t != kw][:7])
            sp["description"][0] = nk[0].upper() + nk[1:] + ": " + sp["description"][0].split(": ", 1)[-1]
        sp["sound_layers"] = [l for l in sp["sound_layers"] if not any(a in l["query"] for a in ANIMAL_Q)] or SOUND["rain"]
        sp.pop("min_luma", None)  # keep the normal darkness rule: dark clips showed as black gaps; short footage is now reused instead
        if any(w in sp["keyword"] for w in ("storm", "thunder", "night", "fire")):
            extra = ["rain clouds", "storm sky", "rainy night", "lightning night", "dark forest rain", "cloudy sky"]
            sp["footage_queries"] = list(dict.fromkeys(sp["footage_queries"] + extra))
        if sp["keyword"] in TITLES:
            sp["title"] = TITLES[sp["keyword"]]
        if len(sp["title"]) > 60:
            sp["title"] = re.sub(r":[^:(]+\(", ": Calm (", sp["title"]) if len(re.sub(r":[^:(]+\(", ": Calm (", sp["title"])) <= 60 else sp["title"][:60]
        human = re.sub(r"Keyword: [^(\n]+", f"Keyword: {sp['keyword']} ", C.human_part(ev))
        human = re.sub(r"^Drive folder:.*?\n\n", "", human, flags=re.S)
        if st in ("CHECK", "FAILED"):
            human = "Rebuilt with field recordings only (no talk, music or animal sounds).\n" + human
        C.patch_event(cal, ev["id"], summary=f"QUEUED | Terra Drift | {sp['title']}",
                      description=human.strip() + "\n\n" + C.SPEC_MARK + "\n" + json.dumps(sp, indent=1))
        changed += 1
        print("FIXED", ev["start"].get("dateTime", "")[:10], st, "->", "QUEUED", len(sp["title"]), "chars")
    print("TERRA_FIX_OK", changed)


if __name__ == "__main__":
    main()
