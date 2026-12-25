import dash
from dash import html

from tennisvis import ui

dash.register_page(__name__, title="Page not found | 果子狸のTennisVis")


def layout(**_):
    return html.Div([
        ui.heading("Page not found", "There is nothing at this address. The search above finds every player, tournament and page."),
        ui.onward(ui.mine("Grand Slam champions", "/"), ui.mine("Latest", "/latest"), ui.mine("All Players", "/players"), ui.mine("Leaderboard", "/leaderboard")),
    ], className="stack")
