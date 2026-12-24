"""Small building blocks shared by every page."""

from dash import dcc, html

GRAPH_CONFIG = {"displaylogo": False, "responsive": True,
                "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"]}


def graph(id=None, figure=None, **kw):
    extra = {"id": id} if id else {}
    return dcc.Graph(figure=figure or {}, config=GRAPH_CONFIG, **extra, **kw)


def field(label, control, size=""):
    """A labelled control. The label is real text, so the control still makes sense when a value is set."""
    target = getattr(control, "id", None)
    head = html.Label(label, htmlFor=target) if isinstance(target, str) else html.Div(label, className="label")
    return html.Div([head, control], className=f"field {size}".strip())


def filters(*controls):
    return html.Div(controls, className="filters", role="group")


def card(*children, wide=False):
    return html.Section(children, className="card wide" if wide else "card")


def tile(label, value, sub=None):
    parts = [html.Div(label, className="label"), html.Div(value, className="value")]
    if sub:
        parts.append(html.Div(sub, className="sub"))
    return html.Div(parts, className="tile")


def table(columns, rows, numeric=()):
    """Plain HTML table. columns: {key: heading}; rows: list of dicts."""
    def cls(k):
        return "num" if k in numeric else None
    head = html.Thead(html.Tr([html.Th(h, className=cls(k), scope="col") for k, h in columns.items()]))
    body = html.Tbody([html.Tr([html.Td("" if r.get(k) is None else r[k], className=cls(k)) for k in columns])
                       for r in rows])
    return html.Div(html.Table([head, body], className="data"), className="scroll")


def table_view(columns, rows, numeric=(), label="Show the numbers"):
    """The accessible twin of a chart: same data, as a table, folded away by default."""
    return html.Details([html.Summary(label), table(columns, rows, numeric)], className="table-view")
