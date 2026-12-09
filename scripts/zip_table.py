"""Turn a Realtracs closed-sales export into the Luxury Index ZIP table data (aggregates only).

Usage (run by hand or by the monthly task; never on Netlify):
    python3 scripts/zip_table.py <export.csv> [--floor 1500000]

The export is Jason's Realtracs search of CLOSED sales for one county over the last 12 months. Include the
listing office and buyer (selling) office name columns: each ZIP then also gets Compass network counts
(compass_any / compass_list / compass_buy; see NETWORK), which the realtor-by-area pages show as a share. It holds agent
names and phone numbers, so it is never committed: only the per-ZIP aggregates in
_data/market/zip/<county>.json are. A ZIP with fewer than MIN_SALES closings is folded into "Other ZIPs" so a
single sale is never published as a median. build_seller_tools.py renders the table on /luxury-index/#by-zip.
"""
import argparse
import json
import os
import re
import sys
from datetime import date

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, '_data', 'market', 'zip')
MIN_SALES = 5

# Brokerages counted as "the Compass network" in the share column. For the 12 months to December 2026 that is
# Compass plus Parks and Pilkerton (both part of Compass in that period). Compass acquired more brokerages in 2026:
# add their office names here when a later window should count them. Matched as whole words in the office names.
NETWORK = ('Compass', 'Parks', 'Pilkerton')
_NET_RX = re.compile(r'\b(?:' + '|'.join(re.escape(n) for n in NETWORK) + r')\b', re.I)


def office_columns(cols):
    """(listing office columns, buyer office columns) in a Realtracs export, or ([], []). Names vary by export
    template (OfficeListName / OfficeSellName in Jason's, ListOfficeName / BuyerOfficeName elsewhere), so match
    loosely and prefer office *name* columns. A co-listing office counts on the listing side, a co-selling office on
    the buying side."""
    name_cols = [c for c in cols if re.search(r'office', c, re.I) and re.search(r'name', c, re.I)]
    if not name_cols:
        name_cols = [c for c in cols if re.search(r'office$', c, re.I)]
    lst = [c for c in name_cols if re.search(r'list', c, re.I)]
    buy = [c for c in name_cols if re.search(r'sell|buy', c, re.I) and c not in lst]
    return lst, buy


# How buyers name each ZIP. Plain area names only (no descriptions of who lives there).
ZIP_NAMES = {
    '37205': 'Belle Meade, West End, Sylvan Heights', '37215': 'Green Hills, Forest Hills, Lipscomb',
    '37204': '12 South, Melrose, Waverly-Belmont', '37209': 'Sylvan Park, The Nations, West Nashville',
    '37212': 'Hillsboro Village, Belmont, Music Row', '37220': 'Oak Hill, Crieve Hall north',
    '37027': 'Brentwood (Davidson County side)', '37206': 'East Nashville, Lockeland Springs, Edgefield',
    '37216': 'Inglewood, East Nashville north', '37203': 'The Gulch, Midtown, Edgehill',
    '37201': 'Downtown', '37208': 'Germantown, North Nashville', '37221': 'Bellevue',
    '37138': 'Old Hickory', '37211': 'Crieve Hall, South Nashville', '37218': 'Bordeaux, Scottsboro',
    '37207': 'East Nashville north, Cleveland Park', '37219': 'Downtown', '37214': 'Donelson',
}
# Same ZIP, different name when the county differs.
ZIP_NAMES_BY_COUNTY = {
    'Williamson': {'37027': 'Brentwood', '37221': 'Bellevue (Williamson County side)', '37135': 'Nolensville'},
}
ZIP_NAMES.update({
    '37064': 'Franklin (west and south)', '37067': 'Franklin (Cool Springs, east)', '37069': 'Franklin (Westhaven, north)',
    '37179': "Thompson's Station", '37046': 'College Grove', '37135': 'Nolensville', '37014': 'Arrington',
    '37174': 'Spring Hill', '37062': 'Fairview',
})


def money_num(s):
    return pd.to_numeric(s.astype(str).str.replace(r'[$,]', '', regex=True), errors='coerce')


def top_acres(g):
    """Acreage of the top sale when it is 10+ acres, so a farm sale isn't mistaken for a house price."""
    if 'Acres' not in g.columns:
        return None
    a = pd.to_numeric(g.loc[g.SalesPrice.idxmax(), 'Acres'], errors='coerce')
    return round(float(a), 1) if pd.notna(a) and a >= 10 else None


def network_counts(g):
    """Compass network sides, when the export carries office names (see office_columns)."""
    if 'net_list' not in g.columns:
        return {}
    either = g.net_list | g.net_buy
    return {'compass_any': int(either.sum()), 'compass_list': int(g.net_list.sum()), 'compass_buy': int(g.net_buy.sum())}


def stats(g):
    """Medians skip blank values (a few exports have rows with no list price or square footage)."""
    med = lambda x: x.dropna().median()
    s2l = med(g.SalesPrice / g.ListPrice)
    s2o = med(g.SalesPrice / g.OriginalListPrice)
    ppsf = med(g.SalesPricePerSqFt)
    return {
        'closed': int(len(g)),
        'median_price': int(round(med(g.SalesPrice))),
        'median_ppsf': None if pd.isna(ppsf) else int(round(ppsf)),
        'median_dom': float(med(g.DaysOnMarket)),
        'sale_to_list': round(float(s2l), 3),
        'sale_to_original_list': round(float(s2o), 3),
        'top_price': int(g.SalesPrice.max()),
        'top_acres': top_acres(g),
        'closed_3m_plus': int((g.SalesPrice >= 3_000_000).sum()),
        **network_counts(g),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv')
    ap.add_argument('--floor', type=int, default=1_500_000)
    ap.add_argument('--prior', action='store_true',
                    help='the same search for the 12 months before the current window; written to _data/market/zip/prior/ '
                         'so the area pages can show year-over-year changes')
    ap.add_argument('--before', help='drop closings on or after this date (YYYY-MM-DD), so a prior-year export does not share a day with the current one')
    a = ap.parse_args()
    d = pd.read_csv(a.csv, low_memory=False)
    need = ['ListingStatus', 'County', 'ZipCode', 'ListPrice', 'OriginalListPrice', 'SalesPrice', 'SalesPricePerSqFt', 'DaysOnMarket', 'ClosedDate']
    missing = [c for c in need if c not in d.columns]
    if missing:
        sys.exit(f'Export is missing columns: {", ".join(missing)}')
    for c in ('ListPrice', 'OriginalListPrice', 'SalesPrice', 'SalesPricePerSqFt', 'DaysOnMarket'):
        d[c] = money_num(d[c])
    d['closed'] = pd.to_datetime(d.ClosedDate, format='mixed', errors='coerce')
    d = d[(d.ListingStatus.str.lower() == 'closed') & (d.SalesPrice >= a.floor) & d.closed.notna()]
    if a.before:
        d = d[d.closed < pd.Timestamp(a.before)]
    counties = d.County.dropna().unique().tolist()
    if len(counties) != 1:
        sys.exit(f'Expected one county per export, found: {counties}')
    county = counties[0]
    d['zip'] = d.ZipCode.astype(str).str[:5]
    lst, buy = office_columns(list(d.columns))
    if lst and buy:
        side = lambda cs: d[cs].fillna('').astype(str).apply(lambda col: col.str.contains(_NET_RX)).any(axis=1)
        d['net_list'] = side(lst)
        d['net_buy'] = side(buy)
        print(f'Compass network ({", ".join(NETWORK)}) counted from listing {lst} and buying {buy}.')
    else:
        print('No listing/buyer office name columns found, so no Compass network share. Columns: ' + ', '.join(d.columns))
    rows, other = [], []
    for z, g in d.groupby('zip'):
        (rows if len(g) >= MIN_SALES else other).append((z, g))
    rows.sort(key=lambda t: -len(t[1]))
    q = d.groupby(d.closed.dt.to_period('Q')).size()
    # Cities as Realtracs records them (Franklin, Brentwood, Nashville ...), for the city realtor pages.
    cities = []
    if 'City' in d.columns:
        for c, g in d.groupby(d.City.fillna('').astype(str).str.strip().str.title()):
            if c and len(g) >= MIN_SALES:
                cities.append(dict(city=c, **stats(g)))
        cities.sort(key=lambda r: -r['closed'])
    out = {
        'county': county,
        'price_floor': a.floor,
        'window_start': d.closed.min().date().isoformat(),
        'window_end': d.closed.max().date().isoformat(),
        'generated': date.today().isoformat(),
        'source': f'Realtracs MLS closed sales, {county} County, ${a.floor / 1e6:g}M and up, compiled by Jason Kloess (Compass). '
                  'Medians of individual sales; days on market as reported by Realtracs. Information deemed reliable but not guaranteed.',
        'min_sales': MIN_SALES,
        **({'network': list(NETWORK)} if lst and buy else {}),
        'all': stats(d),
        'zips': [dict(zip=z, area=ZIP_NAMES_BY_COUNTY.get(county, {}).get(z) or ZIP_NAMES.get(z, ''), **stats(g)) for z, g in rows],
        'other': (dict(zips=[z for z, _ in other], **stats(pd.concat([g for _, g in other]))) if other else None),
        'cities': cities,
        'by_quarter': [{'quarter': str(p), 'closed': int(n)} for p, n in q.items()],
    }
    out_dir = os.path.join(OUT, 'prior') if a.prior else OUT
    os.makedirs(out_dir, exist_ok=True)
    f = os.path.join(out_dir, f'{county.lower()}.json')
    json.dump(out, open(f, 'w'), indent=1)
    print(f'Wrote {f}: {out["all"]["closed"]} sales, {len(rows)} ZIPs (+{len(other)} folded), {out["window_start"]} to {out["window_end"]}')


if __name__ == '__main__':
    main()
