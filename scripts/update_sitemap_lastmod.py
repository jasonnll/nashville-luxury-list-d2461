"""Keeps sitemap.xml complete and its <lastmod> dates honest, since Bing (and the AI answers built on its index)
leans on them.

First it syncs the page list:
  * every blog post under blog/<slug>/ is listed, newest first, right after /blog/, dated by its publish date,
    so each week's newsletter post is indexed even when it was committed to the repo rather than added by
    this build (the Mailchimp import only lists posts it creates itself);
  * any slugs in SITEMAP_EXCLUDE are left out;
  * any page carrying <meta name="robots" content="noindex..."> (such as /review/ and /strategy/) is dropped,
    because a sitemap should only list pages meant for search results;
  * /blog/ is dated by its newest post.

Then, for each URL in the sitemap, the date becomes the later of:
  * the date already in the sitemap,
  * the date of the last git commit that touched the page's file, and
  * today, if the page's own content changed (a new newsletter post, a refreshed Compass record).

"Changed" means the text inside <main> differs from the page now live on the site, so rebaked headers,
footers, meta tags and JSON-LD don't count. If the live site can't be reached, it falls back to git.

Runs last in the Netlify build, after every step that writes pages. If git history isn't available (or the
clone is shallow, so commit dates would be wrong), it only applies the "changed in this build" rule.
Run by hand with:  python3 scripts/update_sitemap_lastmod.py
"""
import glob
import json
import os
import re
import subprocess
import sys
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITEMAP = os.path.join(ROOT, 'sitemap.xml')
SITE = 'https://www.nashvilleluxurylist.com'

# Blog post slugs to keep out of the sitemap (the old 2025 Squarespace posts were deleted Nov 2026).
SITEMAP_EXCLUDE: set[str] = set()
NOINDEX = re.compile(r'<meta\s+name=["\']robots["\']\s+content=["\'][^"\']*noindex', re.I)
URL_BLOCK = re.compile(r'[ \t]*<url>.*?</url>\n?', re.S)


def main_text(html):
    """The page's own content: the text inside <main> (or <body>), without scripts, styles, svg or markup.
    Build steps rebake the header, footer, meta tags and JSON-LD on almost every page; that isn't the page
    changing, so it shouldn't move the page's lastmod."""
    m = re.search(r'<main\b.*?</main>', html, re.S | re.I) or re.search(r'<body\b.*?</body>', html, re.S | re.I)
    t = m.group(0) if m else html
    t = re.sub(r'<(script|style|svg|noscript|template)\b.*?</\1>', ' ', t, flags=re.S | re.I)
    t = re.sub(r'<[^>]+>', ' ', t)
    # "Record updated December 9, 2026" / "retrieved ..." move whenever the Compass record is re-read, even
    # when no sale changed; ignore the stamp itself.
    t = re.sub(r'\b(updated|retrieved|as of)\s+[A-Z][a-z]+\.? \d{1,2}, \d{4}', r'\1', t, flags=re.I)
    return re.sub(r'\s+', ' ', t).strip()


def fetch(url, timeout=15, tries=2):
    for _ in range(tries):
        html = _fetch(url, timeout)
        if html is not None:
            return html
    return None


def _fetch(url, timeout):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'NLL-build-sitemap/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode('utf-8', 'replace') if r.status == 200 else None
    except Exception:
        return None


def live_state(locs):
    """The deployed sitemap's dates and each deployed page's main text, so this build can tell which pages
    really changed. Returns ({loc: date}, {loc: text or None}); both empty if the live site can't be read."""
    xml = fetch(SITE + '/sitemap.xml')
    if not xml:
        return {}, {}
    dates = {m.group(1).strip(): m.group(2)[:10] for m in
             re.finditer(r'<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>', xml)}
    # Before Dec 2026 every build stamped every URL with the build date. If most live dates are one day,
    # they carry no information: fall back to the dates committed in the repo for unchanged pages.
    if dates:
        day, n = Counter(dates.values()).most_common(1)[0]
        if n >= 0.8 * len(dates):
            dates = {u: d for u, d in dates.items() if d != day}
    with ThreadPoolExecutor(12) as pool:
        texts = dict(zip(locs, pool.map(lambda u: (lambda h: main_text(h) if h else None)(fetch(u)), locs)))
    return dates, texts


def content_commit_date(rel, depth=12):
    """Date of the newest commit that changed the page's own content (its <main> text), looking back
    `depth` commits that touched the file. Sitewide commits that only rebaked the header or footer are skipped."""
    code, out = git('log', f'-{depth}', '--format=%H %cs', '--', rel)
    commits = [line.split() for line in out.splitlines() if line.strip()] if code == 0 else []
    show = lambda h: subprocess.run(['git', 'show', f'{h}:{rel}'], cwd=ROOT, capture_output=True, text=True,
                                    timeout=30).stdout
    texts = [main_text(show(h)) for h, _ in commits]
    for i, (h, day) in enumerate(commits):
        if i + 1 < len(texts) and texts[i] != texts[i + 1]:
            return day
    return ''


def git(*args):
    r = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout.strip()


def page_file(loc):
    path = loc[len(SITE):] or '/'
    if path.endswith('/'):
        return os.path.join(path.strip('/'), 'index.html') if path != '/' else 'index.html'
    return path.strip('/') + '.html'


def read(rel):
    try:
        with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
            return f.read()
    except OSError:
        return ''


def blog_posts():
    """(slug, publish date) for every blog post page, newest first."""
    posts = []
    for path in glob.glob(os.path.join(ROOT, 'blog', '*', 'index.html')):
        slug = os.path.basename(os.path.dirname(path))
        page = read(os.path.relpath(path, ROOT))
        if slug in SITEMAP_EXCLUDE or NOINDEX.search(page):
            continue
        day = ''
        m = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
        try:
            day = json.loads(m.group(1)).get('datePublished', '')[:10] if m else ''
        except ValueError:
            pass
        posts.append((slug, day if re.fullmatch(r'\d{4}-\d{2}-\d{2}', day) else ''))
    return sorted(posts, key=lambda p: (p[1], p[0]), reverse=True)


def sync_urls(xml):
    """Add missing blog posts, drop excluded and noindexed pages. Returns (xml, added, removed)."""
    blocks = URL_BLOCK.findall(xml)
    loc = lambda b: re.search(r'<loc>([^<]+)</loc>', b).group(1).strip()
    by_loc = {loc(b): b for b in blocks}
    posts = blog_posts()
    post_locs = [f'{SITE}/blog/{slug}/' for slug, _ in posts]
    is_post = lambda u: re.fullmatch(re.escape(SITE) + r'/blog/[^/]+/', u)

    kept, removed = [], []
    for b in blocks:
        u = loc(b)
        if (is_post(u) and u not in post_locs) or (u.startswith(SITE) and NOINDEX.search(read(page_file(u)))):
            removed.append(u)
        elif not is_post(u):
            kept.append(b)

    post_blocks, added = [], []
    for (slug, day), u in zip(posts, post_locs):
        b = by_loc.get(u)
        if not b:
            added.append(u)
            stamp = f'<lastmod>{day}</lastmod>' if day else ''
            b = f'  <url><loc>{u}</loc>{stamp}<changefreq>monthly</changefreq><priority>0.6</priority></url>\n'
        post_blocks.append(b if b.endswith('\n') else b + '\n')

    index = f'{SITE}/blog/'
    out = []
    for b in kept:
        if loc(b) == index:
            newest = max((d for _, d in posts if d), default='')
            old = (re.search(r'<lastmod>([^<]+)</lastmod>', b) or [None, ''])[1][:10]
            if newest > old:
                b = re.sub(r'<lastmod>[^<]*</lastmod>', f'<lastmod>{newest}</lastmod>', b) if old else b.replace('</loc>', f'</loc><lastmod>{newest}</lastmod>', 1)
            out.append(b if b.endswith('\n') else b + '\n')
            out += post_blocks
            post_blocks = []
        else:
            out.append(b if b.endswith('\n') else b + '\n')
    out += post_blocks  # no /blog/ entry: list the posts at the end
    first = URL_BLOCK.search(xml)
    head = xml[:first.start()] if first else xml[:xml.index('</urlset>')]
    return head + ''.join(out) + '</urlset>\n', added, removed


def main():
    today = date.today().isoformat()
    try:
        code, shallow = git('rev-parse', '--is-shallow-repository')
        have_git = code == 0
        history = have_git and shallow != 'true'
    except (OSError, subprocess.TimeoutExpired):
        have_git = history = False

    with open(SITEMAP, encoding='utf-8') as f:
        xml = f.read()
    xml, added, removed = sync_urls(xml)
    if added or removed:
        print(f'Sitemap pages: {len(added)} added, {len(removed)} removed.')
        for u in added:
            print(f'  + {u}')
        for u in removed:
            print(f'  - {u}')
    updated = 0
    locs = [u for u in re.findall(r'<loc>([^<]+)</loc>', xml) if u.startswith(SITE)]
    live_dates, live_texts = ({}, {}) if os.environ.get('SITEMAP_OFFLINE') else live_state(locs)
    compared = sum(v is not None for v in live_texts.values())

    def fix(m):
        nonlocal updated
        block = m.group(0)
        loc = re.search(r'<loc>([^<]+)</loc>', block).group(1).strip()
        rel = page_file(loc)
        if not loc.startswith(SITE) or not os.path.exists(os.path.join(ROOT, rel)):
            return block
        old = (re.search(r'<lastmod>([^<]+)</lastmod>', block) or [None, ''])[1][:10]
        best = old
        if live_texts.get(loc) is not None:  # compare with the deployed page: the honest test of a change
            if live_texts[loc] != main_text(read(rel)):
                best = max(best, today)
            else:
                best = max(best, live_dates.get(loc, ''))
                if history:
                    best = max(best, content_commit_date(rel))
        elif have_git:
            tracked = git('ls-files', '--error-unmatch', rel)[0] == 0
            dirty = not tracked or git('diff', '--quiet', 'HEAD', '--', rel)[0] != 0
            if dirty:
                best = max(best, today)
            elif history:
                committed = git('log', '-1', '--format=%cs', '--', rel)[1]
                if re.fullmatch(r'\d{4}-\d{2}-\d{2}', committed):
                    best = max(best, committed)
        if best == old:
            return block
        updated += 1
        if old:
            return re.sub(r'<lastmod>[^<]*</lastmod>', f'<lastmod>{best}</lastmod>', block, count=1)
        return block.replace('</loc>', f'</loc><lastmod>{best}</lastmod>', 1)

    xml = re.sub(r'<url>.*?</url>', fix, xml, flags=re.S)
    if updated or added or removed:
        with open(SITEMAP, 'w', encoding='utf-8') as f:
            f.write(xml)
    mode = (f'compared with {compared} live pages' if compared else
            ('git history' if history else ('build changes only' if have_git else 'no git; unchanged')))
    print(f'Sitemap lastmod: {updated} URLs updated ({mode}).')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:  # never fail the build over sitemap dates
        print(f'Sitemap lastmod update skipped: {e}', file=sys.stderr)
