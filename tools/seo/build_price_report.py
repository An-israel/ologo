"""
Price comparison: every live Ornis product against similar new items on Amazon UK, eBay UK and Shein UK.
Input : products.json export, members.txt (collection membership), tools/seo/market_prices.json (web research).
Output: docs/pricing/price-comparison.html (readable report) and docs/pricing/price-comparison.csv.
Run   : python3 -I tools/seo/build_price_report.py <products.json> <members.txt>
"""
import csv, html, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_product_seo import short_name, kind, COLLECTION_NAMES  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
market = json.loads((ROOT / 'tools/seo/market_prices.json').read_text())
checked = market['_checked']

RULES = [  # (keywords in lower-case name or type, group), first match wins
    (['supplement', 'gummies', 'shilajit', 'soft chews'], 'supplements'),
    (['straightening comb', 'straightener'], 'hot_comb'),
    (['brush', 'kabuki'], 'makeup_brushes'),
    (['trimmer'], 'nose_trimmer'),
    (['manicure', 'toothpick', 'beard comb', 'sponge', 'nail care', 'roller bottle'], 'grooming_tools'),
    (['lip', 'brow', 'palette'], 'lip_makeup'),
    (['hand cream', 'hand care'], 'hand_cream'),
    (['bb cream', 'foundation', 'serum', 'essence', 'skincare', 'cream', 'paste', 'herbal care', 'spray', 'deodorant'], 'face_skincare'),
    (['bonnet'], 'satin_bonnet'),
    (['robe', 'kimono'], 'satin_robe'),
    (['thermal'], 'thermal_set'),
    (['gloves'], 'fur_gloves'),
    (['socks'], 'christmas_socks'),
    (['headband'], 'christmas_headband'),
    (['brooch'], 'christmas_brooch'),
    (['beanie', 'hat'], 'christmas_hat'),
    (['santa cape', 'costume'], 'santa_costume'),
    (['wreath', 'night light', 'nativity', 'ornament', 'decoration'], 'christmas_decor'),
    (['christmas', 'meowy'], 'christmas_jumper'),
    (['leggings', 'lounge set', 'sweatshirt, plus', 'collared top and wide-leg'], 'leggings_lounge'),
    (['blazer'], 'blazer'),
    (['gilet', 'winter vest', "men's fleece-lined winter vest"], 'men_gilet'),
    (["men's thick hooded", 'leather coat'], 'men_jacket'),
    (["men's", 'corduroy trousers'], None),  # handled below by men's sub-rules
]
MEN = [(['jeans', 'shorts'], 'men_jeans'), (['trousers', 'pants'], 'men_trousers'), (['t-shirt', 'tee'], 'men_tee'), (['shirt jacket', 'shirt'], 'men_shirt'),
       (['t-shirt', 'tee'], 'men_tee'), (['sweater', 'cardigan', 'jumper'], 'men_knit'), (['jacket', 'coat'], 'men_jacket')]
KIDS = [(['jeans', 'joggers'], 'kids_joggers'), (['hoodie', 'tracksuit'], 'kids_tracksuit'), (['t-shirt', 'shorts'], 'kids_tee_shorts'),
        (['trench', 'dress'], 'girls_coat_dress'), (['jacket', 'bomber'], 'kids_jackets'), (['set', 'shirt'], 'girls_sets')]
WOMEN = [(['two-piece dress', 'lace'], 'women_two_piece_dress'), (['hoodie'], 'women_fleece_hoodie'),
         (['vest', 'tank'], 'women_knit_vest'), (['knitted dress', 't-shirt'], 'women_dress_top'),
         (['sweater', 'cardigan', 'pullover', 'knit'], 'women_knit_sweater')]

def group_for(name, ptype):
    n = name.lower()
    if n.startswith(('boys', 'girls', 'kids', 'teen')):
        for kws, g in KIDS:
            if any(k in n for k in kws):
                return g
        return 'girls_sets'
    for kws, g in RULES:
        if g and any(k in n for k in kws):
            return g
    if "men's" in n and not n.startswith("women"):
        for kws, g in MEN:
            if any(k in n for k in kws):
                return g
    if n.startswith('unisex') and 't-shirt' in n:
        return 'men_tee'
    for kws, g in WOMEN:
        if any(k in n for k in kws):
            return g
    return None

SITES = [('amazon', 'Amazon UK'), ('ebay', 'eBay UK'), ('shein', 'Shein UK')]

def fmt(r):
    lo, hi, _ = r
    if not lo and not hi:
        return 'listed, price not shown'
    return f'£{lo:.2f}' if lo == hi else f'£{lo:.2f} to £{hi:.2f}'

css = """
:root{--ink:#111827;--muted:#4B5563;--line:#E5E7EB;--brand:#047857;--deep:#064E3B;--bg:#FFFFFF;--soft:#F0FDF4;--warn:#B91C1C;--amber:#C2410C}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--ink:#F3F4F6;--muted:#9CA3AF;--line:#374151;--brand:#34D399;--deep:#A7F3D0;--bg:#0B1210;--soft:#10201A;--warn:#F87171;--amber:#FDBA74}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 Poppins,system-ui,sans-serif}
main{max-width:1180px;margin:0 auto;padding:24px 16px 64px}h1{font-size:2rem;margin:0 0 4px;color:var(--deep)}h2{margin-top:40px;color:var(--deep)}
.muted{color:var(--muted)}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:20px 0}
.card{border:1px solid var(--line);border-radius:14px;padding:14px;background:var(--soft)}.card b{display:block;font-size:1.6rem}
.table{overflow-x:auto;border:1px solid var(--line);border-radius:12px}table{border-collapse:collapse;width:100%;min-width:900px;font-size:.875rem}
th,td{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{background:var(--soft);position:sticky;top:0}
.v{font-weight:600;white-space:nowrap}.v0{color:var(--warn)}.v1{color:var(--amber)}.v2,.v3{color:var(--brand)}
td.num{white-space:nowrap}a{color:var(--brand)}li{margin:4px 0}
"""


def main():
    products = json.loads(Path(sys.argv[1]).read_text())['products']
    members = {}
    for line in Path(sys.argv[2]).read_text().splitlines():
        c, *hs = line.split()
        for h in hs:
            members.setdefault(h, []).append(c)
    rows = []
    for p in products:
        name = short_name(p)
        g = group_for(name, p['product_type'])
        m = market.get(g, {}) if g else {}
        price = min(float(v['price']) for v in p['variants'])
        found = [(label, m[key]) for key, label in SITES if key in m]
        highs = [r[1] for _, r in found if r[1]]
        lows = [r[0] for _, r in found if r[0]]
        if not highs:
            verdict, advice = 'Not compared', 'No close match found in this check.'
        else:
            top, bottom = max(highs), min(lows)
            if price > top * 1.25:
                verdict = 'Well above market'
                advice = f'Customers can find similar items for £{bottom:.2f} to £{top:.2f}. Consider pricing nearer £{top:.2f}, or explain what makes ours better (fabric, photos, faster delivery).'
            elif price > top:
                verdict = 'Above market'
                advice = f'Slightly above the £{top:.2f} top of the range. A price just under £{top:.2f} would compete, if the margin allows.'
            elif price >= bottom:
                verdict = 'In range'
                advice = 'Competitive. Keep the price and make the free delivery over £50 clear.'
            else:
                verdict = 'Below market'
                advice = 'Cheaper than similar listings. Check the margin covers the product cost, delivery and returns.'
        rows.append(dict(name=name, handle=p['handle'], collection=', '.join(COLLECTION_NAMES.get(c, c) for c in members.get(p['handle'], [])) or 'Not in a collection',
                         price=price, group=m.get('label', ''), found=found, verdict=verdict, advice=advice))

    order = {'Well above market': 0, 'Above market': 1, 'In range': 2, 'Below market': 3, 'Not compared': 4}
    rows.sort(key=lambda r: (r['collection'] == 'Not in a collection', r['collection'], order[r['verdict']], r['name']))
    out = ROOT / 'docs/pricing'
    out.mkdir(parents=True, exist_ok=True)

    with open(out / 'price-comparison.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Product', 'Collection', 'Ornis price', 'Compared with'] + [l for _, l in SITES] + ['Verdict', 'Advice', 'Handle'])
        for r in rows:
            site = {l: fmt(v) for l, v in r['found']}
            w.writerow([r['name'], r['collection'], f"£{r['price']:.2f}", r['group']] + [site.get(l, '') for _, l in SITES] + [r['verdict'], r['advice'], r['handle']])

    counts = {v: sum(r['verdict'] == v for r in rows) for v in order}
    sources = sorted({(m['label'], key, m[key][2]) for m in market.values() if isinstance(m, dict) for key, _ in SITES if key in m})
    h = [f'<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ornis Price Comparison</title><style>{css}</style></head><body><main>',
         '<h1>Ornis price comparison</h1>',
         f'<p class="muted">Every product in the shop ({len(rows)}) against similar new items on Amazon UK, eBay UK and Shein UK. Prices checked {checked} by web search. Marketplace prices change daily, so treat them as a guide.</p>',
         '<div class="cards">' + ''.join(f'<div class="card"><b>{n}</b>{html.escape(v)}</div>' for v, n in counts.items()) + '</div>',
         '<h2>What this tells us</h2><ul>',
         '<li><strong>Most clothing is priced above Amazon and Shein for similar items.</strong> Our prices include the supplier price plus a margin, and customers can see cheaper look-alikes in seconds. Where we are "well above market", either lower the price, or give a reason to pay more: better photos, real size charts, faster delivery and easy returns.</li>',
         '<li><strong>Christmas accessories and beauty tools show the biggest gaps.</strong> Hats, socks, brooches and brush sets sell for £3 to £15 elsewhere. Bundles (for example 3 hats or socks for a set price) are a better way to compete than cutting single prices.</li>',
         '<li><strong>Free delivery over £50 is our strongest lever.</strong> Most marketplace prices above add delivery or need a membership. Show "Free UK delivery over £50" on product pages and in the bag, and use the multi-buy discounts in the discounts plan.</li>',
         '<li><strong>Compare like with like before changing a price.</strong> Each row links to the market group it was compared with. Open the links, check material and quality, then decide.</li></ul>',
         '<h2>Every product</h2><div class="table"><table><thead><tr><th>Product</th><th>Collection</th><th>Ornis</th><th>Compared with</th>' + ''.join(f'<th>{l}</th>' for _, l in SITES) + '<th>Verdict</th><th>Advice</th></tr></thead><tbody>']
    for r in rows:
        site = {l: v for l, v in r['found']}
        cells = ''.join(f'<td class="num">' + (f'<a href="{html.escape(site[l][2])}" rel="noopener">{fmt(site[l])}</a>' if l in site else '<span class="muted">none found</span>') + '</td>' for _, l in SITES)
        h.append(f"<tr><td><a href=\"https://ornis.shop/products/{html.escape(r['handle'])}\">{html.escape(r['name'])}</a></td><td>{html.escape(r['collection'])}</td><td class=\"num\"><strong>£{r['price']:.2f}</strong></td><td>{html.escape(r['group'])}</td>{cells}<td class=\"v v{order[r['verdict']]}\">{r['verdict']}</td><td>{html.escape(r['advice'])}</td></tr>")
    h.append('</tbody></table></div><h2>Sources</h2><ul>')
    for label, key, url in sources:
        h.append(f'<li>{html.escape(label)}, {dict(SITES)[key]}: <a href="{html.escape(url)}" rel="noopener">{html.escape(url[:90])}</a></li>')
    h.append('</ul></main></body></html>')
    (out / 'price-comparison.html').write_text('\n'.join(h))
    print(counts, 'unmatched:', [r['name'] for r in rows if r['verdict'] == 'Not compared'])


if __name__ == '__main__':
    main()
