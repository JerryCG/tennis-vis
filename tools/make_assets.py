"""Copy the few open-source files the site needs out of their npm packages into assets/.

Packages (unpacked side by side in one folder): d3 7.9.2 (ISC), world-atlas 2.0.2 (ISC, Natural Earth
is public domain), circle-flags 2.8.3 (MIT), @fontsource-variable/archivo 5.3.1,
@fontsource-variable/source-sans-3 5.3.2 and @fontsource/cormorant-garamond (OFL 1.1).
The font of the four characters in the site's name, assets/fonts/guozili-noto-serif-sc-600.woff2, is not
made here and stays as it is. It was cut by hand, see NAME_FONT below. The logos in assets/slams are not made here either.
Usage: python tools/make_assets.py <folder with the unpacked packages>
"""

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tennisvis.countries import ISO3, NAMES

ASSETS = ROOT / "assets"
# ISO 3166 alpha-3 to alpha-2, where it is not simply the first two letters.
ALPHA2 = dict(x.split(":") for x in """
AFG:af ALB:al DZA:dz AND:ad AGO:ao ATG:ag ARG:ar ARM:am ABW:aw ASM:as AUS:au AUT:at AZE:az BHS:bs BGD:bd BRB:bb BDI:bi BEL:be BEN:bj BMU:bm BTN:bt BIH:ba BLZ:bz
BLR:by BOL:bo BWA:bw BRA:br BHR:bh BRN:bn BGR:bg BFA:bf KHM:kh CAN:ca CYM:ky COG:cg CHL:cl CHN:cn CIV:ci CMR:cm COD:cd COL:co CPV:cv CRI:cr HRV:hr CUB:cu CUW:cw CYP:cy
CZE:cz DNK:dk DJI:dj DOM:do ECU:ec EGY:eg SLV:sv ESP:es EST:ee ETH:et FJI:fj FIN:fi FRA:fr GAB:ga GBR:gb GEO:ge DEU:de GHA:gh GRC:gr GRD:gd GTM:gt GLP:gp GUM:gu HTI:ht
HKG:hk HND:hn HUN:hu IDN:id IND:in IRN:ir IRL:ie IRQ:iq ISL:is ISR:il VIR:vi ITA:it JAM:jm JOR:jo JPN:jp KAZ:kz KEN:ke KGZ:kg KOR:kr XKX:xk SAU:sa KWT:kw LVA:lv LBY:ly
LSO:ls LBN:lb LIE:li LTU:lt LUX:lu MDG:mg MAR:ma MYS:my MDA:md MDV:mv MEX:mx MNG:mn MKD:mk MLI:ml MLT:mt MNE:me MCO:mc MOZ:mz MUS:mu MTQ:mq MMR:mm NAM:na NIC:ni NLD:nl
NPL:np NGA:ng NER:ne MNP:mp NOR:no NZL:nz OMN:om PAK:pk PAN:pa PRY:py PER:pe PHL:ph PNG:pg PYF:pf POL:pl PRT:pt PRK:kp PRI:pr QAT:qa REU:re ROU:ro ZAF:za RUS:ru RWA:rw
WSM:ws SEN:sn SYC:sc SGP:sg KNA:kn SVN:si SMR:sm SLB:sb SRB:rs LKA:lk SDN:sd CHE:ch SUR:sr SVK:sk SWE:se SWZ:sz SYR:sy TZA:tz TON:to THA:th TJK:tj TKM:tm TGO:tg TTO:tt
TUN:tn TUR:tr ARE:ae UGA:ug UKR:ua URY:uy USA:us UZB:uz VEN:ve VNM:vn VCT:vc YEM:ye ZMB:zm ZWE:zw CAF:cf COK:ck ERI:er GUY:gy LAO:la LCA:lc MAC:mo MHL:mh MRT:mr NCL:nc PSE:ps SLE:sl VUT:vu""".split())      # noqa: SIM905
OLD = {"TCH": "cz", "YUG": "yu", "URS": "su", "FRG": "de", "GDR": "de", "SCG": "yu", "AHO": "an", "HAW": "us-hi"}     # states that no longer exist
LETTERS = {"TPE", "ROC"}       # competed under a sports flag that the set does not include: show the code
BALL = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><circle cx="256" cy="256" r="256" fill="#93a0aa"/>'
        '<path d="M92 56a270 270 0 0 1 0 400M420 56a270 270 0 0 0 0 400" fill="none" stroke="#f3f4f1" stroke-width="30"/></svg>')       # country not known


# To make it again: pyftsubset NotoSerifSC-VF.ttf --text=果子狸の, then fonttools varLib.instancer with wght=600, saved as woff2.
NAME_FONT = """==== Noto Serif SC 2.02, only the four characters 果子狸の of the site's name ====

© 2017-2023 Adobe (http://www.adobe.com/). Noto is a trademark of Google Inc.
This Font Software is licensed under the SIL Open Font License, Version 1.1. The text of the licence stands above, with the other fonts.
assets/fonts/guozili-noto-serif-sc-600.woff2 was cut from NotoSerifSC-VF.ttf at weight 600 with fontTools (subset, then instancer)."""
SLAM_LOGOS = """==== The logos of the four Grand Slam tournaments (assets/slams) ====

These logos are not open source, and the licences in this repository do not cover them. The names and logos are
trademarks of the tournaments and their organisers: Tennis Australia (Australian Open), the Fédération Française
de Tennis (Roland-Garros), the All England Lawn Tennis Club (Wimbledon) and the United States Tennis Association
(US Open). The site shows them only to say which tournament is meant. It is not connected with the tournaments
or endorsed by them."""


def disc(code):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><circle cx="256" cy="256" r="256" fill="#e8ecef"/>'
            f'<text x="256" y="312" text-anchor="middle" font-family="sans-serif" font-weight="700" font-size="170" fill="#33414c">{code}</text></svg>')


def flags(src):
    out, missing = ASSETS / "flags", []
    out.mkdir(exist_ok=True)
    for ioc in NAMES:       # every code the site can show gets a file, so no picture is ever missing
        code = OLD.get(ioc) or ALPHA2.get(ISO3.get(ioc))
        file = src / "circle-flags" / "flags" / f"{code}.svg"
        if ioc in LETTERS or not file.exists():
            missing.append(ioc)
            (out / f"{ioc}.svg").write_text(disc(ioc), encoding="utf-8", newline="\n")
            continue
        text = file.read_text(encoding="utf-8")
        assert text.startswith("<svg") and not re.search(r"<script|\bon\w+=|href=[\"']http", text), file
        (out / f"{ioc}.svg").write_text(text, encoding="utf-8", newline="\n")
    (out / "none.svg").write_text(BALL, encoding="utf-8", newline="\n")
    print(len(list(out.glob("*.svg"))), "flags; letters instead of a flag:", missing)


def world(src):
    """Country shapes for the map: Antarctica left out, names replaced by ISO codes the site can match."""
    topo = json.loads((src / "world-atlas" / "countries-50m.json").read_text(encoding="utf-8"))
    shapes = [g for g in topo["objects"]["countries"]["geometries"] if g["properties"]["name"] != "Antarctica"]
    used = set()

    def walk(x):
        for i in x:
            walk(i) if isinstance(i, list) else used.add(i if i >= 0 else ~i)
    for g in shapes:
        walk(g["arcs"])
    order = {old: new for new, old in enumerate(sorted(used))}

    def renumber(x):
        return [renumber(i) if isinstance(i, list) else (order[i] if i >= 0 else ~order[~i]) for i in x]
    out = {"type": "Topology", "transform": topo["transform"], "arcs": [topo["arcs"][i] for i in sorted(used)], "objects": {"countries": {
        "type": "GeometryCollection", "geometries": [{"type": g["type"], "id": g.get("id"), "properties": g["properties"], "arcs": renumber(g["arcs"])} for g in shapes]}}}
    (ASSETS / "geo").mkdir(exist_ok=True)
    f = ASSETS / "geo" / "world.json"
    f.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8", newline="\n")
    print("map:", len(shapes), "countries,", f.stat().st_size // 1024, "KB")


def main(src):
    src = Path(src)
    flags(src)
    world(src)
    shutil.copy(src / "d3" / "dist" / "d3.min.js", ASSETS / "00-d3.min.js")
    (ASSETS / "fonts").mkdir(exist_ok=True)
    for a, b in (("archivo/files/archivo-latin-standard-normal", "archivo"), ("archivo/files/archivo-latin-ext-standard-normal", "archivo-ext"),
                 ("source-sans-3/files/source-sans-3-latin-wght-normal", "source-sans"), ("source-sans-3/files/source-sans-3-latin-ext-wght-normal", "source-sans-ext"),
                 ("source-sans-3/files/source-sans-3-latin-wght-italic", "source-sans-italic")):
        shutil.copy(src / f"{a}.woff2", ASSETS / "fonts" / f"{b}.woff2")
    for name in (f"cormorant-garamond-{letters}-{weight}-normal.woff2" for letters in ("latin", "latin-ext") for weight in (500, 600, 700)):
        shutil.copy(src / "cormorant-garamond" / "files" / name, ASSETS / "fonts" / name)
    licences = []
    for name, file in (("D3 7.9.2", "d3/LICENSE"), ("world-atlas 2.0.2 (map data: Natural Earth, public domain)", "world-atlas/LICENSE"), ("circle-flags 2.8.3", "circle-flags/LICENSE.md"),
                       ("Archivo", "archivo/LICENSE"), ("Cormorant Garamond", "cormorant-garamond/LICENSE"), ("Source Sans 3", "source-sans-3/LICENSE")):
        licences.append(f"==== {name} ====\n\n" + (src / file).read_text(encoding="utf-8").strip())
    (ASSETS / "LICENCES.txt").write_text("\n\n\n".join([*licences, NAME_FONT, SLAM_LOGOS]) + "\n", encoding="utf-8", newline="\n")
    print(sum(f.stat().st_size for d in ("flags", "fonts", "geo") for f in (ASSETS / d).iterdir()) // 1024 + (ASSETS / "00-d3.min.js").stat().st_size // 1024, "KB in assets")


if __name__ == "__main__":
    main(sys.argv[1])
