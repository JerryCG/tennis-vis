"""One visual system for every chart: colours, layout defaults and small helpers.

The look is TennisVis v2's: near-black page, gold title, sky-blue links. The series
colours were checked for contrast and colour-blind separation on these surfaces;
keep their order, because the order is what keeps neighbours distinguishable.
"""

import plotly.graph_objects as go

PAGE = "#111111"
CARD = "#1a1a1a"
GRID = "#303030"
AXIS = "#474747"
INK = "#efefef"
MUTED = "#a0aaba"       # the v2 body text colour
GOLD = "#ffd700"        # brand accent: titles, selected state. Never a data series.
SKY = "#87ceeb"         # brand accent: links

SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
MAX_PLAYERS = len(SERIES)   # a ninth colour would not be distinguishable
CONTEXT = "#5b616b"         # "everyone else" behind a highlighted series

SURFACE_COLORS = {"Hard": SERIES[0], "Clay": SERIES[1], "Grass": SERIES[2], "Carpet": CONTEXT}
SEQUENTIAL = ["#0f4a96", "#1757ac", "#1b64be", "#2370cd", "#257de0", "#338ced", "#519ced", "#6aabf1", "#84b9f3"]

FONT = "Candara, 'TennisVis Sans', 'Segoe UI', system-ui, sans-serif"


def player_colors(names):
    """Colour each player by position in the user's own list, so filters never repaint them."""
    return {n: SERIES[i] for i, n in enumerate(names[:MAX_PLAYERS])}


def style(fig: go.Figure, *, title=None, x=None, y=None, height=420, legend=None, percent=None) -> go.Figure:
    """Apply the shared layout. `percent` formats that axis ("x" or "y") as a percentage."""
    if legend is None:
        legend = sum(1 for t in fig.data if t.showlegend is not False and t.name) > 1
    axis = dict(gridcolor=GRID, gridwidth=1, linecolor=AXIS, zerolinecolor=AXIS, tickcolor=AXIS,
                tickfont=dict(color=MUTED, size=12), title_font=dict(color=MUTED, size=13), automargin=True)
    fig.update_layout(
        template="none", height=height, paper_bgcolor=CARD, plot_bgcolor=CARD, colorway=SERIES,
        font=dict(family=FONT, color=INK, size=14),
        title=dict(text=title, x=0, xref="paper", xanchor="left", font=dict(size=17, color=INK)) if title else None,
        margin=dict(l=8, r=16, t=(84 if legend else 52) if title else (44 if legend else 16), b=8),
        showlegend=legend,
        legend=dict(orientation="h", x=0, xanchor="left", y=1.0, yanchor="bottom", font=dict(color=MUTED, size=13)),
        hoverlabel=dict(bgcolor="#262626", bordercolor=AXIS, font=dict(family=FONT, color=INK, size=13)),
        bargap=0.35, bargroupgap=0.08, uirevision="keep",
    )
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    if x is not None:
        fig.update_xaxes(title_text=x)
    if y is not None:
        fig.update_yaxes(title_text=y)
    if percent:
        getattr(fig, f"update_{percent}axes")(tickformat=".0%")
    fig.update_traces(marker_cornerradius=4, selector=dict(type="bar"))
    return fig


def empty(message="No matches for this selection.", height=420) -> go.Figure:
    """A chart-shaped notice, so an empty result never looks like a broken chart."""
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, x=0.5, y=0.5, xref="paper", yref="paper",
                       font=dict(color=MUTED, size=15))
    style(fig, height=height, legend=False)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig
