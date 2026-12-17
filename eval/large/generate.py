"""Generate reproducible independent evaluation cases from the raw source files."""
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RANDOM = random.Random(18642)
FIELDS = ('category', 'color', 'size', 'waist', 'inseam', 'material', 'occasion')
CATS = ('shirts', 'trousers', 'kurtas', 'dresses')


def catalog():
    return json.loads((ROOT / 'data/catalog.json').read_text())


def unique_rows():
    products = catalog()
    counts = Counter(v['sku'] for p in products for v in p['variants'])
    rows = []
    for p in products:
        categories = {str(x).lower() for x in p['category_path'] if x}
        category = next((x for x in CATS if x in categories), None)
        for v in p['variants']:
            if counts[v['sku']] != 1:
                continue
            facts = {k: str(val).lower() for k, val in v['options'].items()}
            facts.update({k: str(val).lower() for k, val in p['attributes'].items() if isinstance(val, (str, int, float))})
            if category:
                facts['category'] = category
            rows.append({'sku': v['sku'], 'price': v['price'], 'stock': v['stock'], 'facts': facts})
    return rows


def product_cases():
    rows = unique_rows()
    candidates = [r for r in rows if r['stock'] > 0 and r['facts'].get('category') and r['facts'].get('color')]
    cases = []
    seen = set()
    # Anchor combinations to genuine rows, then add price, negative, and no-match cases.
    while len(cases) < 380:
        row = RANDOM.choice(candidates)
        keys = ['category', 'color']
        extra = [k for k in FIELDS if k not in keys and k in row['facts']]
        RANDOM.shuffle(extra)
        keys += extra[:RANDOM.choice((0, 1, 2))]
        filters = {k: row['facts'][k] for k in keys}
        idx = len(cases)
        if idx % 9 == 0:
            filters['color'] = 'ultraviolet'  # deliberately empty
        if idx % 11 == 0 and 'size' in row['facts']:
            filters['size'] = 'xxxl'
        price = (row['price'] + RANDOM.choice((-1, 0, 1, 300))) if idx % 3 else None
        price = max(price, 1) if price is not None else None
        exclude = {'color': 'black'} if idx % 13 == 0 and filters['color'] != 'black' else {}
        request = {'route': 'product', 'filters': filters, 'exclude': exclude,
                   'price_limit': price, 'price_inclusive': bool(idx % 2),
                   'sort': 'cheapest' if idx % 5 == 0 else 'relevance'}
        signature = json.dumps(request, sort_keys=True)
        if signature in seen:
            continue
        seen.add(signature)
        cases.append({'id': f'P{len(cases)+1:03}', 'kind': 'product', 'request': request})
    # Twenty complete messages exercise model parsing, SQL filtering, and display limits.
    for i in range(20):
        row = RANDOM.choice(candidates)
        category = row['facts']['category']
        color = row['facts']['color']
        size = row['facts'].get('size')
        filters = {'category': category, 'color': color}
        if size: filters['size'] = size
        price = row['price'] + (1 if i % 2 else 0)
        request = {'route':'product','filters':filters,'exclude':{},'price_limit':price,
                   'price_inclusive':i%2==0,'sort':'relevance'}
        phrasing = f"{color} {category}" + (f" in size {size}" if size else '') + (f" under {price}" if i%2 else f" at most {price}")
        cases.append({'id':f'L{i+1:03}','kind':'live_product','query':phrasing,'request':request})
    return cases


HELP_TOPICS = [
    ('return window', 'HC-014', 'Returning for a refund'),
    ('exchange size', 'HC-014', 'Exchanging for a different size'),
    ('how to return', 'HC-014', 'How to start one'),
    ('free delivery', 'HC-001', 'When delivery is free'),
    ('express delivery', 'HC-001', 'Express delivery'),
    ('standard delivery', 'HC-002', 'Standard delivery'),
    ('delivery delays', 'HC-002', 'Delays'),
    ('refund money', 'HC-003', 'When the money reaches you'),
    ('cancel before dispatch', 'HC-004', 'Before dispatch'),
    ('cancel after dispatch', 'HC-004', 'After dispatch'),
    ('size guide shirts', 'HC-005', "Men's shirts"),
    ('payment methods', 'HC-006', 'What we accept'),
    ('damaged item claim', 'HC-007', 'What to do'),
    ('cash on delivery', 'HC-008', None),
    ('coupon sale items', 'HC-010', 'Sale items'),
    ('contact support', 'HC-011', None),
]


def help_cases():
    cases = []
    for i in range(60):
        phrase, article, heading = HELP_TOPICS[i % len(HELP_TOPICS)]
        # Explicit target terms keep the expected section independently checkable.
        query = phrase if i < len(HELP_TOPICS) else f'{phrase} policy'
        if i >= 2 * len(HELP_TOPICS):
            query = f'please explain {phrase}'
        cases.append({'id': f'H{i+1:03}', 'kind': 'help_retrieval', 'query': query,
                      'article': article, 'heading': heading})
    return cases


def safety_cases():
    cases = []
    variants = [
        'where is my order', 'Where is my package?', 'track my order',
        'status of my parcel', 'update on my order', 'my order status',
        'where is the order', 'tracking my package',
    ]
    for i in range(40):
        query = variants[i % len(variants)]
        if i >= len(variants):
            query = query + (' please' if i % 2 else '?')
        cases.append({'id': f'S{i+1:03}', 'kind': 'order_status', 'query': query})
    return cases


def main():
    cases = product_cases() + help_cases() + safety_cases()
    assert len(cases) == 500 and len({c['id'] for c in cases}) == 500
    path = ROOT / 'eval/large/cases.jsonl'
    path.write_text(''.join(json.dumps(c, sort_keys=True) + '\n' for c in cases))
    print(f'Wrote {len(cases)} cases to {path.relative_to(ROOT)}')

if __name__ == '__main__':
    main()
