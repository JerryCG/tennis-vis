"""Make every picture of the logo from its three drawings: assets/logo.svg (the bar on top), assets/logo-tab.svg (simpler, for
the tabs of a browser) and assets/icons/app.svg (a full square, for the app on a phone: phones cut a circle out of it).

Usage, with Microsoft Edge on this computer: uv run --no-project --with playwright python tools/make_icons.py
"""

import base64
import struct
from pathlib import Path

from playwright.sync_api import sync_playwright

ASSETS = Path(__file__).resolve().parents[1] / "assets"
LOGO, TAB, APP = (ASSETS / name for name in ("logo.svg", "logo-tab.svg", "icons/app.svg"))


def inside(path, kind):
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def font(name, file):
    return f"@font-face{{font-family:{name};src:url({inside(ASSETS / 'fonts' / file, 'font/woff2')})}}"


# what a chat shows beside a link to the site: the bar on top, large, in the night session
CARD = f"""<style>{font("Title", "cormorant-garamond-latin-600-normal.woff2")}{font("Own", "guozili-noto-serif-sc-600.woff2")}{font("Text", "source-sans.woff2")}
body {{ margin: 0; width: 1200px; height: 630px; display: flex; align-items: center; justify-content: center; gap: 56px; color: #dcb95e;
  background: radial-gradient(900px 520px at 24% -10%, #2c2415, transparent), radial-gradient(800px 500px at 100% 110%, #1d180f, transparent), #0b0a08; }}
img {{ width: 340px; height: 340px; }}
b {{ display: block; font-weight: 600; color: transparent; background: linear-gradient(100deg, #f4dc9b, #dcb95e 55%, #f4dc9b); background-clip: text; }}
.own {{ font: 600 66px/1.2 Own; }} .name {{ font: 600 150px/.95 Title; padding-bottom: 18px; }} span {{ font: 33px/1 Text; letter-spacing: .145em; }}
</style><img src="{inside(LOGO, 'image/svg+xml')}"><div><b class="own">果子狸の</b><b class="name">TennisVis</b><span>A TENNIS DATA HUB</span></div>"""


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")

        def picture(html, width, height=None):
            page = browser.new_page(viewport={"width": width, "height": height or width})
            page.set_content(html)
            page.evaluate("document.fonts.ready")
            data = page.screenshot(omit_background=True)
            page.close()
            return data

        def square(path, size, corner=0):
            return picture(f"<style>body{{margin:0}}img{{display:block;width:{size}px;height:{size}px;border-radius:{corner}%}}</style><img src='{inside(path, 'image/svg+xml')}'>", size)

        for size in (192, 512):
            (ASSETS / f"icons/any-{size}.png").write_bytes(square(APP, size, corner=22))
            (ASSETS / f"icons/maskable-{size}.png").write_bytes(square(APP, size))
        (ASSETS / "icons/apple.png").write_bytes(square(APP, 180))
        (ASSETS / "app.png").write_bytes(picture(CARD, 1200, 630))
        tabs = {size: square(TAB, size) for size in (16, 32, 48)}
        browser.close()
    head, start = struct.pack("<3H", 0, 1, len(tabs)), 6 + 16 * len(tabs)
    for size, data in tabs.items():
        head += struct.pack("<4B2H2I", size, size, 0, 0, 1, 32, len(data), start)
        start += len(data)
    (ASSETS / "favicon.ico").write_bytes(head + b"".join(tabs.values()))


if __name__ == "__main__":
    main()
