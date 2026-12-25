import dash
from dash import dcc, html

from tennisvis import ui

dash.register_page(__name__, title="Page not found | TennisVis")


def layout(**_):
    return html.Div([
        ui.heading("Page not found", "There is nothing at this address. The search above finds every player, tournament and page."),
        ui.onward(dcc.Link("Grand Slam champions", href="/"), dcc.Link("Latest", href="/latest"), dcc.Link("All Players", href="/players"), dcc.Link("Leaderboard", href="/leaderboard")),
    ], className="stack")
