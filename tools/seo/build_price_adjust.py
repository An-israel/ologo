"""
New prices from the market check, following the owner's rule:
  * above market  -> bring the price down to the top of the Amazon UK / eBay UK band
  * in range      -> keep it if it already sits between Amazon UK and eBay UK, otherwise move it to the top of that band
  * below the band -> keep it (we never raise a price here)
  * no cut is bigger than 40% in one go, to protect the margin; those rows are marked so the owner can go lower
    once she has checked the supplier cost
The band is built from the middle of each site's price range in tools/seo/market_prices.json.
Shein is shown in the report but not used for the target, as the owner asked for Amazon and eBay.

Every variant keeps its size step: all variants of a product move by the same percentage, then round down to .99.
The import file also clears every "compare-at" price. Those were set by the supplier app at about twice the price
and were never charged, so showing them as a "was" price would mislead customers (and confuses Google Shopping).

Input : products.json export, members.txt
Output: docs/pricing/new-prices.html, docs/pricing/new-prices.csv (readable list),
        docs/pricing/shopify-price-import.csv (Shopify product import, overwrite matching handles)
Run   : python3 -I tools/seo/build_price_adjust.py <products.json> <members.txt>
"""
import csv, html, json, math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_product_seo import short_name, COLLECTION_NAMES  # noqa: E402
from build_price_report import group_for, market, checked, css  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MAX_CUT = 0.40  # never cut more than 40% in one go: dropship prices are often only about 2x the supplier cost


def mid(r):
    lo, hi, _ = r
    return (lo + hi) / 2 if (lo or hi) else None


def charm(v):
    """Round down to the nearest .99 (never below 0.99)."""
    return max(0.99, math.floor(v - 0.99 + 1e-9) + 0.99)


def band(m):
    points = [mid(m[k]) for k in ('amazon', 'ebay') if k in m and mid(m[k])]
    if not points:
        return None
    if len(points) == 1:  # only one of the two sites: use that site's own range
        k = 'amazon' if 'amazon' in m and mid(m['amazon']) else 'ebay'
        return m[k][0], m[k][1]
    return min(points), max(points)


def main():
    products = json.loads(Path(sys.argv[1]).read_text())['products']
    members = {}
    for line in Path(sys.argv[2]).read_text().splitlines():
        c, *hs = line.split()
        for h in hs:
            members.setdefault(h, []).append(c)

    rows, imp = [], []
    for p in products:
        name = short_name(p)
        g = group_for(name, p['product_type'])
        m = market.get(g, {}) if g else {}
        prices = [float(v['price']) for v in p['variants']]
        low, high = min(prices), max(prices)
        b = band(m) if m else None
        if not b:
            new_low, action = low, 'No Amazon or eBay match, kept'
        else:
            lo, hi = b
            if low > hi:
                new_low, action = charm(hi), 'Lowered to the top of the Amazon to eBay range'
                if new_low < low * (1 - MAX_CUT):
                    new_low, action = math.ceil(low * (1 - MAX_CUT) - 0.99) + 0.99, f'Lowered 40% (market top is £{hi:.2f}; go lower only if the supplier cost allows)'
            elif low >= lo:
                new_low, action = low, 'Already between Amazon and eBay, kept'
            else:
                new_low, action = low, 'Already below Amazon and eBay, kept'
        ratio = new_low / low
        new_prices = [round(math.ceil(v * ratio - 0.99 - 1e-9) + 0.99, 2) if ratio < 1 else v for v in prices]
        drop = 1 - ratio
        capped = action.startswith('Lowered 40%')
        rows.append(dict(name=name, handle=p['handle'], collection=', '.join(COLLECTION_NAMES.get(c, c) for c in members.get(p['handle'], [])) or 'Not in a collection',
                         group=m.get('label', ''), band=b, low=low, high=high, new_low=min(new_prices), new_high=max(new_prices),
                         action=action, drop=drop, check=capped))
        opts = [o['name'] for o in p['options']] or ['Title']
        for i, (v, np) in enumerate(zip(p['variants'], new_prices)):
            r = {'Handle': p['handle'], 'Title': p['title'] if i == 0 else ''}
            for n in (1, 2, 3):
                r[f'Option{n} Name'] = (opts[n - 1] if n <= len(opts) else '') if i == 0 else ''
                r[f'Option{n} Value'] = v.get(f'option{n}') or ''
            r.update({'Variant SKU': v.get('sku') or '', 'Variant Price': f'{np:.2f}', 'Variant Compare At Price': ''})
            imp.append(r)

    out = ROOT / 'docs/pricing'
    with open(out / 'shopify-price-import.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(imp[0]))
        w.writeheader()
        w.writerows(imp)

    rows.sort(key=lambda r: (-r['drop'], r['name']))
    money = lambda a, b: f'£{a:.2f}' if abs(a - b) < 0.005 else f'£{a:.2f} to £{b:.2f}'
    with open(out / 'new-prices.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Product', 'Collection', 'Old price', 'New price', 'Change', 'Amazon to eBay range', 'What changed', 'Still above market (capped at 40%)', 'Handle'])
        for r in rows:
            w.writerow([r['name'], r['collection'], money(r['low'], r['high']), money(r['new_low'], r['new_high']), f"-{r['drop']:.0%}" if r['drop'] else 'none',
                        money(*r['band']) if r['band'] else '', r['action'], 'yes' if r['check'] else '', r['handle']])

    changed = [r for r in rows if r['drop'] > 0]
    flagged = [r for r in rows if r['check']]
    h = [f'<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ornis New Prices</title><style>{css}.flag{{color:var(--warn);font-weight:600}}</style></head><body><main>',
         '<h1>Ornis new prices</h1>',
         f'<p class="muted">Rule: products above market come down to the top of the Amazon UK to eBay UK range; products already in range stay where they are. Market prices checked {checked}. No price goes up.</p>',
         '<div class="cards">'
         f'<div class="card"><b>{len(changed)}</b>prices lowered</div>'
         f'<div class="card"><b>{len(rows) - len(changed)}</b>kept as they are</div>'
         f'<div class="card"><b>{len(flagged)}</b>cut by 40% and still above market</div>'
         f'<div class="card"><b>{sum(len(p["variants"]) for p in products)}</b>"was" prices removed</div></div>',
         '<h2>Before you import</h2><ul>',
         '<li><strong>No price drops by more than 40% in one go.</strong> Some items (socks, brooches, makeup kits) sell for a few pounds elsewhere, and going that low could mean selling at a loss once the supplier cost and delivery are paid. Those rows are marked in red with the market price. Check the supplier cost and lower them further only if it still leaves a profit.</li>',
         '<li><strong>Check the cost on every lowered item.</strong> Open it in the supplier app (DSers, AutoDS or similar) and make sure the new price covers product cost, delivery and payment fees. If one does not, delete that product\'s rows from the import file and its price stays as it is.</li>',
         '<li><strong>The "was" prices go.</strong> The supplier app had set a "compare-at" price of about double on every item. They were never charged, so the shop already hides them; clearing them stops Google Shopping showing a fake sale.</li>',
         '<li><strong>Turn off automatic price updates in the supplier app</strong> before importing, or it may put the old prices back.</li>',
         '</ul><h2>Every product</h2><div class="table"><table><thead><tr><th>Product</th><th>Collection</th><th>Old price</th><th>New price</th><th>Change</th><th>Amazon to eBay</th><th>What changed</th></tr></thead><tbody>']
    for r in rows:
        h.append(f"<tr><td><a href=\"https://ornis.shop/products/{html.escape(r['handle'])}\">{html.escape(r['name'])}</a></td><td>{html.escape(r['collection'])}</td>"
                 f"<td class=\"num\">{money(r['low'], r['high'])}</td><td class=\"num\"><strong>{money(r['new_low'], r['new_high'])}</strong></td>"
                 f"<td class=\"num{' flag' if r['check'] else ''}\">{'-' + format(r['drop'], '.0%') if r['drop'] else 'none'}</td>"
                 f"<td class=\"num\">{money(*r['band']) if r['band'] else ''}</td><td>{html.escape(r['action'])}</td></tr>")
    h.append('</tbody></table></div></main></body></html>')
    (out / 'new-prices.html').write_text('\n'.join(h))
    print(len(changed), 'lowered,', len(flagged), 'flagged,', len(imp), 'import rows')


if __name__ == '__main__':
    main()
