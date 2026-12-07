"""
Builds per-product SEO and AEO copy for every live Ornis product, from the product's own data only
(title, options, prices and the supplier specification), so no fact is invented.

Input : a /products.json export (public storefront JSON), path given as the first argument.
Output: theme/snippets/product-seo-1.liquid and product-seo-2.liquid (used by the theme),
        templates/product-seo-import.csv (optional Shopify import that makes the copy permanent in admin),
        docs/seo/product-seo.md (review list).
Run   : python3 -I tools/seo/build_product_seo.py <products.json> [members.txt]
Rules : British English, no em or en dashes in customer copy, title 60 characters or fewer,
        meta description 155 or fewer, no health or performance claims.
"""
import csv, html, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(sys.argv[1])
MEMBERS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
FREE_OVER = 50
RETURNS_DAYS = 14
PROCESSING = 3

COLLECTION_NAMES = {
    'womens-fashion': "Women's Fashion", 'personal-care': "Men's Fashion", 'health-care': "Children's Fashion",
    'christmas-accessories': 'Christmas Accessories', 'beauty-example-products': 'Beauty and Wellness',
    'fashion-and-apparel': 'Fashion and Apparel',
}

# Short names for titles that are still raw supplier text (matched by handle prefix).
MANUAL_NAMES = {
    'teen-boys-basketball-player': "Teen Boys' Basketball Print T-Shirt and Shorts Set",
    'kids-girls-clothing-sets-2026': "Girls' Long-Sleeve Top and Plaid Wide-Leg Trousers Set",
    'autumn-fashion-knitted-pullover': "Women's Loose Knit Pullover with Asymmetric Hem",
    'autumn-new-women-s-floral-decoration': "Women's Floral Button-Up Knit Vest",
    'autumn-new-women-t-shirt': "Women's Slim-Fit Long-Sleeve Scoop-Neck T-Shirt",
    'autumn-new-commuter-women-solid-color-outerwear-round-neck-lace-splicing-dress-two-piece-set-1': "Women's Lace-Trim Two-Piece Dress Set",
    'women-s-thermal-underwear': "Women's Seamless Thermal Underwear Set",
    'womens-thermal-underwear': "Women's Seamless Thermal Underwear Set",
    'autumn-elegant-women-pajamas': "Women's Belted V-Neck Satin Robe",
    'autumn-winter-women-s-sweater': "Women's Loose Round-Neck Knit Cardigan",
    'autumn-winter-womens-sweater': "Women's Loose Round-Neck Knit Cardigan",
    'autumn-women-solid-color-vest': "Women's Sleeveless V-Neck Vest Jacket",
    'women-s-knitted-vest-with-a-polo': "Women's Polo Collar Knit Vest with Contrast Piping",
    'womens-knitted-vest-with-a-polo': "Women's Polo Collar Knit Vest with Contrast Piping",
    'autumn-women-plaid-hoodie': "Women's Plaid Fleece Zip-Up Hoodie",
    'autumn-and-winter-wear-new-semi-turtleneck': "Women's Semi-Turtleneck Knit Sweater",
    'fashion-women-knitted-vest': "Women's Half High-Neck Knit Tank Top",
    'new-women-solid-fashion-knitted-tops': "Women's Embroidered Y2K Knit Cardigan",
    'fashionable-white-knitted-sweater': "Women's White Knit Sweater",
    'high-waisted-tie-dye': 'High-Waisted Tie-Dye Seamless Leggings',
    'contrast-bow-detail': 'Contrast Bow Top and Trousers Lounge Set',
    'full-size-waffle-knit': 'Waffle Knit Crew Neck Sweatshirt, Plus Sizes',
    'ribbed-knit-collared-top': 'Ribbed Knit Collared Top and Wide-Leg Trousers Set',
}
NAME_FIXES = {'High-light brightening repair paste': 'Brightening Repair Paste', '24 branch brushes makeup brush': '24-Piece Makeup Brush Set'}
BRITISH = [(r'\bColorful\b', 'Colourful'), (r'\bColor\b', 'Colour'), (r'\bcolor\b', 'colour'), (r'\bCozy\b', 'Cosy'), (r'\bcozy\b', 'cosy'),
           (r'\bPants\b', 'Trousers'), (r'\bpants\b', 'trousers'), (r'\bFlavor\b', 'Flavour'), (r'\bMoisturizing\b', 'Moisturising')]

SPEC_KEYS = ['Age Range', 'Brand Name', 'CN', 'Choice', 'Closure Type', 'Collar', 'Craft of Weaving', 'Department Name', 'Fit Type', 'Fit',
    'Gender', 'High-concerned chemical', 'Item Type', 'Material', 'Model Number', 'Origin', 'Pattern Type', 'Rope Position and Size',
    'Rope Type', 'Season', 'Style', 'Thickness', 'Widget Type', 'whether full opening', 'Waist Type', 'Wash', 'Sleeve Length(cm)',
    'Sleeve Style', 'Outerwear Type', 'Decoration', 'Fabric Type', 'Applicable Scene', 'Place Of Origin', 'Release Date', 'Clothing Length',
    'Dresses Length', 'Silhouette', 'Neckline', 'Elasticity', 'Type', 'Function', 'Gloves Length', 'Item name', 'Package', 'Size',
    'Occasion', 'Voltage', 'Color', 'Hooded', 'Lining Material', 'Filling', 'Pant Style', 'Length', 'Front Style', 'Feature',
    'NET WT', 'Use', 'Skin Type', 'Formulation', 'Number of Pieces', 'Period After Opening', 'Shelf Life', 'Power Source',
    'Max. temperature', 'Min. temperature', 'Applicable hair', 'Is Battery Included', 'Battery Type', 'Charging Time', 'Usage Time',
    'Bristle Material', 'Handle Material', 'Quantity', 'Pieces', 'Ingredient', 'Benefit', 'Country/Region of Manufacture',
    'Date of Manufacture', 'Rope length（0-99cm）', 'is_customized', 'size_info', 'Applicable Age', 'Applicable Season', 'Thickness of Fabric',
    'Model', 'Theme', 'Shape', 'Metals Type', 'Fine or Fashion', 'Jewelry Type', 'Compatibility', 'Light Source', 'Power', 'Is Electric',
    'Seasonal', 'Category', 'Product Type', 'Weight']

def text(h):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h or ''))).strip()

def parse_specs(t):
    if 'SPECIFICATIONS' not in t and 'High-concerned chemical' not in t:
        return {}
    keys = sorted(SPEC_KEYS, key=len, reverse=True)
    pat = re.compile(r'(?<![A-Za-z])(' + '|'.join(re.escape(k) for k in keys) + r')\s*:\s*')
    found = list(pat.finditer(t))
    specs = {}
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(t)
        val = t[m.end():end].strip(' ;,')
        specs.setdefault(m.group(1), val[:160])
    return specs

def nice(v):
    v = v.replace('&amp;', '&').strip()
    if not v or v.lower() in ('none', 'no', 'other', 'others', '0', 'yes', 'as picture show'):
        return ''
    parts = [p.strip() for p in v.split(',') if p.strip()]
    parts = [p.capitalize() if p.isupper() or p.islower() else p for p in parts]
    out = ' and '.join(parts[:3]) if len(parts) <= 3 else ', '.join(parts[:3])
    for a, b in BRITISH:
        out = re.sub(a, b, out)
    return out

def no_dashes(s):
    return s.replace('—', ',').replace('–', ',').replace(' , ', ', ')

def short_name(p):
    for prefix, name in MANUAL_NAMES.items():
        if p['handle'].startswith(prefix):
            return name
    t = NAME_FIXES.get(p['title'], p['title'])
    t = re.split(r'\s[–—-]\s', t)[0].strip()
    t = t.replace('’', "'").replace('“', '"').replace('”', '"')
    for a, b in BRITISH:
        t = re.sub(a, b, t)
    if len(t) > 52:
        t = t[:52].rsplit(' ', 1)[0]
    return t

def kind(p):
    ty = p['product_type'] or ''
    if ty.startswith('Wellness'):
        return 'supplement'
    if ty.startswith('Beauty') or ty.startswith('Personal Car'):
        return 'beauty'
    if ty.startswith('Christmas'):
        return 'christmas'
    return 'clothing'

SIZE_ORDER = ['XXS', 'XS', 'S', 'M', 'L', 'XL', 'XXL', '2XL', 'XXXL', '3XL', '4XL', '5XL', '6XL']

def size_key(v):
    u = v.upper().strip()
    if u in SIZE_ORDER:
        return (0, SIZE_ORDER.index(u))
    n = re.findall(r'\d+', v)
    return (1, int(n[0])) if n else (2, 0)

def options(p):
    sizes, colours, other = [], [], []
    for o in p['options']:
        n = o['name'].lower()
        vals = [v for v in o['values'] if v and v.lower() not in ('default title',)]
        if 'size' in n:
            sizes = sorted(vals, key=size_key)
        elif 'colo' in n:
            colours = vals
        elif vals:
            other.append((o['name'], vals))
    return sizes, colours, other

def readable_colours(colours):
    named = [c for c in colours if re.fullmatch(r"[A-Za-z][A-Za-z '&-]{2,20}", c) and not re.fullmatch(r'(?i)(colou?r|style|type)\s*\w*', c)]
    return [c[:1].upper() + c[1:] for c in named] if len(named) == len(colours) else []

def price_range(p):
    prices = sorted(float(v['price']) for v in p['variants'])
    return prices[0], prices[-1]

def money(x):
    return f'£{x:.2f}'

def size_text(sizes):
    if not sizes:
        return ''
    if len(sizes) == 1:
        return 'one size' if sizes[0].lower() in ('free', 'one size', 'free size') else f'size {sizes[0]}'
    return f'sizes {sizes[0]} to {sizes[-1]}'

def build(p, collections):
    k = kind(p)
    name = no_dashes(short_name(p))
    body = text(p['body_html'])
    specs = parse_specs(body)
    sizes, colours, other = options(p)
    named = readable_colours(colours)
    lo, hi = price_range(p)
    price = money(lo) if lo == hi else f'from {money(lo)}'
    material = nice(specs.get('Material', '') or specs.get('Fabric Type', ''))
    season = nice(specs.get('Season', ''))
    style = nice(specs.get('Style', ''))
    fit = nice(specs.get('Fit Type', '') or '')
    pattern = nice(specs.get('Pattern Type', ''))
    collar = nice(specs.get('Collar', '') or specs.get('Neckline', '')).replace('O-neck', 'Round neck').replace('O-Neck', 'Round neck')
    sleeve = nice(specs.get('Sleeve Length(cm)', '')).replace('Full sleeve', 'Long sleeves').replace('Full', 'Long sleeves')
    closure = nice(specs.get('Closure Type', ''))
    thickness = nice(specs.get('Thickness', ''))
    age = nice(specs.get('Age Range', ''))
    net = nice(specs.get('NET WT', ''))

    # Title: name plus a useful qualifier, then the brand, within 60 characters.
    title = name
    for extra in ([f' in {material}'] if material and k == 'clothing' and material.lower() not in name.lower() else []) + ['']:
        cand = f'{name}{extra} | Ornis'
        if len(cand) <= 60:
            title = cand
            break
    else:
        title = name[:60]
    if len(title) > 60:
        title = name if len(name) <= 60 else name[:57].rsplit(' ', 1)[0]

    # Meta description: facts first, then the store promise.
    bits = []
    if colours:
        bits.append(f'{len(colours)} colour' + ('s' if len(colours) > 1 else ''))
    st = size_text(sizes)
    if st:
        bits.append(st)
    if material and k == 'clothing':
        bits.append(material.lower())
    if net:
        bits.append(net)
    lead = f'{name}' + (f', {", ".join(bits)}' if bits else '') + f'. {price.capitalize() if price.startswith("from") else price} at Ornis.'
    tail = f' Free UK delivery over £{FREE_OVER}, {RETURNS_DAYS}-day returns.'
    meta = lead + tail
    if len(meta) > 155:
        meta = (f'{name}. {price.capitalize() if price.startswith("from") else price} at Ornis.' + tail)
    if len(meta) > 155:
        meta = meta[:152].rsplit(' ', 1)[0] + '.'
    meta = no_dashes(meta)

    # Description: only for spec-dump products; others keep their own admin description.
    desc = ''
    if specs:
        facts = []
        if material: facts.append(('Material', material))
        if fit: facts.append(('Fit', fit))
        if collar: facts.append(('Neckline', collar))
        if sleeve: facts.append(('Sleeves', sleeve))
        if closure: facts.append(('Fastening', closure))
        if pattern: facts.append(('Pattern', pattern))
        if thickness: facts.append(('Weight', thickness))
        if season: facts.append(('Season', season))
        if style: facts.append(('Style', style))
        if age and not sizes: facts.append(('Age range', age))
        if net: facts.append(('Size', net))
        intro = f'The {name} from Ornis'
        if k == 'clothing':
            what = []
            if style: what.append(style.lower())
            sentence = intro + (f' is a {", ".join(what)} piece' if what else ' is an easy everyday piece')
            if season: sentence += f' made for {season.lower().replace(" and ", " and ")}'
            sentence += '.'
            if material: sentence += f' It is made from {material.lower()}'
            if material and fit: sentence += f' with a {fit.lower()} fit.'
            elif material: sentence += '.'
            elif fit: sentence += f' It has a {fit.lower()} fit.'
        elif k == 'christmas':
            sentence = intro + ' is a festive pick for the Christmas season, whether you keep it or give it as a gift.'
            if material: sentence += f' It is made from {material.lower()}.'
        else:
            sentence = intro + '.' + (f' Made from {material.lower()}.' if material else '')
        choice = []
        if colours: choice.append(f'{len(colours)} colour' + ('s' if len(colours) > 1 else '') + (f' ({", ".join(named)})' if named and len(named) <= 6 else ''))
        if st: choice.append(st)
        p2 = f'Choose from {" and ".join(choice)}.' if choice else ''
        if sizes and k == 'clothing':
            p2 += ' Check the size chart in the photos before you order, as sizes can differ from other shops.'
        ul = ''.join(f'<li><strong>{html.escape(a)}:</strong> {html.escape(b)}</li>' for a, b in facts)
        desc = f'<p>{html.escape(no_dashes(sentence))}</p>'
        if p2: desc += f'<p>{html.escape(p2.strip())}</p>'
        if ul: desc += f'<h3>Key details</h3><ul>{ul}</ul>'
        desc += (f'<h3>Delivery and returns</h3><p>Orders are prepared within {PROCESSING} working days and sent with tracking. '
                 f'Standard UK delivery is free on orders over £{FREE_OVER}. ')
        desc += ('Unopened items can be returned within 14 days.</p>' if k in ('beauty', 'supplement')
                 else f'Changed your mind? You have {RETURNS_DAYS} days to return it.</p>')

    # Questions and answers (shown on the page and as FAQPage structured data).
    faq = []
    if sizes and len(sizes) > 1:
        faq.append((f'What sizes are available for the {name}?', f'Sizes available: {", ".join(sizes[:-1])} and {sizes[-1]}. Check the size chart in the product photos before you order.'))
    if colours and len(colours) > 1:
        faq.append(('How many colours are there?', f'There are {len(colours)} colours' + (f': {", ".join(named[:-1])} and {named[-1]}.' if named else '. Each option is shown in the photos.')))
    if material and k in ('clothing', 'christmas'):
        faq.append((f'What material is used for the {name}?', f'The supplier lists the material as {material.lower()}.'))
    for oname, vals in other[:1]:
        if len(vals) > 1:
            faq.append((f'What {oname.lower()} options are there?', f'You can choose {", ".join(vals[:-1])} or {vals[-1]}.'))
    faq.append(('How long does delivery take?', f'We prepare your order within {PROCESSING} working days and email you a tracking link when it ships. Standard UK delivery is free on orders over £{FREE_OVER}.'))
    if k in ('beauty', 'supplement'):
        faq.append(('Can I return it?', 'For hygiene reasons we can only take back unopened items, within 14 days of delivery. If it arrives faulty or damaged, contact us and we will put it right.'))
    else:
        faq.append(('Can I return it?', f'Yes. You can return {"unworn" if k == "clothing" else "unused"} items within {RETURNS_DAYS} days of delivery. Contact us with your order number to start a return.'))
    faq = [(no_dashes(q), no_dashes(a)) for q, a in faq]
    cols = [COLLECTION_NAMES.get(c, c) for c in collections]
    return dict(handle=p['handle'], name=name, title=no_dashes(title), meta=meta, desc=no_dashes(desc), faq=faq, kind=k,
                collections=cols, price=lo, spec_dump=bool(specs), original_title=p['title'])

def liquid_escape(s):
    return s.replace('{%', '{ %').replace('{{', '{ {')

def main():
    products = json.loads(SRC.read_text())['products']
    members = {}
    if MEMBERS and MEMBERS.exists():
        for line in MEMBERS.read_text().splitlines():
            c, *hs = line.split()
            for h in hs:
                members.setdefault(h, []).append(c)
    rows = [build(p, members.get(p['handle'], [])) for p in products]

    # Theme snippets, split in two to keep each file small.
    groups = {1: [], 2: []}
    for r in rows:
        groups[1 if r['handle'][0] in 'abcdefghijkl' else 2].append(r)
    for n, rs in groups.items():
        out = ['{%- comment -%}', '  Generated by tools/seo/build_product_seo.py from the live product data. Do not edit by hand.',
               "  Parts: title, meta, description (HTML, only for products whose admin description is a supplier spec list), faq (Question::Answer;;...)",
               '{%- endcomment -%}', '{%- case handle -%}']
        for r in rs:
            faq = ';;'.join(f'{q}::{a}' for q, a in r['faq'])
            out.append(f"  {{%- when '{r['handle']}' -%}}{{%- case part -%}}"
                       f"{{%- when 'title' -%}}{liquid_escape(html.escape(r['title'], quote=False))}"
                       f"{{%- when 'meta' -%}}{liquid_escape(html.escape(r['meta'], quote=False))}"
                       f"{{%- when 'description' -%}}{liquid_escape(r['desc'])}"
                       f"{{%- when 'faq' -%}}{liquid_escape(html.escape(faq, quote=False))}"
                       f"{{%- endcase -%}}")
        out.append('{%- endcase -%}')
        (ROOT / f'theme/snippets/product-seo-{n}.liquid').write_text('\n'.join(out) + '\n')

    # Optional Shopify import: makes the copy permanent in admin (Products > Import, overwrite).
    with open(ROOT / 'templates/product-seo-import.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Handle', 'Title', 'Body (HTML)', 'SEO Title', 'SEO Description'])
        for r, p in zip(rows, products):
            w.writerow([r['handle'], r['name'], r['desc'] or p['body_html'], r['title'], r['meta']])

    # Review document.
    lines = ['# Product SEO and AEO copy', '',
             f'Generated from the live catalogue ({len(rows)} products) by `tools/seo/build_product_seo.py`. '
             'Every fact comes from the product itself: its options, price and the supplier specification. Nothing is invented.', '',
             '## How it reaches the shop', '',
             '- **Already live through the theme.** Each product page uses the SEO title and meta description below, shows the questions and answers, and adds them to Google as FAQ structured data. Products whose description was a raw supplier spec list now show a clean written description instead.',
             '- **Optional, to make it permanent in Shopify admin:** Products > Import > `templates/product-seo-import.csv`, tick "Overwrite products with matching handles". The theme then reads the same text from admin.',
             '- Products with a hand-written description keep it. Only the spec-list ones get the new description.', '',
             '## Points for the owner', '',
             f'- {sum(r["kind"] == "supplement" for r in rows)} wellness supplements and {sum(r["kind"] == "beauty" for r in rows)} beauty and personal care items are listed. UK law requires a UK Responsible Person and SCPN notification for cosmetics, and food supplements must follow UK labelling and claims rules. The copy below makes no health claims. Check these products before promoting them.',
             '- Some products are duplicates of each other (for example the women\'s knitwear listed twice, once with the old supplier title). Hide the older copy to avoid two pages competing in Google.',
             '', '## Every product', '']
    for r in rows:
        lines.append(f"### {r['name']}")
        lines.append('')
        lines.append(f"- Handle: `{r['handle']}`" + (f" · Collection: {', '.join(r['collections'])}" if r['collections'] else ' · Not in a collection'))
        lines.append(f"- SEO title ({len(r['title'])}): {r['title']}")
        lines.append(f"- Meta description ({len(r['meta'])}): {r['meta']}")
        lines.append(f"- Description: {'new, written from the spec list' if r['spec_dump'] else 'keeps the existing admin description'}")
        lines.append('- Questions and answers:')
        for q, a in r['faq']:
            lines.append(f'  - **{q}** {a}')
        lines.append('')
    (ROOT / 'docs/seo/product-seo.md').write_text('\n'.join(lines))

    bad = [r['handle'] for r in rows if len(r['title']) > 60 or len(r['meta']) > 155 or '—' in r['meta'] + r['desc'] + r['title']]
    print(f"{len(rows)} products, {sum(r['spec_dump'] for r in rows)} new descriptions, problems: {bad}")
    sizes = [(ROOT / f'theme/snippets/product-seo-{n}.liquid').stat().st_size for n in (1, 2)]
    print('snippet sizes', sizes)

if __name__ == '__main__':
    main()
