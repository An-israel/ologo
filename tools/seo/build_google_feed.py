"""
Google Merchant Center supplemental feed for Ornis.

Fixes the usual reasons Shopify products are "limited" or not shown on Google:
no brand, no barcode (GTIN) flag, no Google category, and missing age group / gender on clothing.
It also gives each item a clean, readable title instead of the long supplier title, and keeps
cosmetics and supplements out of Google until they meet UK rules (UK Responsible Person and SCPN notification).

Item IDs follow the Shopify Google & YouTube app format: shopify_GB_<product id>_<variant id>.

Input : products.json export
Output: docs/google/supplemental-feed.tsv
Run   : python3 -I tools/seo/build_google_feed.py <products.json>
"""
import csv, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_product_seo import short_name  # noqa: E402
from build_price_report import group_for  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
COUNTRY = 'GB'

CATEGORY = {  # Google product taxonomy paths (English)
    'kids_tee_shorts': 'Apparel & Accessories > Clothing > Outfit Sets',
    'kids_tracksuit': 'Apparel & Accessories > Clothing > Outfit Sets',
    'girls_sets': 'Apparel & Accessories > Clothing > Outfit Sets',
    'kids_jackets': 'Apparel & Accessories > Clothing > Outerwear > Coats & Jackets',
    'kids_joggers': 'Apparel & Accessories > Clothing > Pants',
    'girls_coat_dress': 'Apparel & Accessories > Clothing > Outerwear > Coats & Jackets',
    'men_knit': 'Apparel & Accessories > Clothing > Shirts & Tops',
    'men_tee': 'Apparel & Accessories > Clothing > Shirts & Tops',
    'men_shirt': 'Apparel & Accessories > Clothing > Shirts & Tops',
    'men_trousers': 'Apparel & Accessories > Clothing > Pants',
    'men_jeans': 'Apparel & Accessories > Clothing > Pants',
    'men_jacket': 'Apparel & Accessories > Clothing > Outerwear > Coats & Jackets',
    'men_gilet': 'Apparel & Accessories > Clothing > Outerwear > Vests',
    'blazer': 'Apparel & Accessories > Clothing > Suits',
    'women_knit_vest': 'Apparel & Accessories > Clothing > Outerwear > Vests',
    'women_knit_sweater': 'Apparel & Accessories > Clothing > Shirts & Tops',
    'women_fleece_hoodie': 'Apparel & Accessories > Clothing > Activewear',
    'women_two_piece_dress': 'Apparel & Accessories > Clothing > Dresses',
    'women_dress_top': 'Apparel & Accessories > Clothing > Shirts & Tops',
    'leggings_lounge': 'Apparel & Accessories > Clothing > Sleepwear & Loungewear',
    'satin_robe': 'Apparel & Accessories > Clothing > Sleepwear & Loungewear > Robes',
    'thermal_set': 'Apparel & Accessories > Clothing > Underwear & Socks > Long Johns',
    'satin_bonnet': 'Apparel & Accessories > Clothing Accessories > Hats',
    'christmas_jumper': 'Apparel & Accessories > Clothing > Shirts & Tops',
    'christmas_hat': 'Apparel & Accessories > Clothing Accessories > Hats',
    'christmas_headband': 'Apparel & Accessories > Clothing Accessories > Hair Accessories > Headbands',
    'christmas_brooch': 'Apparel & Accessories > Jewelry > Brooches & Lapel Pins',
    'christmas_socks': 'Apparel & Accessories > Clothing > Underwear & Socks > Socks',
    'fur_gloves': 'Apparel & Accessories > Clothing Accessories > Gloves & Mittens',
    'santa_costume': 'Apparel & Accessories > Costumes & Accessories > Costumes',
    'christmas_decor': 'Home & Garden > Decor > Seasonal & Holiday Decorations',
    'makeup_brushes': 'Health & Beauty > Personal Care > Cosmetics > Cosmetic Tools > Makeup Tools > Makeup Brushes',
    'nose_trimmer': 'Health & Beauty > Personal Care > Shaving & Grooming > Hair Clippers & Trimmers',
    'hot_comb': 'Health & Beauty > Personal Care > Hair Care > Hair Styling Tools > Hair Straighteners',
    'grooming_tools': 'Health & Beauty > Personal Care',
    'face_skincare': 'Health & Beauty > Personal Care > Cosmetics > Skin Care',
    'hand_cream': 'Health & Beauty > Personal Care > Cosmetics > Skin Care > Lotion & Moisturizer',
    'lip_makeup': 'Health & Beauty > Personal Care > Cosmetics > Makeup',
    'supplements': 'Health & Beauty > Health Care > Fitness & Nutrition > Vitamins & Supplements',
}
APPAREL_GROUPS = {g for g, c in CATEGORY.items() if c.startswith('Apparel')}
HOLD_BACK = {'face_skincare', 'hand_cream', 'lip_makeup', 'supplements'}  # cosmetics and supplements: UK rules first


def who(name):
    n = name.lower()
    if n.startswith(('boys', "boys'", 'teen boys')):
        return 'kids', 'male'
    if n.startswith(('girls', "girls'", 'teen girls')):
        return 'kids', 'female'
    if n.startswith(('kids', 'teen', 'children')):
        return 'kids', 'unisex'
    if n.startswith(("women", 'ladies')):
        return 'adult', 'female'
    if n.startswith(("men's", 'men ')):
        return 'adult', 'male'
    return 'adult', 'unisex'


def main():
    products = json.loads(Path(sys.argv[1]).read_text())['products']
    out = ROOT / 'docs/google'
    out.mkdir(parents=True, exist_ok=True)
    cols = ['id', 'title', 'brand', 'identifier_exists', 'condition', 'google_product_category', 'product_type',
            'age_group', 'gender', 'excluded_destination']
    n_rows = held = 0
    with open(out / 'supplemental-feed.tsv', 'w', newline='') as f:
        w = csv.writer(f, delimiter='\t')
        w.writerow(cols)
        for p in products:
            name = short_name(p)
            g = group_for(name, p['product_type'])
            age, gender = who(name)
            apparel = g in APPAREL_GROUPS
            hold = g in HOLD_BACK
            held += hold
            for v in p['variants']:
                bits = [v.get(f'option{i}') for i in (1, 2, 3)]
                extra = ', '.join(b for b in bits if b and b != 'Default Title' and not b.isdigit())  # supplier colours are often just 1, 2, 3
                title = f'Ornis {name}' + (f' - {extra}' if extra else '')
                w.writerow([f'shopify_{COUNTRY}_{p["id"]}_{v["id"]}', title[:150], 'Ornis', 'no', 'new', CATEGORY.get(g, ''),
                            p['product_type'] or '', age if apparel else '', gender if apparel else '',
                            'Shopping_ads,Free_listings' if hold else ''])
                n_rows += 1
    print(n_rows, 'feed rows,', held, 'products held back (cosmetics and supplements)')


if __name__ == '__main__':
    main()
