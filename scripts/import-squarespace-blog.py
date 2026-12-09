#!/usr/bin/env python3
"""
Import the Squarespace blog into static pages.

    python3 scripts/import-squarespace-blog.py [https://www.nashvilleluxurylist.com/blog]

Reads the Squarespace JSON feed (?format=json, following pagination), cleans each
post's HTML down to plain article markup, downloads every image into
assets/images/blog/<slug>/ and writes:

    blog/index.html            listing of all posts
    blog/<slug>/index.html     one page per post (same slugs as Squarespace)

Re-running is safe: pages are regenerated and images already on disk are skipped.
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://www.nashvilleluxurylist.com'
FEED = sys.argv[1] if len(sys.argv) > 1 else SITE + '/blog'
UA = {'User-Agent': 'Mozilla/5.0 (Nashville Luxury List blog import)'}
IMG_DIR = os.path.join(ROOT, 'assets', 'images', 'blog')
IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.gif')


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def fetch_posts():
    posts, url = [], FEED + ('&' if '?' in FEED else '?') + 'format=json'
    while url:
        data = json.loads(fetch(url))
        posts += data.get('items', [])
        nxt = (data.get('pagination') or {}).get('nextPageUrl')
        url = urllib.parse.urljoin(FEED, nxt) + '&format=json' if nxt else None
    return posts


def download_image(src, slug):
    """Save a Squarespace CDN image locally; return its public path."""
    src = src.split('?')[0]
    if src.startswith('//'):
        src = 'https:' + src
    name = urllib.parse.unquote(src.rstrip('/').split('/')[-1])
    name = re.sub(r'[^a-zA-Z0-9.]+', '-', name).strip('-').lower()
    if not name.endswith(IMG_EXT):
        name += '.jpg'
    folder = os.path.join(IMG_DIR, slug)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, name)
    if not os.path.exists(dest):
        body = fetch(src + '?format=1500w')
        if not (body[:3] == b'\xff\xd8\xff' or body[:8] == b'\x89PNG\r\n\x1a\n' or body[:4] == b'RIFF' or body[:3] == b'GIF'):
            raise ValueError('Not an image: ' + src)
        with open(dest, 'wb') as f:
            f.write(body)
    return '/assets/images/blog/%s/%s' % (slug, name)


def cdn(path, w):
    """Netlify Image CDN URL — resized, format negotiated (WebP/AVIF) per browser."""
    return '/.netlify/images?url=%s&w=%d&q=75' % (urllib.parse.quote(path), w)


def responsive_img(path, alt, sizes, widths=(480, 800, 1200), cls='', eager=False, wh=''):
    srcset = ', '.join('%s %dw' % (cdn(path, w), w) for w in widths)
    return '<img src="%s" srcset="%s" sizes="%s" alt="%s"%s%s decoding="async"%s>' % (
        cdn(path, widths[1]), srcset, sizes, html.escape(alt), (' class="%s"' % cls) if cls else '',
        ' fetchpriority="high"' if eager else ' loading="lazy"', wh)


ARTICLE_SIZES = '(max-width: 860px) calc(100vw - 2.5rem), 780px'
CARD_SIZES = '(max-width: 768px) calc(100vw - 2.5rem), (max-width: 1024px) 50vw, 400px'
FEATURED_SIZES = '(max-width: 768px) calc(100vw - 2.5rem), 55vw'


class Cleaner(HTMLParser):
    """Strip Squarespace layout markup down to semantic article HTML."""
    KEEP = {'p', 'h2', 'h3', 'h4', 'ul', 'ol', 'li', 'strong', 'em', 'blockquote', 'figure', 'figcaption'}
    RENAME = {'h1': 'h2', 'b': 'strong', 'i': 'em'}
    VOID_SKIP = {'style', 'script', 'noscript', 'svg'}

    def __init__(self, slug):
        super().__init__(convert_charrefs=True)
        self.slug, self.out, self.stack, self.skip = slug, [], [], 0
        self.images = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.VOID_SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        tag = self.RENAME.get(tag, tag)
        if tag in self.KEEP:
            self.out.append('<%s>' % tag)
            self.stack.append(tag)
        elif tag == 'a' and a.get('href'):
            href = a['href']
            for prefix in (SITE, SITE.replace('www.', '')):
                if href.startswith(prefix):
                    href = href[len(prefix):] or '/'
            if href.startswith('/blog/') and not href.endswith('/'):
                href += '/'
            ext = href.startswith('http')
            self.out.append('<a href="%s"%s>' % (html.escape(href), ' target="_blank" rel="noopener"' if ext else ''))
            self.stack.append('a')
        elif tag == 'br':
            self.out.append('<br>')
        elif tag == 'img':
            src = a.get('data-src') or a.get('src') or a.get('data-image')
            if src and 'squarespace' in src and src not in self.images:
                self.images.append(src)
                local = download_image(src, self.slug)
                dims = (a.get('data-image-dimensions') or '').split('x')
                wh = ' width="%s" height="%s"' % tuple(dims) if len(dims) == 2 else ''
                self.out.append(responsive_img(local, a.get('alt') or '', ARTICLE_SIZES, wh=wh))
        elif tag == 'iframe':
            m = re.search(r'youtube\.com%2Fembed%2F([\w-]+)|youtube\.com/embed/([\w-]+)', a.get('src', ''))
            if m:
                vid = m.group(1) or m.group(2)
                self.out.append('<div class="blog-video"><iframe src="https://www.youtube-nocookie.com/embed/%s" '
                                'title="YouTube video" loading="lazy" allow="accelerometer; encrypted-media; gyroscope; '
                                'picture-in-picture" allowfullscreen></iframe></div>' % vid)

    def handle_endtag(self, tag):
        if tag in self.VOID_SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        tag = self.RENAME.get(tag, tag)
        if (tag in self.KEEP or tag == 'a') and tag in self.stack:
            while self.stack:
                t = self.stack.pop()
                self.out.append('</%s>' % t)
                if t == tag:
                    break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))

    def result(self):
        s = ''.join(self.out)
        for _ in range(3):
            s = re.sub(r'<(p|h2|h3|h4|strong|em|li|figure|figcaption)>(\s|<br>|&nbsp;|\xa0)*</\1>', '', s)
        s = re.sub(r'(<br>\s*){3,}', '<br><br>', s)
        s = re.sub(r'<p>(\s|<br>)+', '<p>', s)
        s = re.sub(r'(<br>|\s)+</p>', '</p>', s)
        s = re.sub(r'>\s*(<(p|h2|h3|h4|ul|ol|li|figure|blockquote|div)[ >])', r'>\n\1', s)
        return s.strip()


def text_of(fragment):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', fragment or ''))).strip()


def truncate(t, n=180):
    return t if len(t) <= n else t[:n].rsplit(' ', 1)[0].rstrip(',.;:—-') + '…'


HEAD = '''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/assets/images/favicon/favicon-32.png">
<link rel="icon" type="image/png" sizes="192x192" href="/assets/images/favicon/icon-192.png">
<link rel="apple-touch-icon" href="/assets/images/favicon/apple-touch-icon.png">
<meta name="description" content="{desc}">
<meta name="theme-color" content="#FAF7EF">
<link rel="canonical" href="{canonical}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{canonical}">
{og_image}<link rel="preload" href="/assets/fonts/playfair-display-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin><link rel="preload" href="/assets/fonts/inter-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/css/main.css?v=20261113pl">
<link rel="stylesheet" href="/assets/css/palette.css?v=20261113pl">
{jsonld}<!-- Meta Pixel -->
<script>(window.__nll3p=window.__nll3p||[]).push('https://www.googletagmanager.com/gtag/js?id=G-W9WQYY6MS5');</script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag("js",new Date());gtag("config","G-W9WQYY6MS5");gtag("config","AW-18543435200",{{allow_enhanced_conversions:true}});</script>
<script src="/assets/js/ads-conversions.js?v=3" defer></script>
<script>!function(f,b,e,v,n,t,s){{if(f.fbq)return;n=f.fbq=function(){{n.callMethod?n.callMethod.apply(n,arguments):n.queue.push(arguments)}};if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];(f.__nll3pLate=f.__nll3pLate||[]).push(v)}}(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');fbq('init','1367479611783678');fbq('track','PageView');</script>
<noscript><img height="1" width="1" style="display:none" src="https://www.facebook.com/tr?id=1367479611783678&ev=PageView&noscript=1"/></noscript>
<script>(function(w,d){{if(w.__nll3pInit)return;w.__nll3pInit=1;function add(l){{(l||[]).forEach(function(u){{var s=d.createElement('script');s.async=true;s.src=u;d.head.appendChild(s);}});}}var g=0,m=0;function google(){{if(g)return;g=1;add(w.__nll3p);}}function meta(){{if(m)return;m=1;add(w.__nll3pLate);}}function first(){{google();setTimeout(meta,3000);}}['pointerdown','keydown','touchstart','scroll'].forEach(function(t){{w.addEventListener(t,first,{{once:true,passive:true}});}});if(/[?&](gclid|gbraid|wbraid)=/.test(location.search))google();w.addEventListener('load',function(){{setTimeout(google,2500);setTimeout(meta,10000);}});}})(window,document);</script>
</head>
<body>

<header id="site-header"></header>
<nav id="mobile-nav" class="mobile-nav"></nav>
<div id="floating-cta" class="floating-cta"></div>
'''

FOOT = '''
<div id="site-footer"></div>

<script src="/assets/js/partials.js?v=20261207sk"></script>
<script src="/assets/js/main.js?v=20261104a"></script>
</body>
</html>
'''

NEWSLETTER_CTA = '''<aside class="blog-cta">
  <span class="eyebrow">The Weekly Luxury List</span>
  <h2>Get Nashville's best luxury homes in your inbox every week.</h2>
  <p>New listings, off-market opportunities and market notes from Jason — delivered weekly.</p>
  <a href="/newsletter/" class="btn btn-gold">Subscribe to the Newsletter →</a>
</aside>'''


def esc(s):
    return html.escape(s, quote=True)


def main():
    posts = fetch_posts()
    built = []
    for p in posts:
        slug = p['urlId'].strip('/').split('/')[-1]
        cleaner = Cleaner(slug)
        cleaner.feed(p.get('body') or '')
        body = cleaner.result()
        cover = download_image(p['assetUrl'], slug) if p.get('assetUrl') else ''
        date = datetime.fromtimestamp(p['publishOn'] / 1000, tz=timezone.utc)
        excerpt = text_of(p.get('excerpt')) or text_of(body)
        built.append(dict(slug=slug, title=p['title'], body=body, cover=cover, date=date,
                          desc=truncate(excerpt, 160), excerpt=truncate(excerpt, 180),
                          author=(p.get('author') or {}).get('displayName') or 'Jason Kloess'))
    render(built)


def render(built):
    """Write blog/<slug>/index.html for every post plus the blog/index.html listing.

    Each post is a dict with slug, title, body, cover, date, desc, excerpt and author.
    """
    built.sort(key=lambda b: b['date'], reverse=True)

    for i, b in enumerate(built):
        canonical = '%s/blog/%s/' % (SITE, b['slug'])
        nice_date = b['date'].strftime('%B %-d, %Y')
        jsonld = '<script type="application/ld+json">%s</script>\n' % json.dumps({
            '@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': b['title'],
            'datePublished': b['date'].isoformat(), 'author': {'@type': 'Person', 'name': b['author']},
            'image': SITE + b['cover'] if b['cover'] else None, 'mainEntityOfPage': canonical,
            'publisher': {'@type': 'Organization', 'name': 'Nashville Luxury List'}})
        newer = built[i - 1] if i > 0 else None
        older = built[i + 1] if i + 1 < len(built) else None
        pager = '<nav class="blog-pager" aria-label="More posts">'
        pager += ('<a href="/blog/%s/" class="blog-pager-link"><span>← Newer</span>%s</a>' % (newer['slug'], esc(newer['title']))) if newer else '<span></span>'
        pager += ('<a href="/blog/%s/" class="blog-pager-link next"><span>Older →</span>%s</a>' % (older['slug'], esc(older['title']))) if older else '<span></span>'
        pager += '</nav>'
        page = HEAD.format(title=esc(b['title']) + ' | Nashville Luxury List Blog', desc=esc(b['desc']),
                           canonical=canonical, og_type='article', og_title=esc(b['title']),
                           og_image=('<meta property="og:image" content="%s%s">\n' % (SITE, b['cover'])) if b['cover'] else '',
                           jsonld=jsonld)
        page += '''
<section class="page-hero blog-post-hero">
  <div class="container blog-container">
    <a href="/blog/" class="blog-back">← All Articles</a>
    <h1 class="page-hero-title">{title}</h1>
    <p class="blog-meta">By {author} · <time datetime="{iso}">{date}</time></p>
  </div>
</section>

<article class="section blog-article">
  <div class="container blog-container">
    {cover}<div class="prose blog-prose">
{body}
    </div>
    {cta}
    {pager}
  </div>
</article>
'''.format(title=esc(b['title']), author=esc(b['author']), iso=b['date'].date().isoformat(), date=nice_date,
           cover=(responsive_img(b['cover'], b['title'], ARTICLE_SIZES, cls='blog-cover', eager=True) + '\n    ') if b['cover'] else '',
           body=b['body'], cta=NEWSLETTER_CTA, pager=pager)
        page += FOOT
        os.makedirs(os.path.join(ROOT, 'blog', b['slug']), exist_ok=True)
        with open(os.path.join(ROOT, 'blog', b['slug'], 'index.html'), 'w') as f:
            f.write(page)

    render_index(built)
    print('Imported %d posts' % len(built))
    for b in built:
        print('  /blog/%s/' % b['slug'])


def render_index(built):
    """Write blog/index.html (the post listing) in the site's agent-page template.

    import-mailchimp-blog.committed_posts() re-reads this page, so every card must keep
    <a href="/blog/SLUG/" class="blog-card-img"> and <p class="blog-card-excerpt">.
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import nll_layout as L

    built = sorted(built, key=lambda b: b['date'], reverse=True)
    cards = []
    for i, b in enumerate(built):
        cls = 'blog-card featured' if i == 0 else 'blog-card'
        delay = '' if i == 0 else ' delay-%d' % ((i - 1) % 3)
        cards.append('''      <article class="{cls} fade-up{delay}">
        <a href="/blog/{slug}/" class="blog-card-img">{img}</a>
        <div class="blog-card-body">
          <p class="blog-card-date"><time datetime="{iso}">{date}</time></p>
          <h3 class="blog-card-title"><a href="/blog/{slug}/">{title}</a></h3>
          <p class="blog-card-excerpt">{excerpt}</p>
          <a href="/blog/{slug}/" class="blog-card-link">Read Article →</a>
        </div>
      </article>'''.format(cls=cls, delay=delay, slug=b['slug'], title=esc(b['title']), excerpt=esc(b['excerpt']),
                           iso=b['date'].date().isoformat(), date=b['date'].strftime('%B %-d, %Y'),
                           img=responsive_img(b['cover'], b['title'], FEATURED_SIZES if i == 0 else CARD_SIZES,
                                              widths=(400, 640, 960, 1280) if i == 0 else (400, 640, 960), eager=i == 0) if b['cover'] else ''))

    path = '/blog/'
    title = 'Blog | Nashville Luxury Real Estate Insights | Nashville Luxury List'
    desc = 'Nashville luxury real estate insights from Jason Kloess — weekly home roundups, neighborhood guides, off-market tips and market updates.'
    crumbs = [('Home', '/'), ('Blog', path)]
    newest = built[0] if built else None
    modified = max([b['date'].date().isoformat() for b in built] + ['2026-11-02'])
    item_list = {'@type': 'ItemList', '@id': SITE + path + '#posts', 'name': 'Weekly Luxury List and blog posts',
                 'itemListOrder': 'https://schema.org/ItemListOrderDescending', 'numberOfItems': len(built),
                 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': '%s/blog/%s/' % (SITE, b['slug']),
                                      'name': b['title']} for i, b in enumerate(built)]}
    blog = {'@type': 'Blog', '@id': SITE + path + '#blog', 'url': SITE + path, 'name': 'Nashville Luxury List Blog',
            'description': desc, 'inLanguage': 'en-US', 'author': L.AGENT_REF, 'publisher': {'@id': SITE + '/#brand'},
            'blogPost': [{'@type': 'BlogPosting', 'headline': b['title'], 'url': '%s/blog/%s/' % (SITE, b['slug']),
                          'datePublished': b['date'].isoformat()} for b in built]}
    graph = L.graph_base(path, 'Nashville Luxury List Blog', desc, crumbs, page_type='CollectionPage',
                         extra=[blog, item_list])
    graph[0]['dateModified'] = modified
    graph[0]['mainEntity'] = {'@id': SITE + path + '#blog'}
    og_image = newest['cover'] if newest and newest['cover'] else '/assets/images/neighborhoods/belle-meade.jpg'

    index = L.head(title, desc, path, og_image, graph, pixel_name='Blog')
    index += L.hero([('Home', '/'), ('Blog', None)], 'The Weekly Luxury List &middot; Blog',
                    'Market Insights &amp; <em>Luxury Home Roundups</em>',
                    'Every Friday, Jason Kloess of Compass publishes the Weekly Luxury List: the most compelling $1.5M+ homes across Nashville and Williamson County, including off-market and coming-soon properties, with a short note on the market. Past issues, neighborhood guides and buying and selling advice are all here.',
                    ['A new luxury home roundup every week',
                     'Off-market and coming-soon homes, first',
                     'Neighborhood guides and market notes',
                     'Free to subscribe, unsubscribe anytime'],
                    '/assets/images/neighborhoods/green-hills.jpg',
                    'Want each week&rsquo;s homes before they&rsquo;re posted here? Join the list, or talk to Jason about what you&rsquo;re looking for.',
                    updated='Updated %s &middot; By Jason Kloess, REALTOR&reg;, Compass' % (
                        datetime.fromisoformat(modified).strftime('%B %Y')))
    index += '''
<section class="ap-sec blog-index" aria-labelledby="posts-h">
  <div class="container">
    <div class="ap-head">
      <span class="eyebrow">Newest first</span>
      <h2 class="section-title" id="posts-h">Latest roundups &amp; articles</h2>
    </div>
    <div class="blog-grid">
%s
    </div>
  </div>
</section>''' % '\n'.join(cards)
    index += L.section('sub-h', 'The Weekly Luxury List', 'Get each week&rsquo;s homes in your inbox', alt=True,
                       lede='New listings, off-market opportunities and market notes from Jason, delivered every Friday. One email a week.',
                       body='    <p><a href="/newsletter/" class="btn btn-gold btn-lg">Subscribe to the Newsletter →</a></p>')
    index += L.section('more-h', 'Keep exploring', 'Go deeper on the market', body=L.areas([
        ('/market-report/', 'Data', 'Monthly Market Report', 'Dated luxury data for both counties.'),
        ('/neighborhoods/', 'Areas', 'Neighborhood Guides', 'Compare every luxury area.'),
        ('/newsletter/', 'Off-market', 'Off-Market Access', 'Private and pre-market homes, first.'),
        ('/faq/', 'Answers', 'Market FAQ', 'Prices and answers by neighborhood.'),
    ]))
    index += L.booking('')
    index += L.final_cta('Looking for something specific?', 'Tell Jason what you want and he&rsquo;ll send matching homes, including ones that never reach this list.')
    index += L.COMPLIANCE
    index += L.tail('blog')
    with open(os.path.join(ROOT, 'blog', 'index.html'), 'w') as f:
        f.write(index)


if __name__ == '__main__':
    main()
