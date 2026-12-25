"""Step 3: one row per event, with one name per tournament and one tier scale for both tours.

Tiers: G Grand Slam, F tour finals, M 1000 level, O Olympics, 500, 250, T other tour event,
D national teams, Q tour qualifying, C challenger / WTA 125, I ITF and futures, E exhibition or
unofficial, J junior.
"""

TIERS = {
    "G": "Grand Slam", "F": "Tour Finals", "M": "1000", "O": "Olympics", "500": "500", "250": "250",
    "T": "Other tour event", "D": "Team event", "Q": "Tour qualifying", "C": "Challenger / WTA 125",
    "I": "ITF / Futures", "E": "Exhibition", "J": "Junior",
}
TITLE_TIERS = ("G", "F", "M", "O", "500", "250", "T")
TOUR_TIERS = (*TITLE_TIERS, "D")

TEAM_NUMBERS = "('615','8888','9900','9210')"        # World Team Cup, ATP Cup, United Cup, Laver Cup

MEN_NAME = """case when raw_level='D' or raw_name ilike 'davis cup%' then 'Davis Cup'
    when tier not in ('C','I','E') and series is not null then series else regexp_replace(raw_name,' CH$','') end"""

MEN_TIER = f"""case
    when draw='Q' then 'Q' when src='itf' then 'I'
    when raw_level='D' or raw_name ilike 'davis cup%' or tid in {TEAM_NUMBERS} then 'D'
    when raw_level='C' then 'C'
    when raw_level='E' or tid='7696' or (raw_name ilike '%olympic%' and season in (1968,1984)) then 'E'
    when level='O' and raw_name not ilike '%olympic%' then 'T'
    when level is not null then level
    when season>=2026 and raw_level in ('500','M') then raw_level
    when season>=2009 then '250' else 'T' end"""

WOMEN_NAME = r"""case
    when raw_level='G' and raw_name ilike 'australian%' then 'Australian Open'
    when raw_level='G' and raw_name ilike 'us open' then 'US Open'
    when raw_level='G' then raw_name
    when raw_level='O' then 'Olympics'
    when raw_name='United Cup' then 'United Cup'
    when raw_name ilike 'wightman cup%' then 'Wightman Cup'
    when raw_level='D' then case when season<1995 then 'Federation Cup' when season<2020 then 'Fed Cup' else 'Billie Jean King Cup' end
    when raw_id in ('1972-1038','1973-1047','1974-1027') then 'WTA Finals'
    when regexp_matches(raw_name,'^(Virginia Slims Championships( [12])?|Avon Championships|WTA Tour Championships|WTA Championships|WTA Finals|Riyadh Finals|Shenzhen Finals|Guadalajara Finals|Fort Worth Finals|Cancun Finals)$')
      or (raw_level='F' and raw_name='Singapore') then 'WTA Finals'
    when raw_name='Tournament of Champions' and season between 2009 and 2014 or raw_name='Zhuhai' and season between 2015 and 2023 then 'WTA Elite Trophy'
    when src='itf' and draw='M' or src like 'legacy%' then raw_name
    when raw_name in ('Key Biscayne','Miami') and season>=1987 or raw_id='1985-W-T1-USA-06A-1985' or (raw_name='Boca Raton' and season=1986) then 'Miami'
    when raw_name='Kremlin Cup' or (raw_name='Moscow' and season>=1989) then 'Moscow'
    when raw_name='Canadian Open' and month(start)>=10 then 'Quebec City'
    when raw_id='2019-1056' then 'Tokyo Pan Pacific'
    when raw_name in ('Montreal','Toronto','Canadian Open') and season>=1980 then 'Canadian Open'
    when raw_name in ('Hilton Head','Charleston','Charleston 1') then 'Charleston'
    when raw_name in ('Berlin','German Open') and season<=2008 then 'German Open'
    when raw_name='Tokyo Pan Pacific' or (raw_name='Tokyo' and ((season between 1995 and 2007 and month(start) in (1,2))
      or (season=2008 and raw_level='T1') or (season>=2009 and raw_level in ('P','500')))) then 'Tokyo Pan Pacific'
    when raw_name='Guadalajara' and season=2022 then 'Zapopan'
    when raw_name='Guadalajara 2' and season=2022 then 'Guadalajara'
    when raw_name='Cluj Napoca' then 'Cluj-Napoca'
    when raw_name in ('s Hertogenbosch','''s-Hertogenbosch','Rosmalen') then '''s-Hertogenbosch'
    else raw_name end"""

# 1000 level: Tier I lists for 1990-2008 and the 1000 events since 2009. Those of the 1990s are from
# general knowledge: the source has no tiers for that decade.
WOMEN_1000 = """(season between 1990 and 2008 and name in ('Miami','Charleston','German Open','Rome','Canadian Open'))
    or (name='Boca Raton' and season between 1990 and 1992) or (name='Chicago' and season=1990)
    or (name='Tokyo Pan Pacific' and season between 1993 and 2008) or (name='Zurich' and season between 1993 and 2007)
    or (name='Philadelphia' and season between 1993 and 1995)
    or (name in ('Indian Wells','Moscow') and season between 1997 and 2008)
    or (name='San Diego' and season between 2004 and 2007) or (name='Doha' and season=2008)
    or (name in ('Indian Wells','Miami','Madrid','Canadian Open','Rome','Cincinnati','Beijing') and season>=2009)
    or (name='Wuhan' and season>=2014) or (name='Tokyo Pan Pacific' and season between 2009 and 2013)
    or (name='Dubai' and (season in (2009,2010,2011,2015,2017,2019,2021) or season>=2023))
    or (name='Doha' and (season in (2012,2013,2014,2016,2018,2020,2022) or season>=2024))
    or (name='Guadalajara' and season in (2022,2023))"""

WOMEN_TIER = f"""case
    when draw='Q' then 'Q'
    when raw_level='E' or (raw_level='O' and season in (1968,1984)) then 'E'
    when raw_level='G' then 'G' when name='WTA Finals' then 'F' when raw_level='O' then 'O'
    when raw_level='D' or name='United Cup' then 'D' when raw_level='J' then 'J'
    when raw_level in ('CC','35+H','50+H','10','15','20','25','35','40','50','60','75','80','100') then 'I'
    when raw_level='C' and season>=2012 or raw_name='Buenos Aires 125' then 'C' when src='itf' or raw_level='C' then 'I'
    when src like 'legacy%' or name='WTA Elite Trophy' then 'T'
    when raw_level='1000' or (raw_level in ('T1','PM') and season between 1990 and 2008) or ({WOMEN_1000}) then 'M'
    when season>=2009 and raw_name='Cleveland' and season=2025 then '250'
    when season>=2009 and (raw_level in ('P','500') or (name='Strasbourg' and season in (2024,2025))
      or raw_id in ('2021-703','2021-710','2019-1056') or (season=2017 and raw_name in ('Brisbane','Sydney','Moscow'))
      or (season=2019 and raw_name='Moscow')) then '500'
    when season>=2009 then '250' else 'T' end"""


def events(con, tour, wide, out):
    """Build the events table `out` from the match rows in `wide`."""
    con.execute(f"""create or replace temp table ev as
        select event_id, any_value(raw_id) raw_id, any_value(draw) draw, mode(src order by src) src, any_value(season) season,
          mode(raw_name order by raw_name) raw_name, mode(raw_level order by raw_level) raw_level, min(start) start, mode(surface order by surface) surface, mode(indoor order by indoor) indoor,
          max(draw_size) draw_size, count(*) matches
        from {wide} group by event_id""")
    if tour == "M":
        con.execute(f"""create or replace temp table ev2 as
            with s as (select canonical_name series, level, unnest(string_split(tids,'|')) tid, y0::int y0, y1::int y1 from men_series),
            t as (select ev.*, s.series, s.level, coalesce(tnum(ev.raw_id),'') tid from ev
              left join s on ev.src in ('main','amateur','chall') and ev.raw_level<>'C' and s.tid=tnum(ev.raw_id) and ev.season between s.y0 and s.y1),
            u as (select *, {MEN_TIER} tier from t)
            select *, replace(trim({MEN_NAME}), 'Atp Cup', 'ATP Cup') as name from u""")
    else:
        con.execute(f"""create or replace temp table ev2 as
            with t as (select *, trim({WOMEN_NAME}) as name from ev)
            select *, {WOMEN_TIER} tier from t""")
    label = """case
        when tier='G' then 'Grand Slam' when tier='O' then 'Olympics' when tier='D' then 'Team event' when tier='Q' then 'Qualifying'
        when tier='E' then 'Exhibition' when tier='J' then 'Junior'
        when tier='F' then name when tier='I' and tour='M' then 'Futures' when tier='I' then 'ITF'
        when tier='C' and tour='M' then 'Challenger' when tier='C' then 'WTA 125'
        when tier='M' and tour='M' then 'Masters 1000' when tier='M' and season<2009 then 'Tier I' when tier='M' then 'WTA 1000'
        when tier in ('500','250') then case tour when 'M' then 'ATP ' else 'WTA ' end||tier
        when raw_level='T2' then 'Tier II' when raw_level='T3' then 'Tier III' when raw_level='T4' then 'Tier IV'
        when raw_level='T5' then 'Tier V' else 'Tour' end"""
    con.execute(f"""create or replace table {out} as
        select event_id, tour, season, name, raw_name full_name, tier, {label} as label, surface, indoor, start, draw_size, matches,
          tier in {TITLE_TIERS} and src<>'legacy-gap' counts, src
        from (select *, '{tour}' tour from ev2)""")
