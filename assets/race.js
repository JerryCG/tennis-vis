/* The ranking race: draws one month at a time in the browser, so playing it needs no server. */
window.dash_clientside = window.dash_clientside || {};
window.dash_clientside.race = {
  draw: function (at, race) {
    if (!race || !race.frames.length) return window.dash_clientside.no_update;
    const i = Math.max(0, Math.min(at ?? race.frames.length - 1, race.frames.length - 1));
    const [date, kind, rows] = race.frames[i];
    const top = Math.max(...rows.map(r => r[1]));
    const label = new Date(date + 'T12:00:00').toLocaleDateString('en-GB', { month: 'short', year: 'numeric' });
    const base = JSON.parse(JSON.stringify(race.layout));
    base.xaxis.range = [0, top * 1.2];
    base.meta = { at: i };
    base.yaxis.tickvals = rows.map((_, k) => k + 1);
    base.yaxis.ticktext = rows.map(r => race.names[r[0]] + '  ');
    base.annotations = [{ text: label, x: 1, y: 0.05, xref: 'paper', yref: 'paper', xanchor: 'right', yanchor: 'bottom', showarrow: false, font: { size: window.innerWidth < 700 ? 24 : 44, color: '#8b95a5' } }];
    if (kind) base.annotations.push({ text: 'estimated from results', x: 1, y: 0, xref: 'paper', yref: 'paper', xanchor: 'right', yanchor: 'bottom', showarrow: false, font: { size: 13, color: '#a0aaba' } });
    return {
      data: [{
        type: 'bar', orientation: 'h', x: rows.map(r => r[1]), y: rows.map((_, k) => k + 1), ids: rows.map(r => String(r[0])),
        marker: { color: rows.map(r => race.colors[r[0]] || '#5b616b'), cornerradius: 4 }, text: rows.map(r => r[1].toLocaleString('en-US')),
        textposition: 'outside', cliponaxis: false, textfont: { color: '#efefef', size: 13 }, customdata: rows.map(r => race.names[r[0]]),
        hovertemplate: '%{customdata}: <b>%{text}</b> points<extra></extra>',
      }], layout: base,
    };
  },
  tick: function (n, at, max) {
    const no = window.dash_clientside.no_update;
    const chart = document.querySelector('#race .js-plotly-plot');      // only on the race page
    const drawn = chart?.layout?.meta?.at;
    if (drawn !== undefined && at - drawn > 1 && n % 20) return no;     // a slow computer is still drawing: wait for it
    return at >= max ? no : at + 1;
  },
  toggle: function (clicks, at, max, paused) {
    const no = window.dash_clientside.no_update;
    if (!clicks) return [no, no, no];
    return paused ? [false, 'Pause', at >= max ? 0 : no] : [true, 'Play', no];
  },
  stop: function (at, max, paused) {        // at the end, the button offers to play again
    const no = window.dash_clientside.no_update;
    return !paused && at >= max ? [true, 'Play'] : [no, no];
  },
};
