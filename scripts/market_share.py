"""Who sells luxury homes here: $1.5M+ closed sales by ZIP, with Compass's share, for the "luxury realtor in
[area]" pages and the /best-luxury-realtor/ hub. Also the area's live IDX map and luxury listing feed.

Data: _data/market/zip/<county>.json, written by scripts/zip_table.py from Jason's Realtracs closed-sales exports
(last 12 months, $1.5M and up). When the export includes the listing-office and buyer-office columns, zip_table.py
adds Compass counts to every ZIP (compass_any: sales where a Compass network office, meaning Compass, Parks or
Pilkerton for this window, represented the listing side, the buying side or both). The tables then gain a "Compass network share" column and the pages lead with that share.
Until then they show sales and median price by ZIP only. Nothing here is estimated: a column with no data is left
out rather than filled.

Used by build_realtor_pages.py while MARKET_TABLES is on there (the switch that replaced Jason's personal
closed-sales tables on the area pages; his full record stays on /past-sales/).
"""
import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP_DIR = os.path.join(ROOT, '_data', 'market', 'zip')
E = html.escape

# Which ZIP rows each page shows. None = every ZIP in that county (plus its county total).
AREA_ZIPS = {
    'nashville': [('davidson', None)],
    'east-nashville': [('davidson', '37206'), ('davidson', '37216')],
    '12-south': [('davidson', '37204')],
    'green-hills': [('davidson', '37215')],
    'brentwood': [('williamson', '37027'), ('davidson', '37027')],
    'franklin': [('williamson', '37064'), ('williamson', '37067'), ('williamson', '37069')],
    'thompsons-station': [('williamson', '37179')],
    'hub': [('davidson', None), ('williamson', None)],
}
# The IDX area (assets/js/idx-config.js) whose map and listing carousels each page shows.
IDX_AREA = {'nashville': 'nashville', 'east-nashville': 'east-nashville', '12-south': '12-south',
            'green-hills': 'green-hills', 'brentwood': 'brentwood', 'franklin': 'franklin'}
COUNTY_NAME = {'davidson': 'Davidson', 'williamson': 'Williamson'}

_cache = {}


def county(c):
    if c not in _cache:
        with open(os.path.join(ZIP_DIR, f'{c}.json'), encoding='utf-8') as f:
            _cache[c] = json.load(f)
    return _cache[c]


def money(v):
    return f'${v:,.0f}'


def short_money(v):
    return f'${v / 1e6:.2f}M'.replace('.00M', 'M') if v >= 1e6 else f'${v / 1e3:,.0f}K'


def floor_label():
    return f"${county('davidson')['price_floor'] / 1e6:g}M+"


def has_compass(area):
    """True when every county the area draws on carries Compass network counts (its export had office names)."""
    return all('compass_any' in county(c)['all'] for c in {c for c, _ in AREA_ZIPS[area]})


def share(r):
    return r['compass_any'] / r['closed'] if r.get('closed') and 'compass_any' in r else None


def pct(x):
    return f'{x * 100:.0f}%'


def rows_for(area):
    """[(county key, row dict)] for the area's ZIPs, largest first; county-wide areas list every published ZIP."""
    out = []
    for c, z in AREA_ZIPS[area]:
        d = county(c)
        if z is None:
            out += [(c, r) for r in d['zips']]
        else:
            r = next((r for r in d['zips'] if r['zip'] == z), None)
            if r:
                out.append((c, r))
    return sorted(out, key=lambda t: -t[1]['closed'])


def totals(area):
    """Sales count, Compass count (or None) and the median to quote for the whole area."""
    parts = AREA_ZIPS[area]
    if all(z is None for _, z in parts):
        alls = [county(c)['all'] for c, _ in parts]
    else:
        alls = [r for _, r in rows_for(area)]
    n = sum(a['closed'] for a in alls)
    comp = sum(a['compass_any'] for a in alls) if all('compass_any' in a for a in alls) else None
    n3 = sum(a.get('closed_3m_plus', 0) for a in alls)
    median = alls[0]['median_price'] if len(alls) == 1 else None
    return dict(n=n, compass=comp, n3=n3, median=median)


def window(area='hub'):
    """(first, last) closing date of the sales behind the area's numbers."""
    ds = [county(c) for c in {c for c, _ in AREA_ZIPS[area]}]
    return min(d['window_start'] for d in ds), max(d['window_end'] for d in ds)


def fmt_day(iso):
    y, m, d = iso.split('-')
    months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
    return f'{months[int(m) - 1]} {int(d)}, {y}'


def headline(area, name):
    """One factual sentence for the hero, the lede and the first FAQ answer."""
    t = totals(area)
    s, e = window(area)
    base = f'{t["n"]:,} homes sold for {floor_label()} in {name} in the 12 months to {fmt_day(e)}'
    if t['compass'] is not None:
        return f'{base}, and the Compass network (Compass, Parks and Pilkerton) represented a buyer or seller in {t["compass"]:,} of them ({pct(t["compass"] / t["n"])}).'
    return base + '.'


def stats(area, name):
    """Four tiles for the stats strip under the hero."""
    t = totals(area)
    _, e = window(area)
    tiles = [(f'{t["n"]:,}', f'{floor_label()} sales in {name}', f'12 months to {fmt_day(e)}')]
    if t['compass'] is not None:
        tiles.append((pct(t['compass'] / t['n']), 'Compass network share', 'Compass, Parks, Pilkerton; either side'))
    if t['median']:
        tiles.append((short_money(t['median']), f'Median {floor_label()} sale', 'Realtracs MLS'))
    tiles.append((f'{t["n3"]:,}', '$3M+ sales', 'Same 12 months'))
    tiles.append(('600+', 'Buyers on the weekly List', 'Nashville Luxury List, every Friday'))
    return tiles[:4]


def table(area, name, table_fn):
    """The ZIP table, via nll_layout.table (passed in to avoid a circular import)."""
    comp = has_compass(area)
    multi_county = len({c for c, _ in AREA_ZIPS[area]}) > 1
    head = ['ZIP', 'Area', f'{floor_label()} sales', 'Median price', '$3M+ sales'] + (['Compass network share'] if comp else [])
    rows = []
    for c, r in rows_for(area):
        label = E(r['area']) + (f' <small>({COUNTY_NAME[c]} Co.)</small>' if multi_county and area != 'hub' else '')
        if area == 'hub':
            label += f' <small>({COUNTY_NAME[c]} Co.)</small>'
        row = [f'<b>{r["zip"]}</b>', label, f'{r["closed"]:,}', money(r['median_price']), f'{r["closed_3m_plus"]:,}']
        if comp:
            row.append(pct(share(r)) if share(r) is not None else '&ndash;')
        rows.append(row)
    if len(rows) > 1:
        t = totals(area)
        row = ['', f'<b>All of {E(name)}</b>' + (' <small>(ZIPs with fewer than 5 sales included)</small>' if any(z is None for _, z in AREA_ZIPS[area]) else ''),
               f'<b>{t["n"]:,}</b>', money(t['median']) if t['median'] else '&ndash;', f'{t["n3"]:,}']
        if comp:
            row.append(f'<b>{pct(t["compass"] / t["n"])}</b>' if t['compass'] is not None else '&ndash;')
        rows.append(row)
    return table_fn(head, rows, caption=f'{floor_label()} closed sales by ZIP code, last 12 months',
                    label=f'{floor_label()} home sales in {name} by ZIP code', first_is_th=False)


def source_note(area, color='var(--bronze-deep)'):
    s, e = window(area)
    note = (f'Source: Realtracs MLS closed sales of {floor_label()}, {fmt_day(s)} to {fmt_day(e)}, compiled by Jason Kloess (Compass). '
            'A ZIP with fewer than five sales is not listed on its own. Medians are of individual sales. ')
    if has_compass(area):
        note += ('"Compass network share" is the share of sales where Compass, Parks or Pilkerton (all part of Compass during this period) '
                 'represented the listing side, the buying side or both. ')
    note += 'Information deemed reliable but not guaranteed.'
    return f'    <p class="ap-note">{note} See every ZIP on the <a href="/luxury-index/#by-zip" style="color:{color}">Nashville Luxury Index</a>.</p>'


def section_body(area, name, table_fn, extra=''):
    t = totals(area)
    lede = f'Every {floor_label()} closing in {name} over the last 12 months, by ZIP code.'
    if has_compass(area):
        lede += (f' Compass network agents represented a buyer or seller in {pct(t["compass"] / t["n"])} of them. They also see '
                 'Compass Private Exclusives and Coming Soon homes before the public does, and Jason Kloess adds a weekly list read by 600+ buyers.')
    else:
        lede += (' Jason Kloess, of Compass, adds Compass Private Exclusives, Coming Soon homes and a weekly list read by 600+ buyers.')
    return f'    <p class="ap-lede" style="margin-bottom:1.25rem">{lede}</p>\n' + table(area, name, table_fn) + '\n' + source_note(area) + extra


def feed(area, name, *, band='sand'):
    """Live luxury listings for the area: its IDX map, then the price-tier carousels (assets/js/idx.js)."""
    a = IDX_AREA.get(area)
    if not a:
        return ''
    return f'''
<section data-band="{band}" class="section idx-nb idx-nb-inline ap-feed" data-idx="neighborhood" data-area="{a}" aria-labelledby="feed-h-{a}">
  <div class="container">
    <div class="idx-nb-head">
      <div><span class="eyebrow">Homes for sale</span><h2 class="section-title" id="feed-h-{a}">Luxury homes for sale in {E(name)}</h2><p>Live listings from Realtracs, updated through the day. Pick a price range, or open the map.</p></div>
      <a class="btn btn-dark idx-all" href="/search/?area={a}">See all {E(name)} homes &rarr;</a>
    </div>
    <div class="idx-map-inline" data-idx-map hidden><div class="idx-map-embed"></div></div>
    <div class="idx-chips"><a class="idx-chip" href="/search/?area={a}">All homes $1M+</a><a class="idx-chip" href="/search/?area={a}&amp;max=3000000">$1M &ndash; $3M</a><a class="idx-chip" href="/search/?area={a}&amp;min=3000000&amp;max=5000000">$3M &ndash; $5M</a><a class="idx-chip" href="/search/?area={a}&amp;min=5000000">$5M+</a></div>
    <div class="idx-embed" hidden></div>
    <p class="idx-note"><span data-idx-provider></span>Listing data from Realtracs, deemed reliable but not guaranteed.</p>
  </div>
</section>
'''


IDX_ASSETS = ('<link rel="stylesheet" href="/assets/css/idx.css?v=20261209gr">\n'
              '<script src="/assets/js/idx-config.js?v=20261030b" defer></script>\n'
              '<script src="/assets/js/idx.js?v=20261209gr" defer></script>\n')


def add_idx_assets(page_html):
    """Links the IDX stylesheet and scripts once, before </head>, on a page that shows a feed."""
    if 'data-idx="neighborhood"' not in page_html or '/assets/js/idx.js' in page_html:
        return page_html
    return page_html.replace('</head>', IDX_ASSETS + '</head>', 1)


# ── City market tables (Nashville, Brentwood and Franklin realtor pages) ─────────
# Each row: (kind, county, key, label). kind is 'zip', 'city' (as Realtracs records the city) or 'all' (the county).
CITY_MARKET_ROWS = {
    'franklin': [('city', 'williamson', 'Franklin', 'All of Franklin'),
                 ('zip', 'williamson', '37064', None), ('zip', 'williamson', '37069', None), ('zip', 'williamson', '37067', None),
                 ('all', 'williamson', None, 'Williamson County')],
    'brentwood': [('city', 'williamson', 'Brentwood', 'Brentwood (Williamson County)'),
                  ('city', 'davidson', 'Brentwood', 'Brentwood (Davidson County side)'),
                  ('all', 'williamson', None, 'Williamson County')],
    'nashville': [('zip', 'davidson', '37205', None), ('zip', 'davidson', '37215', None), ('zip', 'davidson', '37204', None),
                  ('zip', 'davidson', '37212', None), ('zip', 'davidson', '37220', None), ('zip', 'davidson', '37209', None),
                  ('zip', 'davidson', '37206', None), ('all', 'davidson', None, 'Davidson County'),
                  ('city', 'williamson', 'Brentwood', 'Brentwood'), ('city', 'williamson', 'Franklin', 'Franklin')],
}
CITY_LABEL = {'Thompsons Station': "Thompson's Station"}


def prior(c):
    """The prior 12 months for a county (zip_table.py --prior), or None until that export has been run."""
    key = f'prior:{c}'
    if key not in _cache:
        f = os.path.join(ZIP_DIR, 'prior', f'{c}.json')
        _cache[key] = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else None
    return _cache[key]


def _find(d, kind, key):
    if d is None:
        return None
    if kind == 'all':
        return d['all']
    if kind == 'zip':
        return next((r for r in d['zips'] if r['zip'] == key), None)
    return next((r for r in d.get('cities', []) if r['city'] == key), None)


def _chg(now, then):
    if not then:
        return '&ndash;'
    x = (now - then) / then
    return f'{"+" if x >= 0 else "&minus;"}{abs(x) * 100:.0f}%'


def city_market_rows(page):
    out = []
    for kind, c, key, label in CITY_MARKET_ROWS[page]:
        r = _find(county(c), kind, key)
        if not r:
            continue
        if not label:
            label = f"{r['area']} ({key})" if kind == 'zip' else CITY_LABEL.get(key, key)
        out.append((kind, c, key, label, r, _find(prior(c), kind, key)))
    return out


def short_area(r, key):
    """'Belle Meade (37205)' from 'Belle Meade, West End, Sylvan Heights' and its ZIP."""
    a = r['area']
    if '(' in a:  # 'Franklin (Westhaven, north)' -> 'Westhaven, north (37069)'
        inner = a[a.index('(') + 1:a.index(')')]
        return f"{inner[0].upper() + inner[1:]} ({key})"
    return f"{a.split(',')[0]} ({key})"


def city_market_table(page, name, table_fn):
    """The columns buyers and sellers use: sales, median price and its change from a year ago, days on market and
    the Compass network share. Price per square foot and sale-to-list stay on the Luxury Index."""
    rows = city_market_rows(page)
    comp = all('compass_any' in r for *_, r, _p in rows)
    yoy = any(p for *_, p in rows)
    head = ['Area', f'{floor_label()} sales', 'Median price'] + (['vs. last year'] if yoy else []) \
        + ['Days on market'] + (['Compass share'] if comp else [])
    body, hl = [], []
    for i, (kind, c, key, label, r, p) in enumerate(rows):
        if kind == 'zip':
            label = short_area(r, key)
        row = [f'<b>{E(label)}</b>' if kind != 'zip' else E(label), f"{r['closed']:,}", money(r['median_price'])]
        if yoy:
            row.append(_chg(r['median_price'], p['median_price']) if p else '&ndash;')
        row.append(f"{r['median_dom']:g}")
        if comp:
            row.append(pct(share(r)))
        body.append(row)
        if kind != 'zip':
            hl.append(i)
    s, e = window('hub' if page == 'nashville' else page)
    cap = (f'{floor_label()} closed sales, {fmt_day(s)} to {fmt_day(e)}. Medians of individual sales; days on market as reported by Realtracs.'
           + (' "Vs. last year" compares the median with the same 12 months a year earlier.' if yoy else '')
           + (' Compass share: sales where Compass, Parks or Pilkerton represented the listing side, the buying side or both.' if comp else '')
           + ' Source: Realtracs MLS, compiled by Jason Kloess (Compass). Information deemed reliable but not guaranteed. '
           + 'Price per square foot and sale-to-list by ZIP are on the <a href="/luxury-index/#by-zip">Nashville Luxury Index</a>.')
    return table_fn(head, body, caption=cap, label=f'{name} {floor_label()} market', first_is_th=True, hl=hl)


def city_market_lede(page, name):
    rows = city_market_rows(page)
    if not rows:
        return ''
    kind, c, key, label, r, p = rows[0] if page != 'nashville' else next(x for x in rows if x[0] == 'all')
    where = name if page != 'nashville' else 'Davidson County'
    _, e = window(page)
    txt = (f"{r['closed']:,} homes sold for {floor_label()} in {where} in the 12 months to {fmt_day(e)}, at a median of {money(r['median_price'])}, "
           f"{r['median_dom']:g} days on market and {r['sale_to_list'] * 100:.1f}% of list price.")
    if p:
        txt += f" That is {_chg(r['closed'], p['closed']).replace('&minus;', 'down ').replace('+', 'up ')} in sales and {_chg(r['median_price'], p['median_price']).replace('&minus;', 'down ').replace('+', 'up ')} in median price from a year earlier."
    if 'compass_any' in r:
        txt += f" Compass network agents represented a buyer or seller in {pct(share(r))} of them"
        txt += f", against {pct(share(p))} a year earlier." if p and 'compass_any' in p else '.'
    return txt
