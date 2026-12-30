"""One visual system for the whole site: colours for both sessions, chart defaults and small helpers.

Day session and night session are two sets of the same tokens. Python always draws in night colours.
In the browser, assets/10-core.js swaps every night colour for its day partner, so switching needs no
server. For that to work each night value must be unique, and charts must take colours from here.

The series colours are those of the site's original Flourish charts, reordered so that neighbours stay
distinguishable with colour-blind eyes. The day set has the same hues, deep enough for white.
"""

import json
import textwrap

import plotly.graph_objects as go

#            night      day
TOKENS = {      # the dark hall before a night match, and the same hall with the morning sun
    "page": ("#0b0a08", "#f5efe2"),
    "stage": ("#1a160f", "#fdf9ef"),        # the pool of light under the network
    "card": ("#13110d", "#fffdf8"),
    "raised": ("#1f1c15", "#f3ebda"),
    "line": ("#2f2a1f", "#e8dec8"),         # hairlines inside a card
    "edge": ("#776a4b", "#95835d"),         # borders of controls, axes
    "ink": ("#f6f0e2", "#211a0e"),
    "muted": ("#b5aa93", "#665a43"),
    "gold": ("#dcb95e", "#8a6410"),         # the brand, small headings and the main button
    "on-gold": ("#1a1509", "#fffaef"),      # text on it
    "link": ("#e5cc8f", "#7a5807"),
    "accent": ("#f4dc9b", "#6b4a00"),       # the text of what is selected, and the focus
    "picked": ("#3a3019", "#f1e2ba"),       # its background
    "context": ("#6e6858", "#b0a68f"),      # "everyone else" behind a highlighted series
    "won": ("#7fd68c", "#1b7a37"),
    "lost": ("#ff9c91", "#b3271e"),
}
CARD, RAISED, GRID, AXIS, INK, MUTED, CONTEXT = (TOKENS[k][0] for k in ("card", "raised", "line", "edge", "ink", "muted", "context"))

SERIES_PAIRS = [("#66c5cc", "#00897f"), ("#f89c74", "#d4500f"), ("#dcb0f2", "#9b4fd0"), ("#f6cf71", "#c08a00"),
                ("#fe88b1", "#d6246e"), ("#c9db74", "#7a8a00"), ("#9eb9f3", "#2f66d8"), ("#87c55f", "#3f8a1f")]
SERIES = [n for n, _ in SERIES_PAIRS]
TEAL, ORANGE = SERIES[:2]
MAX_PLAYERS = len(SERIES)   # a ninth colour would not be distinguishable

SLAM_PAIRS = {"Australian Open": ("#1e8fd5", "#1583c7"), "Roland Garros": ("#d0622b", "#b9501d"), "Wimbledon": ("#84b118", "#5f8408"), "US Open": ("#5a86bd", "#2c5488")}

# little to much: near the card colour first
SEQUENTIAL_PAIRS = [("#263a3f", "#e4f3f3"), ("#2b4b51", "#cbe8e8"), ("#315d64", "#aedadb"), ("#387078", "#8dcacb"), ("#41848c", "#67b7b8"),
                    ("#4c99a1", "#3fa2a3"), ("#58aeb6", "#1b8b8b"), ("#74cfd6", "#00706f"), ("#a4e6ea", "#00524f")]

FONT = "'Source Sans 3', 'Segoe UI', system-ui, sans-serif"


def pairs():
    """Every night colour with its day partner."""
    return [*TOKENS.values(), *SERIES_PAIRS, *SLAM_PAIRS.values(), *SEQUENTIAL_PAIRS]


def head():
    """The tokens for the page: CSS variables, and the table the browser uses to recolour charts."""
    def block(i):
        out = "".join(f"--{k}:{v[i]};" for k, v in TOKENS.items())
        out += "".join(f"--s{n}:{v[i]};" for n, v in enumerate(SERIES_PAIRS, 1))
        out += "".join(f"--q{n}:{v[i]};" for n, v in enumerate(SEQUENTIAL_PAIRS, 1))
        return out + "".join(f"--slam-{k}:{v[i]};" for k, v in zip(("ao", "rg", "wc", "us"), SLAM_PAIRS.values(), strict=True))
    return (f"<meta name='theme-color' content='{TOKENS['page'][0]}'>"      # the status bar above the installed app. TV.setSession keeps it right
            f"<style>:root{{{block(0)}}}html[data-theme=day]{{{block(1)}}}</style>"
            f"<script>window.TV_DAY={json.dumps(dict(pairs()), separators=(',', ':'))};if(document.documentElement.dataset.theme=='day')document.querySelector('meta[name=theme-color]').content='{TOKENS['page'][1]}'</script>")


def fade(color, alpha):
    """A see-through version of a token. The browser recolours these too."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha:g})"


def player_colors(names):
    """Colour each player by position in the user's own list, so filters never repaint them."""
    return {n: SERIES[i] for i, n in enumerate(names[:MAX_PLAYERS])}


def style(fig: go.Figure, *, x=None, height=420, legend=None) -> go.Figure:
    """Apply the shared layout."""
    if legend is None:
        legend = sum(1 for t in fig.data if t.showlegend is not False and t.name) > 1
    axis = dict(gridcolor=GRID, gridwidth=1, linecolor=AXIS, zerolinecolor=AXIS, tickcolor=AXIS,
                tickfont=dict(color=MUTED, size=14), title_font=dict(color=MUTED, size=14), automargin=True)
    fig.update_layout(
        template="none", height=height, paper_bgcolor=CARD, plot_bgcolor=CARD, colorway=SERIES,
        font=dict(family=FONT, color=INK, size=15),
        margin=dict(l=8, r=16, t=44 if legend else 16, b=8),
        showlegend=legend,
        legend=dict(orientation="h", x=0, xanchor="left", y=1.0, yanchor="bottom", traceorder="normal", font=dict(color=INK, size=14)),
        hoverlabel=dict(bgcolor=RAISED, bordercolor=AXIS, font=dict(family=FONT, color=INK, size=14)),
        bargap=0.3, bargroupgap=0.06, transition=dict(duration=450, easing="cubic-in-out", ordering="traces first"),
    )
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    if x is not None:
        fig.update_xaxes(title_text=x)
    fig.update_traces(marker_cornerradius=4, selector=dict(type="bar"))
    return fig


def empty(message="No matches for this selection.", height=420) -> go.Figure:
    """A chart-shaped notice, so an empty result never looks like a broken chart. Plotly does not wrap text, so short lines keep it inside a phone."""
    fig = go.Figure()
    fig.add_annotation(text="<br>".join(textwrap.wrap(message, 38)), showarrow=False, x=0.5, y=0.5, xref="paper", yref="paper",
                       font=dict(color=MUTED, size=15))
    style(fig, height=height, legend=False)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig
