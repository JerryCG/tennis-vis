"""Data for the moving charts that pages fill directly (the larger ones load from tennisvis/feeds.py)."""

# Titles have the same names and colours everywhere: tier -> (name, series colour). All other titles are slot 1.
LEVELS = {"G": ("Grand Slams", 2), "M": ("1000 events", 3), "F": ("Tour Finals", 4), "O": ("Olympics", 5)}


def bars(rows, value="value", *, slot=1, digits=0, unit="", parts=None, text=None, tip=None, step=38, top=None, empty=None,
         base=None, note=None, numbered=False, plain=False, show=None):
    """Ranked bars for ui.live("bars", data=...).

    rows: dicts with player_id (or id), name and ioc (or none), best first. slot: series colour, 1 to 8.
    parts: {column: (label, slot)} for bars made of pieces: the tooltip then lists the pieces, unless `tip` says something else.
    text(row): the number at the end of the bar. note(row): a few words after the bar. tip(row) -> [[label, value], ...], a third item is a colour.
    top: the number a full-width bar stands for, such as 100 for percentages. base: the number where bars start, if not 0 (say so on the page).
    numbered: places in front of the names, equal values share one. plain: 2907, not 2,907.
    show: how many rows to show. Those level with the last one are shown too, or counted below the bars if they are many."""
    out, place, more = [], 0, None
    if show and len(rows) > show:
        least = rows[show - 1][value]
        level = sum(r[value] >= least for r in rows)
        keep = level if level <= 1.5 * show else show
        rows, more = rows[:keep], f"{level - keep} more players also have {least:,}." if level > keep else None
    for i, r in enumerate(rows, 1):
        pid = r.get("player_id")
        b = {"id": pid or str(r.get("id") or r["name"]), "name": r["name"], "value": round(float(r[value]), 3)}
        if pid:
            b["href"] = f"/player/{pid}"
        if "ioc" in r:
            b["ioc"] = r["ioc"]
        if parts:
            b["parts"] = [r[k] or 0 for k in parts]
        if numbered:
            place = place if out and out[-1]["value"] == b["value"] else i
            b["place"] = place
        for k, f in (("text", text), ("tip", tip), ("note", note)):
            if f:
                b[k] = f(r)
        out.append(b)
    return {k: v for k, v in {"rows": out, "slot": slot, "digits": digits, "unit": unit, "step": step, "max": top, "empty": empty, "more": more,
                              "base": base, "plain": plain or None,
                              "keys": [{"name": n, "slot": s} for n, s in parts.values()] if parts else None}.items() if v is not None}
