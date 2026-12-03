# -*- coding: utf-8 -*-
"""Reference lore data for the world of Feria not present in the .map file.

Everything described here supplements the map: calendar, seasons, demand
categories, currencies, all states from the Obsidian vault, guilds, mercenaries,
orders, mage towers, ruler types, event tables, and the Fourth Crusade to Kiros.
"""
import math

# ----------------------------------------------------------------------------
# Calendar
# ----------------------------------------------------------------------------
ERA_SHORT = "CE"
START_YEAR = 1250          # current year: 1250 CE (= 3250 E.S. in Feria chronology)
MAP_YEAR = 3060            # year in the Feria .map file (Azgaar)
MAP_YEAR_OFFSET = START_YEAR - MAP_YEAR  # offset for historical map events

MONTHS_UK = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# Geographical continent division by landmass names from .map
KIROS_LANDMASSES = {
    "Zugrimfanu", "Linnerg", "Maveham", "Wiskirk", "Witford", "Sacium", "Diguca", "Draconic",
}

# ----------------------------------------------------------------------------
# Demand
# ----------------------------------------------------------------------------
CATEGORIES = ["food", "utilities", "construction", "luxury", "military"]
CATEGORY_UK = {
    "food": "Food", "utilities": "Utilities & Fuel", "construction": "Construction",
    "luxury": "Luxury", "military": "Military Supply",
}
CAL_TARGET = {"food": 1.06, "utilities": 1.0, "construction": 0.9, "luxury": 0.9}
URBAN_LUXURY_BOOST = 2.5
URBAN_CONSTR_BOOST = 1.8

# ----------------------------------------------------------------------------
# Currency: 1 value unit in .map (grain = 1) = ``VALUE_TO_MM`` copper pieces.
# ----------------------------------------------------------------------------
VALUE_TO_MM = 10000        # 1 unit = 1 gp (vault rate 1 gp = 100 sp = 10,000 cp)
COIN_NAMES = [("pp", 1_000_000), ("gp", 10_000), ("sp", 100), ("cp", 1)]


def fmt_coins(value_units: float) -> str:
    """Converts value units into vault coins (pp/gp/sp/cp)."""
    try:
        val = float(value_units)
    except (TypeError, ValueError, OverflowError):
        val = 0.0
    if not math.isfinite(val) or val <= 0:
        return "0 cp"
    mm = int(round(val * VALUE_TO_MM))
    if mm <= 0:
        return "0 cp"
    parts = []
    for name, size in COIN_NAMES:
        q, mm = divmod(mm, size)
        if q:
            parts.append(f"{q} {name}")
    return " ".join(parts[:2])


# ----------------------------------------------------------------------------
# Goods names
# ----------------------------------------------------------------------------
GOODS_UK = {
    1: "Timber", 2: "Stone", 3: "Marble", 4: "Iron", 5: "Copper", 6: "Tin",
    7: "Silver", 8: "Gold", 9: "Grain", 10: "Cattle", 11: "Fish", 12: "Game",
    13: "Wine", 14: "Olives", 15: "Honey", 16: "Salt", 17: "Dates", 18: "Horses",
    19: "Elephants", 20: "Camels", 21: "Hemp", 22: "Pearls", 23: "Gemstones",
    24: "Dyes", 25: "Incense", 26: "Silk", 27: "Spices", 28: "Amber",
    29: "Furs", 30: "Sheep", 31: "Slaves", 32: "Tar", 33: "Saltpeter",
    34: "Coal", 35: "Oil", 36: "Mahogany", 37: "Whales/Blubber",
    38: "Sugarcane", 39: "Tea", 40: "Tobacco", 41: "Clay", 42: "White Sand",
    43: "Leather", 44: "Cloth", 45: "Garments", 46: "Ceramics", 47: "Glass",
    48: "Rope", 49: "Paper", 50: "Ink", 51: "Books", 52: "Sails",
    53: "Ships", 54: "Boots", 55: "Harnesses", 56: "Barrels", 57: "Bronze",
    58: "Tools", 59: "Arms", 60: "Gunpowder", 61: "Artillery", 62: "Coins",
    63: "Jewelry", 64: "Preserved Food", 65: "Vinegar", 66: "Cheese", 67: "Beer",
    68: "Liquor", 69: "Candles", 70: "Soap", 71: "Perfume",
    # Regional specialties (see data/special_goods.json)
    101: "Forest Honey", 102: "Steppe Cheese", 103: "Port Fish", 104: "River Sterlet",
    105: "Northern Fur", 106: "Mountain Ore", 107: "Grape Wine", 108: "Olive Oil",
    109: "Potter's Clay", 110: "Coastal Glass", 111: "Hemp Fiber", 112: "Forest Timber",
}

BULKY_TAGS = {"construction": 0.9, "fuel": 1.0, "food": 1.0, "ore": 1.1,
              "luxury": 0.25, "currency": 0.1, "specialty": 0.35}

# Stable good names -> canonical IDs from goods_default.json (71 goods, IDs 1..71).
# Use LD.GOOD_IDS instead of magic numbers in the importer and other modules.
GOOD_IDS = {
    "wood": 1, "stone": 2, "marble": 3, "iron": 4, "copper": 5, "tin": 6,
    "silver": 7, "gold": 8, "grain": 9, "cattle": 10, "fish": 11, "game": 12,
    "wine": 13, "olives": 14, "honey": 15, "salt": 16, "dates": 17, "horses": 18,
    "elephants": 19, "camels": 20, "hemp": 21, "pearls": 22, "gemstones": 23,
    "dyes": 24, "incense": 25, "silk": 26, "spices": 27, "amber": 28, "furs": 29,
    "sheep": 30, "slaves": 31, "tar": 32, "saltpeter": 33, "coal": 34, "oil": 35,
    "mahogany": 36, "whales": 37, "sugarcane": 38, "tea": 39, "tobacco": 40,
    "clay": 41, "white_sand": 42, "leather": 43, "cloth": 44, "garments": 45,
    "ceramics": 46, "pottery": 46, "glass": 47, "rope": 48, "ropes": 48,
    "paper": 49, "ink": 50, "books": 51, "sails": 52, "ships": 53, "boots": 54,
    "harnesses": 55, "barrels": 56, "bronze": 57, "tools": 58, "arms": 59,
    "gunpowder": 60, "artillery": 61, "coins": 62, "jewelry": 63,
    "preserved_food": 64, "vinegar": 65, "cheese": 66, "beer": 67, "liquor": 68,
    "candles": 69, "soap": 70, "perfume": 71,
}


def good_uk(gid, goods_dict=None):
    """Return localized good name with a safe fallback for custom IDs."""
    if gid in GOODS_UK:
        return GOODS_UK[gid]
    if goods_dict and gid in goods_dict:
        return translit(goods_dict[gid].get("name", f"Good #{gid}"))
    return f"Good #{gid}"

# ----------------------------------------------------------------------------
# Known states from campaign lore (key = map state name)
# ----------------------------------------------------------------------------
KNOWN_STATES = {
    # ===================== TURS CONTINENT =====================
    "Nimanchia": dict(
        uk="Nimanchian Empire", cont="Turs", capital="Nesploy", coins="Golden Senator",
        gov="Estate-Oligarchic Empire (Iron Senate)",
        ruler=("Emperor Henri IV de Nesploy", "male"),
        traits=["industrial", "warlike", "technocratic"],
        note="Industrial and military colossus of Turs under de facto Iron Senate rule; Project Aegis of Immortality.",
    ),
    "Ondia": dict(
        uk="Ondian Empire", cont="Turs", capital="Bouranvile", coins="Golden Griffin",
        gov="Feudal Estate Empire of Chivalric Law",
        ruler=("Emperor Leon II de Bouranvile", "male"),
        traits=["pious", "feudal", "martial"],
        note="Chivalric dynasties, allied with the Mages of White Robes and the Order of the Silver Griffin.",
    ),
    "Lial": dict(
        uk="Lial Empire", cont="Turs", capital="Razika", coins="Golden Dinar",
        gov="Eastern Nomadic Despotate / Shahanate",
        ruler=("Emir Bakhtiyar", "male"),
        traits=["mercantile", "desert", "cautious"],
        note="Desert empire of Rakhnid clans; caravan monopoly across the Great Dunes.",
    ),
    "Nagen": dict(
        uk="Republic of Nagen", cont="Turs", capital="Mith'jess", coins="Golden Crown",
        gov="Merchant-Oligarchic Maritime Republic (Council of Captains)",
        ruler=("Council of Captains", "collective"),
        traits=["naval", "mercantile", "whaling"],
        note="Whaling, polar trade syndicates, alchemical relic ice, and furs.",
    ),
    "Athas": dict(
        uk="Republic of Athas", cont="Turs", capital="Nar'tunek", coins="Silver Athas",
        gov="Plutocratic Merchant Republic",
        ruler=("Board of Directors of Artas", "collective"),
        traits=["mercantile", "smuggling"],
        note="Financial heart of Feria, sovereign base of the Artas International Guild and Makash border caravans.",
    ),
    "Lando": dict(
        uk="Kingdom of Lando", cont="Turs", capital="Intafon", coins="Lando Lion",
        gov="Feudal-Clan Monarchy of the 35 Lands",
        ruler=("High King Kenneth III Mac-Intafon", "male"),
        traits=["warlike", "feudal"],
        note="Largest kingdom of eastern Turs; mighty martial clans and druids.",
    ),
    "Donia": dict(
        uk="Theocracy of Donia", cont="Turs", capital="Martempier", coins="Bright Ducat",
        gov="Papal / Archiepiscopal Theocracy",
        ruler=("Supreme Hierarch of Donia", "male"),
        traits=["pious", "inquisitorial"],
        note="Guardian of religious orthodoxy on the Turs isthmus; Knights of the Sacred Ray.",
    ),
    "Nisar": dict(
        uk="Theocracy of Nisar", cont="Turs", capital="Rrokkaz'lu", coins="Star Coin",
        gov="Priestly Theocracy",
        ruler=("High Prophet of the Dawn", "male"),
        traits=["pious", "cautious"],
        note="Sacred lands of northern and eastern Turs; Order of the Dawn Prophets.",
    ),
    "Szez": dict(
        uk="Sezan Empire", cont="Turs", capital="Khitovar", coins="Iron Dinar",
        gov="Strict Military Dictatorship",
        ruler=("Supreme Commander of Sezan", "male"),
        traits=["warlike", "tyrant"],
        note="Militarized rival of Lial with hereditary martial law and siegecraft.",
    ),
    "Mos": dict(
        uk="Kingdom of Mos", cont="Turs", capital="Mar'ti", coins="Silver Crescent",
        gov="Coastal Sultanate of the Inner Gulf",
        ruler=("Sultan of Mar'ti", "male"),
        traits=["naval", "mercantile"],
        note="Wealthy merchant sultanate along the shores of Turs's Inner Gulf.",
    ),
    "Charenia": dict(
        uk="Kingdom of Charenia", cont="Turs", capital="Migni", coins="Silver Lily",
        gov="Feudal Kingdom",
        ruler=None, traits=["feudal", "cautious"],
        note="Ancient Luarian kingdom of central Turs.",
    ),
    "Satia": dict(
        uk="Principality of Satia", cont="Turs", capital="Mordes", coins="Silver Lily",
        gov="Refined Feudal Principality",
        ruler=None, traits=["mercantile", "reformer"],
        note="Court diplomacy, winemaking, and crafts of the eastern valley.",
    ),
    "Boisia": dict(
        uk="Principality of Boisia", cont="Turs", capital="Male", coins="Silver Lily",
        gov="Hereditary Chivalric Principality",
        ruler=None, traits=["martial", "feudal"],
        note="Chivalric principality at the crossroads of western Turs.",
    ),
    "Foria": dict(
        uk="Principality of Foria", cont="Turs", capital="Bacongen", coins="Silver Lily",
        gov="Buffer Feudal Principality",
        ruler=None, traits=["smuggling", "cautious"],
        note="Buffer between Ondia and Lial; land of smugglers and waystations.",
    ),
    "Bareaux": dict(
        uk="Kingdom of Bareaux", cont="Turs", capital="Bareaux", coins="Iron Mark",
        gov="Feudal Kingdom of Mountain Passes",
        ruler=None, traits=["martial", "industrial"],
        note="Harsh southern mountains, garrison fortresses, and iron mines.",
    ),
    "Rogentia": dict(
        uk="Kingdom of Rogentia", cont="Turs", capital="Rouvres", coins="Golden Anchor",
        gov="Maritime Kingdom",
        ruler=None, traits=["naval", "mercantile"],
        note="Mighty shipyards and merchant fleet in southwestern Turs.",
    ),
    "Vitrates": dict(
        uk="Kingdom of Vitrates", cont="Turs", capital="Vitrates", coins="Silver Sovereign",
        gov="Island Kingdom of the Straits",
        ruler=None, traits=["naval", "warlike"],
        note="Master of islands and straits in Turs's central gulf.",
    ),
    "Condia": dict(
        uk="Protectorate of Condia", cont="Turs", capital="Adfluensium", coins="Romian Denarius",
        gov="Romian Protectorate",
        ruler=None, traits=["feudal", "martial"],
        note="Western Romian enclave of Turs.",
    ),
    "Coria": dict(
        uk="Duchy of Coria", cont="Turs", capital="Augustaco", coins="Romian Denarius",
        gov="Romian Duchy",
        ruler=None, traits=["cautious", "pious"],
        note="Heir to ancient Romian coastal traditions.",
    ),
    "Caj": dict(
        uk="Protectorate of Caj", cont="Turs", capital="Sheiz", coins="Caravan Drachm",
        gov="Steppe Protectorate",
        ruler=None, traits=["desert", "cautious"],
        note="Frontier between the Aj'Snaga steppes and Rakhnid lands.",
    ),
    "Cek'su": dict(
        uk="Principality of Cek'su", cont="Turs", capital="Cek'su", coins="Silver Drachm",
        gov="Eastern Frontier Principality",
        ruler=None, traits=["warlike", "desert"],
        note="Borderland steppes of eastern Turs.",
    ),
    "Nar't": dict(uk="Grand Duchy of Nar't", cont="Turs", capital="Krusugef", coins="Silver Groat",
                  gov="Steppe Duchy", ruler=None, traits=["warlike"], note="Northeastern steppe of Turs."),
    "Ra": dict(uk="Duchy of Ra", cont="Turs", capital="Gresse", coins="Silver Groat",
               gov="Steppe Duchy", ruler=None, traits=["desert"], note="Between Nagen, Nisar, and Athas."),
    "Neu": dict(uk="Protectorate of Neu", cont="Turs", capital="Tolinesson", coins="Golden Senator",
                gov="Border Protectorate of Nimanchia", ruler=None, traits=["cautious"], note="Buffer protectorate east of Nimanchia."),
    "Autia": dict(uk="Heptarchy of Autia", cont="Turs", capital="Argis", coins="Silver Lily",
                  gov="League of Seven Cities", ruler=None, traits=["mercantile"], note="Southwestern city league of Turs."),
    "Ereia": dict(uk="March of Ereia", cont="Turs", capital="Bridivgdura", coins="Silver Lily",
                  gov="Border March", ruler=None, traits=["martial"], note="Borderlands near Lando."),

    # ===================== KIROS CONTINENT =====================
    "Galg": dict(
        uk="Galg Empire", cont="Kiros", capital="Nugukzinb", coins="Adamant Thaler",
        gov="Western Adamant Techno-Empire of Three Castes",
        ruler=("Council of Three Rings", "collective"),
        traits=["industrial", "besieged", "technocratic"],
        note="Heir to Calfond; subterranean hypogeum forts, 3,000 steam colossus-golems; battles the Black Rust curse.",
    ),
    "Burt": dict(
        uk="Republic of Burt", cont="Kiros", capital="Grimtiba", coins="Weighed Silver",
        gov="Martial Republic of Doppelsoldners",
        ruler=("Council of Burt", "collective"),
        traits=["warlike", "besieged", "industrial"],
        note="Land of the flamberge and iron industry; perimeter defense of the Eastern Hammer against undead hordes.",
    ),
    "Sulkun": dict(
        uk="Kingdom of Sulkun", cont="Kiros", capital="Sulkun", coins="Sulkun Iron Groat",
        gov="Sacred Bastion Kingdom",
        ruler=("Council of Registered Regiments", "collective"),
        traits=["besieged", "warlike", "pious"],
        note="Sacred fortress of the Northern Sacral Wall; held by the Registered Regiments.",
    ),
    "Olds": dict(
        uk="Kingdom of Olds", cont="Kiros", capital="Stigkan", coins="Rune Silver",
        gov="Traditional Patriarchal Monarchy",
        ruler=None, traits=["warlike", "besieged"],
        note="Oldest monarchy of the Northern Wall; realm of rune ice, at war with Burt.",
    ),
    "Usharb": dict(
        uk="Kingdom of Usharb", cont="Kiros", capital="Ingart", coins="Weighed Silver",
        gov="Military Monarchy",
        ruler=None, traits=["martial", "besieged"],
        note="Staunch ally of Burt; granite fortresses and heavy alchemical siege cannons.",
    ),
    "Nuhal": dict(
        uk="United Kingdom of Nuhal", cont="Kiros", capital="Dizir", coins="Fjord Silver",
        gov="United Fjord Monarchy",
        ruler=None, traits=["naval", "besieged"],
        note="Northeastern bastion of the Sacral Wall.",
    ),
    "Morn": dict(
        uk="Kingdom of Morn", cont="Kiros", capital="Barik", coins="Weighed Silver",
        gov="Feudal Kingdom",
        ruler=None, traits=["feudal", "besieged"],
        note="Feudal kingdom of the Northern Wall, vassal ties to Burt.",
    ),
    "Nulfod": dict(
        uk="Kingdom of Nulfod", cont="Kiros", capital="Habigi", coins="Weighed Silver",
        gov="Eastern Coastal Kingdom",
        ruler=None, traits=["martial", "besieged"],
        note="Holds the defense along the eastern coast of Kiros.",
    ),
    "Sad": dict(
        uk="Kingdom of Sad", cont="Kiros", capital="Nartek", coins="Weighed Silver",
        gov="Eastern Outpost Kingdom",
        ruler=None, traits=["cautious", "besieged"],
        note="Southeastern neighbor of Nulfod and Burt.",
    ),
    "Skip": dict(
        uk="Kingdom of Skip", cont="Kiros", capital="Skipton", coins="Cross Silver",
        gov="Chivalric Kingdom",
        ruler=None, traits=["martial", "pious", "besieged"],
        note="Stronghold of heavy knightly cavalry in southwestern Kiros; purges undead nests.",
    ),
    "Soroughia": dict(
        uk="Kingdom of Soroughia", cont="Kiros", capital="Helshead", coins="Weighed Silver",
        gov="Southwestern Marsh Kingdom",
        ruler=None, traits=["besieged", "cautious"],
        note="Marshland fortifications of southwestern Kiros.",
    ),
    "Sho": dict(
        uk="Grand Duchy of Sho", cont="Kiros", capital="Muri", coins="Weighed Silver",
        gov="Grand Duchy",
        ruler=None, traits=["feudal", "besieged"],
        note="Southern ally of Soroughia.",
    ),
    "Totlia": dict(
        uk="Principality of Totlia", cont="Kiros", capital="Sharbotes", coins="Weighed Silver",
        gov="Eastern Front Principality",
        ruler=("King Nit Helsbia", "male"),
        traits=["warlike", "besieged"],
        note="Eastern front outpost (Mayor Reginal Sharbotes); absorbs the first blows of undead breaches.",
    ),
    "Cleore": dict(
        uk="Grand Duchy of Cleore", cont="Kiros", capital="Berlingham", coins="Sun Silver",
        gov="Citadel of the Knights of the Sun Shield",
        ruler=None, traits=["martial", "pious"],
        note="Bastion of the heavy Knights of the Sun Shield.",
    ),
    "Kinia": dict(
        uk="Republic of Kinia", cont="Kiros", capital="Mebing", coins="Mebing Florin",
        gov="Free Merchant City-Republic",
        ruler=("Merchant Council of Mebing", "collective"),
        traits=["mercantile", "cautious"],
        note="Crossroads between Skip and Burt.",
    ),
    "God": dict(
        uk="Kingdom of God", cont="Kiros", capital="Clithering", coins="Silver Psalm",
        gov="Fanatical Monastic-Military Theocracy",
        ruler=("Holy Synod", "collective"),
        traits=["pious", "inquisitorial", "warlike"],
        note="Fiery theocracy of southern Kiros; every citizen is a warrior of faith.",
    ),
    "Mania": dict(
        uk="Kingdom of Mania", cont="Kiros", capital="Bermingly", coins="Fiery Stater",
        gov="Fanatical Fire Theocracy",
        ruler=("Council of Flame", "collective"),
        traits=["pious", "warlike", "besieged"],
        note="Southern fire theocracy on the edge of the Demonic Rift.",
    ),
    "Kiverland": dict(
        uk="Kiverian Theocracy", cont="Kiros", capital="Rotington", coins="Weighed Silver",
        gov="Southern Theocratic Dominion",
        ruler=None, traits=["pious", "besieged"],
        note="Southern ice frontiers of Kiros.",
    ),
    "Kjeland": dict(
        uk="Kieland Theocracy", cont="Kiros", capital="Gimsmar", coins="Weighed Silver",
        gov="Theocracy of Jarls and Frost-Spirit Shamans",
        ruler=None, traits=["pious", "warlike"],
        note="Southern glacial shores; fighting ice dragons and undead giants.",
    ),
    "Khiz": dict(
        uk="Khizan Theocracy", cont="Kiros", capital="Shatiz", coins="Rune Silver",
        gov="Subterranean Cavern Dominion",
        ruler=None, traits=["pious", "technocratic"],
        note="Keepers of subterranean rune barriers near Sulkun.",
    ),
    "Cre": dict(
        uk="Grand Duchy of Cre", cont="Kiros", capital="Blandford", coins="Westen Shilling",
        gov="Free Land of Westen",
        ruler=None, traits=["naval", "mercantile"],
        note="Eastern archipelago of Kiros, link to Turs.",
    ),
    "Feland": dict(
        uk="Grand Duchy of Feland", cont="Kiros", capital="Dartmouth", coins="Westen Shilling",
        gov="Free Land of Westen",
        ruler=None, traits=["naval", "cautious"],
        note="Island-and-strait realm in eastern Kiros.",
    ),
    "Bridland": dict(
        uk="Diocese of Bridland", cont="Kiros", capital="Harming", coins="Westen Shilling",
        gov="Theocracy of the Westen Lands",
        ruler=None, traits=["pious", "naval"],
        note="Ecclesiastical autonomy of Kiros's eastern peninsulas.",
    ),
    "Newland": dict(
        uk="Grand Duchy of Newland", cont="Kiros", capital="Axsbro", coins="Westen Shilling",
        gov="Free Land of Westen",
        ruler=None, traits=["naval", "warlike"],
        note="Maritime outpost of eastern Kiros.",
    ),
    "Mirati": dict(
        uk="Republic of Mirati", cont="Kiros", capital="Bathalfod", coins="Mirati Ducat",
        gov="Maritime Merchant Republic",
        ruler=("Port Council of Mirati", "collective"),
        traits=["naval", "mercantile"],
        note="Largest trading port of northwestern Kiros.",
    ),
    "Church of Tempus": dict(
        uk="Holy Land of the Church of Tempus", cont="Kiros", capital="Martius", coins="Crimson Stater",
        gov="Insular Military-Religious Order",
        ruler=("Archpaladin of Redemption", "male"),
        traits=["pious", "martial", "warlike"],
        note="Refuge of the Crimson Banner Order remnants; giant forge of enchanted steel.",
    ),
    "Cult of Beshaba": dict(
        uk="Holy Land of the Cult of Beshaba", cont="Kiros", capital="Vesali", coins="Black Stater",
        gov="Island Fortress of Beshaba's Prophetesses",
        ruler=("High Prophetess of the Black Horn", "female"),
        traits=["pious", "inquisitorial"],
        note="Priestesses ward calamities away from Kiros's defense lines.",
    ),
    "Skulls": dict(
        uk="Free City of Skulls", cont="Kiros", capital="The City of Skulls", coins="Bone Token",
        gov="Neutral City-State",
        ruler=("Magistrate of Skulls", "collective"),
        traits=["cautious", "mercantile"],
        note="Neutral port city-state on the borderlands.",
    ),
}

# Names: syllables by map culture (for remaining rulers)
CULTURE_SYLLABLES = {
    "Durinn":    (["Dur", "Bor", "Gim", "Tor", "Grim"], ["rin", "din", "mar", "bul", "dur"]),
    "Enlandic":  (["Ed", "Ger", "Wilm", "Oswald", "Reed"], ["ward", "ric", "mund", "olf", "lin"]),
    "Keltan":    (["Kay", "Bren", "Gwyn", "Mab", "Nial"], ["ddrin", "an", "og", "wis", "ar"]),
    "Mercian":   (["Mer", "Al", "Hen", "Ul", "Ber"], ["sian", "ric", "old", "win", "ram"]),
    "Westen":    (["Wes", "Gab", "Lu", "An", "Jac"], ["ten", "riel", "dovic", "toine", "mon"]),
    "Trow":      (["Tro", "Mol", "Gor", "Rok", "Zub"], ["go", "var", "bok", "dul", "nak"]),
    "Schwarzen": (["Schwarz", "Gott", "Ulch", "Wolf", "Gunt"], ["gang", "rach", "helm", "bald", "er"]),
    "Luarian":   (["Luar", "Henri", "Gasp", "Honore", "Bertr"], ["ien", "ar", "an", "ie", "onier"]),
    "Aj'Snaga":  (["Gar", "Mog", "Shak", "Urg", "Gaz"], ["ak", "dush", "nag", "grim", "buk"]),
    "Kobblin":   (["Kib", "Nik", "Gob", "Titz", "Fiz"], ["li", "bik", "nok", "zak", "tu"]),
    "Yotunn":    (["Jot", "Gri", "Tyr", "Ulv", "Skjol"], ["unn", "mnir", "gard", "ulf", "dor"]),
    "Romian":    (["Rom", "Cai", "Luc", "Mar", "Gai"], ["ulus", "ilius", "ian", "ius", "ent"]),
    "Norse":     (["Ragn", "Eir", "Bjorn", "Gunnar", "Sven"], ["ar", "ik", "ulf", "son", "old"]),
    "Rakhnid":   (["Rakh", "Zakh", "Mar", "Kass", "Il"], ["nid", "rak", "an", "khir", "drakh"]),
    "Nortumbic": (["Nor", "Edgar", "Ethel", "Osw", "Gar"], ["wald", "red", "ulf", "ric", "old"]),
    "Wildlands": (["Dik", "Gor", "Kar", "Bru", "Tal"], ["ar", "um", "ak", "og", "in"]),
}

RULER_TRAITS = {
    "warlike":       dict(war=1.8, trade=0.9, tax=1.0, label="Warlike"),
    "mercantile":    dict(war=0.6, trade=1.4, tax=0.9, label="Mercantile"),
    "pious":         dict(war=1.0, trade=0.9, tax=1.05, label="Pious"),
    "cautious":      dict(war=0.5, trade=1.1, tax=0.95, label="Cautious"),
    "reformer":      dict(war=0.8, trade=1.2, tax=1.0, label="Reformer"),
    "tyrant":        dict(war=1.4, trade=0.8, tax=1.35, label="Tyrant"),
    "industrial":    dict(war=1.1, trade=1.2, tax=1.05, label="Industrial"),
    "technocratic":  dict(war=1.0, trade=1.1, tax=1.0, label="Technocratic"),
    "feudal":        dict(war=1.2, trade=0.85, tax=0.95, label="Feudal"),
    "martial":       dict(war=1.4, trade=0.9, tax=1.0, label="Martial"),
    "naval":         dict(war=1.0, trade=1.3, tax=0.95, label="Naval"),
    "whaling":       dict(war=0.9, trade=1.2, tax=0.95, label="Whaling"),
    "desert":        dict(war=0.9, trade=1.2, tax=1.0, label="Desert"),
    "smuggling":     dict(war=0.7, trade=1.3, tax=0.85, label="Smuggling"),
    "inquisitorial": dict(war=1.3, trade=0.8, tax=1.1, label="Inquisitorial"),
    "besieged":      dict(war=1.6, trade=0.8, tax=1.15, label="Besieged"),
}
RANDOM_TRAIT_POOL = ["warlike", "mercantile", "pious", "cautious", "reformer", "tyrant"]

_TRANSLIT = []


def translit(name: str) -> str:
    s = (name if isinstance(name, str) else str(name)).strip() if name is not None else ""
    return s[:1].upper() + s[1:] if s else ""


GOV_PARAMS = {
    "Monarchy": dict(stab_base=62, war_tolerance=0.8, tax_norm=1.0),
    "Republic": dict(stab_base=58, war_tolerance=1.0, tax_norm=0.95),
    "Theocracy": dict(stab_base=66, war_tolerance=0.7, tax_norm=1.05),
    "Union": dict(stab_base=55, war_tolerance=0.9, tax_norm=1.0),
}

DIPLO_SCORE = {
    "Ally": 85, "Friendly": 55, "Neutral": 5, "Unknown": 0, "Suspicion": -25,
    "Rival": -50, "Enemy": -80, "Suzerain": 60, "Vassal": 60, "x": 0,
}
DIPLO_LABEL_UK = {
    "Ally": "Allies", "Friendly": "Friendly", "Neutral": "Neutral",
    "Unknown": "Unknown", "Suspicion": "Suspicious", "Rival": "Rivals",
    "Enemy": "Enemies", "Suzerain": "Suzerain", "Vassal": "Vassal",
}

PROVINCE_FORM_UK = {
    "County": "County", "Earldom": "Earldom", "Barony": "Barony",
    "Margrave": "Margraviate", "Parish": "Parish", "Canton": "Canton",
    "Prefecture": "Prefecture", "Territory": "Territory", "Shire": "Shire",
    "Captaincy": "Captaincy", "Region": "Region", "Department": "Department",
    "Island": "Island Governorate", "Colony": "Colony", "Tribe": "Tribal District",
    "Clan": "Clan Domain", "Seneschalty": "Seneschalty", "Islands": "Archipelago",
    "Land": "Land", "Area": "District", "Deanery": "Deanery", "Province": "Province",
    "Republic": "Autonomous Republic", "Landgrave": "Landgraviate",
    "Governorate": "Governorate", "District": "District",
    "Dependency": "Dependency", "State": "Principality", "Council": "Council",
    "Zone": "Zone", "Capital": "Capital District",
}

GOVERNOR_TITLE = {
    "County": "Count", "Earldom": "Earl", "Barony": "Baron",
    "Margraviate": "Margrave", "Parish": "Prelate", "Canton": "Consul",
    "Prefecture": "Prefect", "Territory": "Governor", "Shire": "Sheriff",
    "Captaincy": "Captain-Governor", "Region": "Voivode", "Department": "Intendant",
    "Island Governorate": "Admiral-Governor", "Colony": "Colonial Governor",
    "Tribal District": "Chieftain", "Clan Domain": "Clan Elder",
    "Seneschalty": "Seneschal", "Archipelago": "Island Captain",
    "Land": "Castellan", "District": "Elder", "Deanery": "Dean",
    "Province": "Proconsul", "Autonomous Republic": "Syndic",
    "Landgraviate": "Landgrave", "Governorate": "Governor",
    "Dependency": "Protector", "Principality": "Prince-Governor",
    "Council": "Council Chair", "Zone": "Commandant",
    "Capital District": "Lord Mayor",
}

GOVERNOR_TRAITS = {
    "wise_steward":      dict(prod=1.10, tax=1.05, siege_def=1.00, loyalty_drift=0.25, label="Wise Steward"),
    "iron_commander":    dict(prod=0.98, tax=1.00, siege_def=1.45, loyalty_drift=0.15, label="Iron Commandant"),
    "corrupt_collector": dict(prod=0.95, tax=0.80, siege_def=0.90, loyalty_drift=-0.20, label="Corrupt Collector"),
    "guild_patron":      dict(prod=1.12, tax=1.05, siege_def=1.00, loyalty_drift=0.10, label="Guild Patron"),
    "separatist":        dict(prod=1.00, tax=0.88, siege_def=0.85, loyalty_drift=-0.55, label="Ambitious Separatist"),
    "inquisitor":        dict(prod=0.97, tax=1.06, siege_def=1.20, loyalty_drift=0.20, label="Zealous Inquisitor"),
}

_TINCTURE_UK = {
    "gules": "gules", "azure": "azure", "or": "or",
    "argent": "argent", "sable": "sable", "vert": "vert",
    "purpure": "purpure", "tenne": "tenne", "murrey": "murrey",
}
_TINCTURE_ADJ = dict(_TINCTURE_UK)
_SHIELD_UK = {
    "heater": "heater shield", "pavise": "pavise shield", "round": "round shield",
    "spanish": "Spanish shield", "french": "French shield", "polish": "Polish shield",
    "oval": "oval shield", "erebor": "faceted shield", "swiss": "Swiss shield",
    "wedge": "wedge shield", "horsehead": "chamfron shield",
}
_CHARGE_UK = [
    ("griffin", "griffin"), ("lion", "lion"), ("eagle", "eagle"), ("dragon", "dragon"),
    ("sword", "sword"), ("axe", "axe"), ("tower", "tower"), ("castle", "castle"),
    ("crown", "crown"), ("cross", "cross"), ("salmon", "salmon"), ("fish", "fish"),
    ("tree", "tree"), ("oak", "oak"), ("horse", "horse"), ("unicorn", "unicorn"),
    ("ship", "ship"), ("anchor", "anchor"), ("star", "star"), ("sun", "sun"),
    ("moon", "crescent"), ("wolf", "wolf"), ("bear", "bear"), ("boar", "boar"),
    ("stag", "stag"), ("falcon", "falcon"), ("raven", "raven"), ("swan", "swan"),
    ("rose", "rose"), ("fleur", "fleur-de-lis"), ("key", "key"), ("bell", "bell"),
    ("buckle", "buckle"), ("lozenge", "lozenge"), ("chalice", "chalice"), ("book", "book"),
]


def blazon_coa(coa) -> str:
    """Build a readable heraldic blazon from Azgaar `coa`."""
    if not isinstance(coa, dict) or not coa:
        return "Plain banner without heraldic shield"
    t1 = _TINCTURE_UK.get(coa.get("t1", ""), "dark")
    sh = _SHIELD_UK.get(coa.get("shield", ""), "shield")
    parts = [f"On a {t1} {sh}"]
    div = coa.get("division")
    if isinstance(div, dict) and div.get("t"):
        parts.append(f"with {div.get('division', 'partition')} ({_TINCTURE_ADJ.get(div['t'], div['t'])})")
    ords = coa.get("ordinaries") or []
    if ords and isinstance(ords[0], dict):
        ot = _TINCTURE_ADJ.get(ords[0].get("t", ""), "")
        if ot:
            parts.append(f"and ordinary ({ot})")
    charges = coa.get("charges") or []
    ch_texts = []
    for ch in charges[:2]:
        if not isinstance(ch, dict) or not ch.get("charge"):
            continue
        raw = ch["charge"].lower()
        name_uk = next((uk for key, uk in _CHARGE_UK if key in raw), translit(ch["charge"]).lower())
        col = _TINCTURE_ADJ.get(ch.get("t", ""), "")
        ch_texts.append(f"{col} {name_uk}".strip())
    if ch_texts:
        parts.append("— " + ", ".join(ch_texts))
    return " ".join(parts) + "."

# ----------------------------------------------------------------------------
# Guilds & organizations from campaign lore
# ----------------------------------------------------------------------------
GUILDS = [
    dict(id="artas", name="Artas International Guild", kind="merchant", home="Nar'tunek", home_state="Athas",
         goods=[26, 27, 62, 63], wealth=1200, power=1.4,
         note="Heart of the global financial system, based in Athas and Turs ports (Escren). Ranks: Copper->Silver->Gold->Platinum->Electrum."),
    dict(id="makash", name="Makash Caravan League", kind="merchant", home="Nar'tunek", home_state="Athas",
         goods=[25, 27, 18, 20], wealth=450, power=1.1,
         note="Old Makash: transport of exotic goods, arcane components, and relics between Nimanchia, Aj'Snaga steppes, and Athas."),
    dict(id="night_gold", name="Night Gold", kind="shadow", home="Escren", home_state="Nimanchia",
         goods=[8, 7, 23], wealth=340, power=0.9, note="Led by Halt Kailos; shadow circulation of gold and gems."),
    dict(id="golden_dune", name="Golden Dune Oasis League", kind="merchant", home="Shriazi", home_state="Lial",
         goods=[16, 25, 27, 26, 20], wealth=560, power=1.2,
         note="Monopoly on caravans across the Great Dunes; Sheikh Nadir al-Shriazi."),
    dict(id="north_harpoon", name="Northern Harpoon Syndicate", kind="merchant", home="Mith'jess", home_state="Nagen",
         goods=[37, 29, 11], wealth=420, power=1.05,
         note="Whaling, whale oil, walrus ivory, and relic ice; Torold Frostbreaker."),
    dict(id="common_cause", name="Common Cause Guild", kind="craft", home="Nesploy", home_state="Nimanchia",
         goods=[58, 59], wealth=280, power=0.85, note="Artisan union of Nesploy."),
    dict(id="ustivaltsu", name="Ustivaltz Armourers Guild", kind="craft", home="Bouranvile", home_state="Ondia",
         goods=[59, 61, 4], wealth=250, power=0.85, note="Mining and armourers guild of Ondia."),
    dict(id="gear_senate", name="Senate Gear of Nesploy", kind="craft", home="Nesploy", home_state="Nimanchia",
         goods=[58, 60, 61], wealth=410, power=1.05, note="Technocratic engineers guild under the Iron Senate."),
    dict(id="spiders", name="Night Spiders of Escren", kind="shadow", home="Escren", home_state="Nimanchia",
         goods=[31, 27], wealth=140, power=0.7, note="Shadow network of Escren port, bribing the harbor watch."),
    dict(id="zkhoch", name="Assassins of Zkhoch Oasis", kind="shadow", home="Shriazi", home_state="Lial",
         goods=[], wealth=110, power=0.65, note="Desert guild of assassins."),
    dict(id="conclave_towers", name="Conclave of Towers of High Sorcery", kind="arcane", home="Mont", home_state="Nimanchia",
         goods=[49, 50, 51, 25], wealth=780, power=1.25,
         note="Union of the White (Solinari), Red (Lunitari), and Black (Nuitari) Towers. Law of Unity and the Test."),
    dict(id="doppel_guild", name="Doppelsoldner Guild of Burt", kind="military", home="Grimtiba", home_state="Burt",
         goods=[4, 59, 54], wealth=390, power=1.0,
         note="Elite flamberge swordsmen of Kiros; export veterans across the stormy ocean."),
]

# Mercenaries
MERCENARIES = [
    dict(id="grey_cloaks", name="Brotherhood of Grey Cloaks", size=2400, fee_per_head=1.2, home_state="Athas", unit="infantry"),
    dict(id="scorpions", name="Free Company of Scorpions", size=1800, fee_per_head=1.4, home_state="Lial", unit="archers"),
    dict(id="iron_griffons", name="Iron Griffons of Nimanchia", size=3200, fee_per_head=1.6, home_state="Nimanchia", unit="infantry"),
    dict(id="doppelsoldners", name="Free Regiment of Burt Doppelsoldners", size=2000, fee_per_head=1.8, home_state="Burt", unit="infantry"),
]

# Knightly / religious orders
ORDERS = [
    dict(id="silver_griffon", name="Order of the Silver Griffin", state="Ondia", strength=900, unit="cavalry"),
    dict(id="sacred_ray", name="Knights of the Sacred Ray of Donia", state="Donia", strength=700, unit="cavalry"),
    dict(id="crimson_redemption", name="Paladins of Redemption (Crimson Banner Order)", state="Church of Tempus", strength=850, unit="cavalry"),
    dict(id="sun_shield", name="Knights of the Sun Shield", state="Cleore", strength=600, unit="cavalry"),
    dict(id="iconoclasts", name="Iconoclasts (Undead Hunters)", state=None, strength=400, unit="infantry"),
]

# ----------------------------------------------------------------------------
# Event table
# ----------------------------------------------------------------------------
EVENT_TABLE = {
    # --- nature
    "drought":          dict(scope="state", weight=1.0, cat="nature", dur=(4, 10), sev=(1, 3)),
    "flood":            dict(scope="state", weight=0.8, cat="nature", dur=(2, 5), sev=(1, 3)),
    "bumper_harvest":   dict(scope="state", weight=1.0, cat="nature", dur=(3, 6), sev=(1, 2)),
    "locusts":          dict(scope="state", weight=0.35, cat="nature", dur=(2, 5), sev=(2, 3)),
    "harsh_winter":     dict(scope="state", weight=0.7, cat="nature", dur=(3, 5), sev=(1, 3)),
    "sea_storm":        dict(scope="market", weight=0.8, cat="nature", dur=(1, 3), sev=(1, 3)),
    "earthquake":       dict(scope="burg", weight=0.25, cat="nature", dur=(3, 8), sev=(1, 3)),
    "volcano":          dict(scope="marker", weight=0.15, cat="nature", dur=(6, 18), sev=(2, 3)),
    "wildfire":         dict(scope="burg", weight=0.4, cat="nature", dur=(2, 4), sev=(1, 2)),
    # --- disease
    "plague":           dict(scope="market", weight=0.18, cat="disease", dur=(3, 7), sev=(1, 3)),
    "cattle_murrain":   dict(scope="state", weight=0.45, cat="disease", dur=(3, 7), sev=(1, 2)),
    # --- economy
    "gold_rush":        dict(scope="burg", weight=0.35, cat="economy", dur=(6, 18), sev=(1, 3)),
    "mine_collapse":    dict(scope="burg", weight=0.35, cat="economy", dur=(4, 10), sev=(1, 2)),
    "piracy_surge":     dict(scope="market", weight=0.8, cat="economy", dur=(3, 9), sev=(1, 3)),
    "bandit_roads":     dict(scope="state", weight=0.8, cat="economy", dur=(3, 8), sev=(1, 3)),
    "market_panic":     dict(scope="market", weight=0.5, cat="economy", dur=(1, 3), sev=(1, 3)),
    "guild_strike":     dict(scope="burg", weight=0.5, cat="economy", dur=(1, 3), sev=(1, 2)),
    "trade_boom":       dict(scope="market", weight=0.7, cat="economy", dur=(3, 8), sev=(1, 2)),
    "tech_advance":     dict(scope="state", weight=0.3, cat="economy", dur=(12, 36), sev=(1, 2)),
    "caravan_lost":     dict(scope="edge", weight=0.6, cat="economy", dur=(1, 2), sev=(1, 2)),
    # --- politics
    "succession_crisis": dict(scope="state", weight=0.4, cat="politics", dur=(3, 9), sev=(1, 3)),
    "noble_conspiracy": dict(scope="state", weight=0.4, cat="politics", dur=(2, 6), sev=(1, 3)),
    "peasant_revolt":   dict(scope="state", weight=0.5, cat="politics", dur=(3, 8), sev=(1, 3)),
    "royal_wedding":    dict(scope="pair", weight=0.5, cat="politics", dur=(0, 0), sev=(1, 1)),
    "border_incident":  dict(scope="pair", weight=0.9, cat="politics", dur=(0, 0), sev=(1, 2)),
    "trade_embargo":    dict(scope="pair", weight=0.35, cat="politics", dur=(6, 18), sev=(1, 2)),
    "tax_reform":       dict(scope="state", weight=0.45, cat="politics", dur=(0, 0), sev=(1, 1)),
    "coup":             dict(scope="state", weight=0.12, cat="politics", dur=(2, 6), sev=(2, 3)),
    # --- magic & mythic (Third Dawn Era, Ash Wastes, Heraclitus)
    "monster_horde":    dict(scope="state", weight=0.5, cat="magic", dur=(2, 6), sev=(1, 3)),
    "dungeon_breach":   dict(scope="burg", weight=0.5, cat="magic", dur=(2, 8), sev=(1, 3)),
    "dragon_attack":    dict(scope="burg", weight=0.12, cat="magic", dur=(3, 9), sev=(2, 3)),
    "mana_surge":       dict(scope="state", weight=0.3, cat="magic", dur=(3, 9), sev=(1, 2)),
    "artifact_found":   dict(scope="state", weight=0.2, cat="magic", dur=(0, 0), sev=(1, 1)),
    "undead_incursion": dict(scope="state", weight=0.4, cat="magic", dur=(2, 8), sev=(1, 3)),
    "tower_breakthrough": dict(scope="state", weight=0.25, cat="magic", dur=(12, 30), sev=(1, 2)),
    "black_rust":       dict(scope="state", weight=0.22, cat="magic", dur=(4, 9), sev=(1, 3)),
}
EVENT_TITLES = {
    "drought": "Drought", "flood": "Flood", "bumper_harvest": "Bumper Harvest",
    "locusts": "Locust Swarm", "harsh_winter": "Harsh Winter", "sea_storm": "Sea Storm",
    "earthquake": "Earthquake", "volcano": "Volcano Eruption", "wildfire": "Great Wildfire",
    "plague": "Epidemic", "cattle_murrain": "Cattle Murrain", "gold_rush": "Gold Rush",
    "mine_collapse": "Mine Collapse", "piracy_surge": "Piracy Surge",
    "bandit_roads": "Bandits on the Roads", "market_panic": "Market Panic",
    "guild_strike": "Guild Strike", "trade_boom": "Trade Boom",
    "tech_advance": "Craft Breakthrough", "caravan_lost": "Caravan Raided",
    "succession_crisis": "Succession Crisis", "noble_conspiracy": "Noble Conspiracy",
    "peasant_revolt": "Peasant Revolt", "royal_wedding": "Royal Wedding",
    "border_incident": "Border Incident", "trade_embargo": "Trade Embargo",
    "tax_reform": "Tax Reform", "coup": "Coup d'Etat",
    "monster_horde": "Monster Horde", "dungeon_breach": "Dungeon Breach",
    "dragon_attack": "Dragon Attack", "mana_surge": "Mana Surge",
    "artifact_found": "Artifact Found", "undead_incursion": "Undead Incursion",
    "tower_breakthrough": "Mage Tower Breakthrough", "black_rust": "Black Rust Outbreak",
}

# EVENT_CHOICES: event key -> list of two action choices.
# The effects schema is intentionally simple (JSON numbers only):
#   stability, legitimacy, treasury, food_sat, lux_sat — additive deltas;
#   prod_agri, prod_all, rebuild, trade — multipliers (1.0 = unchanged);
#   mort — additive mortality modifier.
# Choice handling is performed by events.py; data only here.
EVENT_CHOICES = {
    "drought": [
        dict(id="relief", label="Open granaries",
             effects={"stability": 2.0, "treasury": -40.0, "food_sat": 0.05}),
        dict(id="irrigation", label="Mobilize peasants for irrigation",
             effects={"prod_agri": 1.08, "stability": -3.0, "mort": 0.0004}),
    ],
    "flood": [
        dict(id="rebuild", label="Rebuild bridges at state expense",
             effects={"treasury": -60.0, "rebuild": 1.35, "stability": 1.5}),
        dict(id="levy", label="Levy communal labor",
             effects={"rebuild": 1.2, "stability": -2.0, "legitimacy": -1.0}),
    ],
    "gold_rush": [
        dict(id="charter", label="Grant guild concession",
             effects={"treasury": 55.0, "prod_all": 1.05, "legitimacy": -1.0}),
        dict(id="crown", label="Seize mines for the crown",
             effects={"treasury": 90.0, "stability": -4.0, "prod_all": 0.97}),
    ],
    "trade_boom": [
        dict(id="lower_tariff", label="Lower tariffs",
             effects={"trade": 1.15, "treasury": -25.0, "stability": 1.0}),
        dict(id="toll", label="Raise harbor tolls",
             effects={"treasury": 45.0, "trade": 0.94, "legitimacy": -1.5}),
    ],
    "peasant_revolt": [
        dict(id="amnesty", label="Declare amnesty",
             effects={"stability": 6.0, "legitimacy": 2.0, "treasury": -30.0}),
        dict(id="suppress", label="Suppress by force",
             effects={"stability": -5.0, "treasury": -15.0, "mort": 0.001}),
    ],
    "tech_advance": [
        dict(id="patronize", label="Fund the workshop",
             effects={"treasury": -50.0, "prod_all": 1.06, "stability": 1.0}),
        dict(id="conscript", label="Conscript scholars into service",
             effects={"prod_all": 1.04, "legitimacy": 1.5, "trade": 0.98}),
    ],
    "noble_conspiracy": [
        dict(id="concede_tax", label="Concede to faction (cut taxes by 15%)",
             effects={"state": {"tax_mult": -0.15, "stability": 6.0, "legitimacy": -6.0}}),
        dict(id="crush_revolt", label="Crush conspirators by force",
             effects={"state": {"treasury": -45.0, "stability": -4.0, "legitimacy": 4.0}}),
    ],
    "faction_ultimatum": [
        dict(id="concede_tax", label="Concede to faction (cut taxes)",
             effects={"state": {"tax_mult": -0.15, "stability": 5.0, "legitimacy": -8.0}}),
        dict(id="bribe_leaders", label="Bribe faction leaders from treasury",
             effects={"state": {"treasury": -80.0, "stability": 3.0}}),
        dict(id="crush_revolt", label="Reject ultimatum and crush by force",
             effects={"state": {"stability": -5.0, "legitimacy": 4.0}, "mod": {"key": "prod_all", "val": 0.88, "months": 4}}),
    ],
}

# ----------------------------------------------------------------------------
# Modular city buildings (Phase 1)
# ----------------------------------------------------------------------------
BUILDINGS_CATALOG = {
    "granary": dict(
        id="granary",
        name="Granary",
        cost=280.0,
        port_only=False,
        desc="+15% food preservation and -35% famine mortality.",
    ),
    "shipyard": dict(
        id="shipyard",
        name="Harbor Shipyard",
        cost=420.0,
        port_only=True,
        desc="Ports only: +25% naval goods output and +18% sea trade.",
    ),
    "manufactory": dict(
        id="manufactory",
        name="Guild Manufactory",
        cost=460.0,
        port_only=False,
        desc="+22% craft workshop capacity in the city.",
    ),
    "mage_tower": dict(
        id="mage_tower",
        name="Mage Tower / Academy",
        cost=550.0,
        port_only=False,
        desc="+0.0025/mo to state tech, +20% books/paper, -15% arcane service prices.",
    ),
    "hospital": dict(
        id="hospital",
        name="Hospital / Temple of Mercy",
        cost=320.0,
        port_only=False,
        desc="-35% epidemic mortality and +0.8 state stability.",
    ),
    "citadel_fort": dict(
        id="citadel_fort",
        name="Citadel & Bastions",
        cost=500.0,
        port_only=False,
        desc="+45% province siege defense, enables city fortification.",
    ),
    "black_market": dict(
        id="black_market",
        name="Black Market",
        cost=240.0,
        port_only=False,
        desc="-12% sales tax collection, +35% smuggling under embargo, rare lots in D&D shop.",
    ),
}

# ----------------------------------------------------------------------------
# Fourth Great Crusade to Kiros scenario
# ----------------------------------------------------------------------------
CRUSADE = dict(
    name="Fourth Great Crusade to Kiros",
    sponsor_states=["Nimanchia", "Ondia", "Donia", "Lando", "Nagen"],
    start_after_months=6,
    muster_months=18,
    sail_months=4,
    campaign_months=24,
    tax_boost=1.25,
    demand_goods=[53, 52, 59, 64, 56, 18],  # ships, sails, arms, preserved food, barrels, horses
    demand_units=60.0,
    base_success=0.42,
)
