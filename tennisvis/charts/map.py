"""Data for the moving map: the Top 100 once a quarter, with birthplaces and countries. Drawn by assets/chart-map.js."""

from .. import feeds, queries
from ..countries import ISO3, country_name

# ISO 3166 letters to the numbers that name the shapes in assets/geo/world.json. Reunion, Martinique and Guadeloupe have no shape of their own.
NUMBERS = {x[:3]: x[3:] for x in """
AFG004 ALB008 DZA012 ASM016 AND020 AGO024 ATG028 AZE031 ARG032 AUS036 AUT040 BHS044 BHR048 BGD050 ARM051 BRB052 BEL056 BMU060 BTN064 BOL068 BIH070 BWA072
BRA076 BLZ084 SLB090 BRN096 BGR100 MMR104 BDI108 BLR112 KHM116 CMR120 CAN124 CPV132 CYM136 CAF140 LKA144 CHL152 CHN156 TWN158 COL170 COG178 COD180 COK184
CRI188 HRV191 CUB192 CYP196 CZE203 BEN204 DNK208 DOM214 ECU218 SLV222 ETH231 ERI232 EST233 FJI242 FIN246 FRA250 PYF258 DJI262 GAB266 GEO268 PSE275 DEU276
GHA288 GRC300 GRD308 GUM316 GTM320 GUY328 HTI332 HND340 HKG344 HUN348 ISL352 IND356 IDN360 IRN364 IRQ368 IRL372 ISR376 ITA380 CIV384 JAM388 JPN392 KAZ398
JOR400 KEN404 PRK408 KOR410 KWT414 KGZ417 LAO418 LBN422 LSO426 LVA428 LBY434 LIE438 LTU440 LUX442 MAC446 MDG450 MYS458 MDV462 MLI466 MLT470 MRT478 MUS480
MEX484 MCO492 MNG496 MDA498 MNE499 MAR504 MOZ508 OMN512 NAM516 NPL524 NLD528 CUW531 ABW533 NCL540 VUT548 NZL554 NIC558 NER562 NGA566 NOR578 MNP580 MHL584
PAK586 PAN591 PNG598 PRY600 PER604 PHL608 POL616 PRT620 PRI630 QAT634 ROU642 RUS643 RWA646 KNA659 LCA662 VCT670 SMR674 SAU682 SEN686 SRB688 SYC690 SLE694 SGP702
SVK703 VNM704 SVN705 ZAF710 ZWE716 ESP724 SDN729 SUR740 SWZ748 SWE752 CHE756 SYR760 TJK762 THA764 TGO768 TON776 TTO780 ARE784 TUN788 TUR792 TKM795 UGA800
UKR804 MKD807 EGY818 GBR826 TZA834 USA840 VIR850 BFA854 URY858 UZB860 VEN862 WSM882 YEM887 ZMB894 XKXKosovo
""".split()}      # noqa: SIM905


@feeds.feed("map")
def world(tour="M"):
    """{places: birthplaces are known, countries: [code, name, shape], players: [id, name, country, longitude, latitude, birthplace],
    lists: [date, players, ranks, points, positions that are estimated]}.

    Players and countries are positions in their lists. Ranks are 0 when they simply count up, points 0 where that list has none."""
    feeds.one_of(tour, ("M", "W"), "tour")
    lists, people = queries.quarter_lists(tour)
    at = {p["player_id"]: i for i, p in enumerate(people)}
    codes = list(dict.fromkeys(p["ioc"] for p in people))

    def person(p):
        who = [p["player_id"], p["name"], codes.index(p["ioc"])]
        return who if p["lat"] is None else [*who, round(p["lon"], 2), round(p["lat"], 2), p["birthplace"]]

    def one(r):
        ranks = 0 if r["ranks"] == list(range(1, len(r["ids"]) + 1)) else r["ranks"]
        points = r["points"] if any(r["points"]) else 0
        guesses = [i for i, g in enumerate(r["guesses"]) if g]
        return [r["date"], [at[i] for i in r["ids"]], ranks, points, *([guesses] if guesses else [])]

    return {"tour": tour, "places": any(p["lat"] is not None for p in people), "countries": [[c, country_name(c) or "Country unknown", NUMBERS.get(ISO3.get(c))] for c in codes],
            "players": [person(p) for p in people], "lists": [one(r) for r in lists]}
