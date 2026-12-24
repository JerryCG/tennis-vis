"""One-off: turn the old ATP profile scrape into tennisvis/pipeline/maps/men_profiles.csv.

Kept for the record. The old file m/basics/atpprofilebasics.txt was geocoded automatically; the
audit found places in the wrong country or at a country's centre. FIX corrects the ones that are
clear from the birthplace text; DROP removes coordinates that would only be a guess.
Usage: python archive/tools/make_men_profiles.py <atpprofilebasics.txt> <id map csv>
"""
import csv
import re
import sys

FIX = {  # ATP code: (birthplace, latitude, longitude)
    "N409": ("Manacor, Spain", 39.5696, 3.2096), "ME89": ("Kamianske, Ukraine", 48.5167, 34.6167),
    "G806": ("Volzhsky, Russia", 48.7833, 44.7667), "V505": ("Secunderabad, India", 17.4399, 78.4983),
    "D402": ("Severodonetsk, Ukraine", 48.9481, 38.4933), "L336": ("Nahshonim, Israel", 32.0608, 34.9517),
    "G436": ("Tunis, Tunisia", 36.8065, 10.1815), "ML73": ("Tunis, Tunisia", 36.8065, 10.1815),
    "O522": ("St. Joseph, MI, USA", 42.1098, -86.4800), "R186": ("Bagnols-sur-Cèze, France", 44.1626, 4.6200),
    "C028": ("Bagnols-sur-Cèze, France", 44.1626, 4.6200), "G108": ("Brou-sur-Chantereine, France", 48.8833, 2.6333),
    "BC68": ("Sonthofen, Germany", 47.5142, 10.2817), "M036": ("Gelsenkirchen-Buer, Germany", 51.5790, 7.0560),
    "S600": ("Innsbruck, Austria", 47.2692, 11.4041), "S328": ("Stará Boleslav, Czech Republic", 50.1977, 14.6756),
    "E003": ("Datteln, Germany", 51.6536, 7.3417), "N006": ("Ascoli Piceno, Italy", 42.8536, 13.5749),
    "L311": ("Hoengseong, South Korea", 37.4917, 127.9850), "C072": ("Bundaberg, Australia", -24.8661, 152.3489),
    "E037": ("Mönchengladbach, Germany", 51.1805, 6.4428), "B122": ("Béziers, France", 43.3442, 3.2158),
    "V933": ("Piešťany, Slovakia", 48.5918, 17.8364), "BA26": ("Valladolid, Spain", 41.6523, -4.7245),
    "Y010": ("Seocheon, South Korea", 36.0803, 126.6919), "F0F1": ("Bondoufle, France", 48.6139, 2.3792),
    "B0FV": ("Buenos Aires, Argentina", -34.6037, -58.3816), "DG65": ("Włocławek, Poland", 52.6483, 19.0677),
    # placed in another country
    "Daniel Cox": ("Lincoln, Great Britain", 53.2307, -0.5406), "Jonas Svensson": ("Gothenburg, Sweden", 57.7089, 11.9746),
    "Daniel Smethurst": ("Oldham, Great Britain", 53.5409, -2.1114), "Evan Hoyt": ("Torreón, Mexico", 25.5428, -103.4068),
    "MinKyu Song": ("Yongin, South Korea", 37.2411, 127.1776), "Robert Van't Hof": ("Lynwood, CA, USA", 33.9303, -118.2115),
    "Trevor Allan": ("Maitland, Australia", -32.7330, 151.5570), "Jose Garcia Requena": ("Almería, Spain", 36.8340, -2.4637),
    "Patrick Proisy": ("Évreux, France", 49.0241, 1.1508), "Joaquin Loyo Mayo": ("Veracruz, Mexico", 19.1738, -96.1342),
    "Bud Schultz": ("Meriden, CT, USA", 41.5382, -72.8071), "Marcos Hocevar": ("Ijuí, Brazil", -28.3878, -53.9147),
    "Kelvin Belcher": ("Gadsden, AL, USA", 34.0143, -86.0066), "Yu Hsiou Hsu": ("Changhua, Chinese Taipei", 24.0809, 120.5385),
    "Adrian Bodmer": ("Wil, Switzerland", 47.4615, 9.0455), "Gergely Madarasz": ("Baja, Hungary", 46.1818, 18.9543),
    "Yong Kyu Lim": ("Andong, South Korea", 36.5684, 128.7294), "Victor Nunez": ("Santiago, Chile", -33.4489, -70.6693),
    "Luis Ayala": ("Santiago, Chile", -33.4489, -70.6693), "Kazuma Kawachi": ("Osaka, Japan", 34.6937, 135.5023),
    "Kirill Dmitriev": ("Ufa, Russia", 54.7388, 55.9721), "Plamen Milushev": ("Sofia, Bulgaria", 42.6977, 23.3219),
    "Patricio Alvarado": ("Manta, Ecuador", -0.9677, -80.7089), "Jody Maginley": ("St. John's, Antigua and Barbuda", 17.1274, -61.8468),
    "Peter Bertran": ("Santiago, Dominican Republic", 19.4517, -70.6970),
}
DROP = {"MK26", "W373", "V201", "D868", "J032", "TE27", "Andres Vysand", "Alexandre Penaud", "Frantisek Pala", "Mike Machette",
        "Jean Baptiste Chanfreau", "Filip Duda", "David Fleming", "Sang Woo Noh", "Petar Trendafilov", "Ewan Moore",
        "Franco Ribero", "Raphael Collignon"}
ADD = {  # top-100 men the old scrape had not reached: archive id -> birthplace
    "210530": ("Irvine, CA, USA", 33.6846, -117.8265), "212588": ("Madrid, Spain", 40.4168, -3.7038),
    "102093": ("Bradenton, FL, USA", 27.4989, -82.5748), "207681": ("Mar del Plata, Argentina", -38.0055, -57.5426),
    "212021": ("Madrid, Spain", 40.4168, -3.7038), "209976": ("Split, Croatia", 43.5081, 16.4402),
    "209226": ("Asunción, Paraguay", -25.2637, -57.5759), "207182": ("Woodland Hills, CA, USA", 34.1684, -118.6059),
    "210017": ("Madrid, Spain", 40.4168, -3.7038), "200514": ("Nuremberg, Germany", 49.4521, 11.0767),
    "208859": ("Perugia, Italy", 43.1107, 12.3908), "101074": ("Lima, Peru", -12.0464, -77.0428),
    "100087": ("Sydney, Australia", -33.8688, 151.2093), "100035": ("Brașov, Romania", 45.6427, 25.5887),
    "100058": ("Sheffield, Great Britain", 53.3811, -1.4701),
}


def main(source, idmap):
    ids = {r["tml_id"]: r["sackmann_id"] for r in csv.DictReader(open(idmap, encoding="utf-8")) if r["sackmann_id"]}
    alias = {r["alias_id"]: r["canonical_id"] for r in csv.DictReader(open("tennisvis/pipeline/maps/player_alias.csv", encoding="utf-8")) if r["tour"] == "M"}
    out = {}
    for r in csv.DictReader(open(source, encoding="utf-8-sig")):
        code = re.search(r"/players/[^/]+/([^/]+)/", r["ATP Link"])[1].upper()
        pid = ids.get(code)
        if not pid:
            continue
        pid = alias.get(pid, pid)
        name = r["Player"]
        place = r["Birthplace"].replace(" - ", ", ").strip()
        lat, lon = r["Birthplace_lat"], r["Birthplace_lon"]
        fix = FIX.get(code) or FIX.get(name)
        if fix:
            place, lat, lon = fix
        elif code in DROP or name in DROP:
            lat = lon = ""
        if "Ã" in place or "Å" in place:
            place = re.sub(r"[^\x00-\x7f]+", "", place)
        hand = r["Plays"]
        out[pid] = {
            "player_id": pid, "birthplace": place, "lat": f"{float(lat):.4f}" if lat != "" else "", "lon": f"{float(lon):.4f}" if lon != "" else "",
            "backhand": "2" if "Two-Handed" in hand else "1" if "One-Handed" in hand else "", "turned_pro": r["Turned Pro"] if r["Turned Pro"].isdigit() else "",
            "height": r["Height (cm)"], "weight": r["Weight (kg)"]}
    for pid, (place, lat, lon) in ADD.items():
        row = out.setdefault(pid, dict.fromkeys(("backhand", "turned_pro", "height", "weight"), "") | {"player_id": pid})
        row.update(birthplace=place, lat=f"{lat:.4f}", lon=f"{lon:.4f}")
    with open("tennisvis/pipeline/maps/men_profiles.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["player_id", "birthplace", "lat", "lon", "backhand", "turned_pro", "height", "weight"], lineterminator="\n")
        w.writeheader()
        w.writerows(out[k] for k in sorted(out))
    print(len(out), "men;", sum(1 for r in out.values() if r["lat"]), "with coordinates")


main(*sys.argv[1:])
