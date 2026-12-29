"""Facts that must hold before new data goes live. Each failed check is one plain sentence."""

import datetime as dt

# Slam singles titles that can no longer change (retired players).
SLAMS = {
    "M104745": ("Rafael Nadal", 22), "M103819": ("Roger Federer", 20), "M101948": ("Pete Sampras", 14), "M100029": ("Rod Laver", 11),
    "M100437": ("Bjorn Borg", 11), "W200144": ("Margaret Court", 24), "W200414": ("Steffi Graf", 22),
    "W200259": ("Chris Evert", 18),
}
CAREER = {"M103819": (1251, 275, 103), "M104745": (1080, 228, 92)}       # tour wins, losses, titles


def problems(store, base_matches=None, fresh_days=None):
    """Return a list of sentences; an empty list means the data is fit to serve."""
    out = []
    one = lambda q, *p: next(iter(store.rows(q, p)[0].values()))        # noqa: E731

    for pid, (name, n) in SLAMS.items():
        got = one("select count(*) n from events where tier='G' and counts and champion_id=?", pid)
        if got != n:
            out.append(f"{name} has {got} Slam titles, expected {n}.")
    for pid, (w, lo, t) in CAREER.items():
        r = store.rows("select wins, losses, titles, name from players where player_id=?", [pid])[0]
        if (r["wins"], r["losses"], r["titles"]) != (w, lo, t):
            out.append(f"{r['name']} is {r['wins']}-{r['losses']} with {r['titles']} titles, expected {w}-{lo} with {t}.")

    kinds = store.rows("select typeof(any_value(a.start)) a, typeof(any_value(a.played)) b, typeof(any_value(e.indoor)) c from apps a join events e using(event_id) where a.season=2025")[0]
    if tuple(kinds.values()) != ("DATE", "DATE", "VARCHAR"):
        out.append(f"Dates or text are stored with the wrong type: {kinds}.")

    n = one("select count(*) n from events where tier='G' and champion_id is null and start<current_date-21 and matches>100")
    if n:
        out.append(f"{n} finished Slams have no champion.")
    bad = store.rows("""select name, season from events where tier in ('G','M','F') and season>=1990 and tour='M' and start<current_date-21
        group by all having count(*)>1""")
    if bad:
        out.append(f"Listed twice in one season: {bad[:3]}.")

    r = store.rows("""select count(*) filter(won) w, count(*) filter(not won) l, count(*) filter(player_id is null or opp_id is null or event_id is null) holes
        from apps where season>=2025""")[0]
    if r["w"] != r["l"] or r["holes"]:
        out.append(f"Match rows are unbalanced: {r}.")
    n = one("""select count(*) n from (select event_id, player_id from apps where not won and season>=2025 and tier in ('G','M','500','250')
        and round not in ('RR','BR') group by all having count(*)>1)""")
    if n:
        out.append(f"{n} players lose twice in one knockout draw.")
    n = one("""select count(*) n from (select a.player_id, a.start from apps a where season>=2025 and tier in ('G','M','500','250')
        group by all having count(distinct event_id)>1)""")
    if n:
        out.append(f"{n} players are in two tour draws that start on the same day.")
    n = one("select count(*) n from apps where season>=2025 and player_id not in (select player_id from players)")
    if n:
        out.append(f"{n} match rows have a player without a profile.")
    n = one("select count(*) n from (select date, rank from estimates group by all having count(*)>1 union all select date, 0 from estimates group by date, player_id having count(*)>1)")
    if n:
        out.append(f"{n} repeated places in the estimated rankings.")

    odd = store.rows("""select tour, date from top where date>date '2026-06-08' group by all
        having count(*) not between 95 and 105 or min(rank)<>1 or count(distinct player_id)<>count(*) or dayofweek(date)<>1""")
    if odd:
        out.append(f"Official lists that are not a Top 100: {odd[:3]}.")
    n = one("select count(*) n from (select distinct date from estimates) e join (select distinct date from top where tour='M') t using(date)")
    if n:
        out.append(f"{n} weeks have an estimated list beside the official one.")

    if base_matches:
        now = one("select count(*) n from apps where won")
        if now < base_matches * 0.999:
            out.append(f"Only {now:,} matches, fewer than the {base_matches:,} in the base.")
    if fresh_days:
        last = one("select max(greatest(coalesce(played,start),start)) d from apps where season>=2025 and tier in ('G','F','M','O','500','250','D','C')")
        if (dt.date.today() - last).days > fresh_days:
            out.append(f"The newest result is from {last}, more than {fresh_days} days ago.")
    return out
