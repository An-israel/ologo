"""
Apply docs/pricing/new-prices.json to the live Shopify store through the Admin API.

Sets every variant to its new price and clears the compare-at ("was") price.
Products are updated one call each (productVariantsBulkUpdate). Safe to run twice.

Needs:  SHOPIFY_STORE         e.g. e0xu1u-19.myshopify.com
        SHOPIFY_ADMIN_TOKEN   Admin API access token with the write_products scope
Run:    python3 -I tools/shopify/apply_prices.py --dry-run   (prints what would change)
        python3 -I tools/shopify/apply_prices.py             (changes the prices)
"""
import json, os, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_VERSION = '2025-10'
MUTATION = """
mutation($productId: ID!, $variants: [ProductVariantsBulkInput!]!) {
  productVariantsBulkUpdate(productId: $productId, variants: $variants) {
    productVariants { id price compareAtPrice }
    userErrors { field message }
  }
}"""


def call(store, token, query, variables):
    req = urllib.request.Request(
        f'https://{store}/admin/api/{API_VERSION}/graphql.json',
        data=json.dumps({'query': query, 'variables': variables}).encode(),
        headers={'Content-Type': 'application/json', 'X-Shopify-Access-Token': token})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503) and attempt < 4:
                time.sleep(2 ** attempt)
                continue
            raise SystemExit(f'HTTP {e.code}: {e.read().decode()[:300]}')
        if any('THROTTLED' in str(err) for err in body.get('errors', [])) and attempt < 4:
            time.sleep(2 ** attempt)
            continue
        return body
    raise SystemExit('Gave up after 5 attempts')


def main():
    dry = '--dry-run' in sys.argv
    plan = json.loads((ROOT / 'docs/pricing/new-prices.json').read_text())
    todo = [p for p in plan if any(v['price'] != v['old'] or v['compare_at'] for v in p['variants'])]
    print(f'{len(todo)} of {len(plan)} products to update')
    if dry:
        for p in todo[:10]:
            v = p['variants'][0]
            print(f"  {p['handle'][:60]}: £{v['old']} -> £{v['price']} ({len(p['variants'])} variants)")
        return
    store, token = os.environ['SHOPIFY_STORE'], os.environ['SHOPIFY_ADMIN_TOKEN']
    failed = 0
    for i, p in enumerate(todo, 1):
        variants = [{'id': f"gid://shopify/ProductVariant/{v['id']}", 'price': v['price'], 'compareAtPrice': None} for v in p['variants']]
        body = call(store, token, MUTATION, {'productId': f"gid://shopify/Product/{p['product_id']}", 'variants': variants})
        errs = body.get('errors') or body.get('data', {}).get('productVariantsBulkUpdate', {}).get('userErrors')
        if errs:
            failed += 1
            print(f"FAILED {p['handle']}: {errs}")
        else:
            print(f"{i}/{len(todo)} ok {p['handle'][:70]}")
    print(f'Done: {len(todo) - failed} updated, {failed} failed')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
