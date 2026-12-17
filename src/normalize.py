import re

COLORS = ('off white', 'navy blue', 'light blue', 'dark blue', 'black', 'white', 'navy', 'blue', 'beige', 'maroon', 'mustard', 'green', 'red', 'pink', 'grey', 'gray', 'brown', 'yellow', 'olive', 'cream', 'teal', 'purple', 'orange')
MATERIALS = ('polyester blend', 'cotton blend', 'pure cotton', 'cotton', 'linen', 'polyester', 'chanderi', 'silk', 'rayon', 'viscose', 'georgette', 'denim')
CATEGORIES = {'shirt':'shirts', 'shirts':'shirts', 'trouser':'trousers', 'trousers':'trousers', 'kurta':'kurtas', 'kurtas':'kurtas', 'dress':'dresses', 'dresses':'dresses'}

def clean(value):
    return str(value).strip().lower()

def phrase_values(text, values):
    # Longest matches consume their spans, preventing "white" inside "off white".
    matches = []
    for value in sorted(values, key=len, reverse=True):
        for m in re.finditer(r'(?<!\w)' + re.escape(value) + r'(?!\w)', text, re.I):
            if not any(m.start() < end and start < m.end() for start, end, _ in matches):
                matches.append((m.start(), m.end(), value))
    return {v for _, _, v in matches}

def normalized_product(p):
    facts, sources = {}, {}
    paths = [clean(x) for x in p.get('category_path', []) if x]
    cats = {CATEGORIES[x] for x in paths if x in CATEGORIES}
    if not cats:
        cats = {CATEGORIES[x] for x in phrase_values(p['title'], CATEGORIES)}
        source = 'title'
    else:
        source = 'category_path'
    if len(cats) == 1:
        facts['category'] = next(iter(cats)); sources['category'] = source
    for k, v in p.get('attributes', {}).items():
        if isinstance(v, (str, int, float)):
            facts[k] = clean(v); sources[k] = 'attributes.' + k
    if 'material' not in facts:
        values = phrase_values(p['title'], MATERIALS)
        if len(values) == 1:
            facts['material'] = next(iter(values)); sources['material'] = 'title'
    return facts, sources

def normalized_variant(p, v):
    facts, sources = {}, {}
    for k, value in v.get('options', {}).items():
        key = 'color' if k.lower() in ('colour', 'color') else k.lower()
        facts[key] = clean(value); sources[key] = 'options.' + k
    # Only infer missing options for single-variant records: title-level details may
    # otherwise refer to the product as a whole rather than this particular SKU.
    if len(p['variants']) == 1:
        title = p['title']
        if 'color' not in facts:
            values = phrase_values(title, COLORS)
            if len(values) == 1:
                facts['color'] = next(iter(values)); sources['color'] = 'title'
        if 'size' not in facts:
            sizes = set(re.findall(r'(?<![A-Za-z])(?:XXXL|XXL|XL|XS|S|M|L)(?![A-Za-z])', title))
            if len(sizes) == 1:
                facts['size'] = next(iter(sizes)).lower(); sources['size'] = 'title'
    return facts, sources
