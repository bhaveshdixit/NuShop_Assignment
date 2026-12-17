import json
from collections import Counter
import re
import sys
from pathlib import Path
from .config import ROOT, connect
from .normalize import normalized_product, normalized_variant

def parse_article(path):
    text = path.read_text(encoding='utf-8')
    parts = text.split('---', 2)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError(f'Invalid frontmatter: {path}')
    meta = {}
    for line in parts[1].strip().splitlines():
        key, value = line.split(':', 1)
        meta[key.strip()] = value.strip().strip('"\'')
    content = parts[2].strip()
    sections = []
    chunks = re.split(r'(?m)^##\s+(.+?)\s*$', content)
    if chunks[0].strip():
        sections.append((None, chunks[0].strip()))
    for i in range(1, len(chunks), 2):
        sections.append((chunks[i].strip(), chunks[i+1].strip()))
    return meta, sections

def slug(heading):
    value = re.sub(r'[^\w\s-]', '', heading.lower())
    return re.sub(r'\s+', '-', value.strip())

def ingest(conn):
    from psycopg.types.json import Jsonb
    catalog = json.loads((ROOT / 'data/catalog.json').read_text())
    articles = [parse_article(p) for p in sorted((ROOT / 'data/help_centre').glob('*.md'))]
    sku_counts = Counter(v['sku'] for p in catalog for v in p['variants'])
    ambiguous = {sku for sku, count in sku_counts.items() if count > 1}
    with conn.transaction():
        with conn.cursor() as cur:
            # Transactional snapshot replacement also removes records deleted upstream.
            cur.execute('DELETE FROM sections; DELETE FROM articles; DELETE FROM variants; DELETE FROM products')
            for p in catalog:
                facts, sources = normalized_product(p)
                cur.execute('INSERT INTO products VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                    (p['product_id'], p['title'], p.get('brand'), facts.get('category'), Jsonb(p.get('category_path', [])), Jsonb(p.get('attributes', {})), Jsonb(p.get('option_types', [])), p.get('description', ''), Jsonb(facts), Jsonb(sources)))
                for v in p['variants']:
                    if v['sku'] in ambiguous: continue
                    vf, vs = normalized_variant(p, v)
                    cur.execute('INSERT INTO variants VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                        (v['sku'], p['product_id'], Jsonb(v.get('options', {})), v.get('mrp'), v['price'], v['stock'], Jsonb(vf), Jsonb(vs)))
            for meta, sections in articles:
                cur.execute('INSERT INTO articles VALUES (%s,%s,%s,%s,%s,%s)', (meta['article_id'], meta['title'], meta['url'], meta['status'], int(meta['version']), meta['last_updated']))
                for i, (heading, body) in enumerate(sections):
                    url = meta['url'] + ('#' + slug(heading) if heading else '')
                    cur.execute('INSERT INTO sections (id,article_id,heading,url,body) VALUES (%s,%s,%s,%s,%s)', (f"{meta['article_id']}:{i}", meta['article_id'], heading, url, body))
    return len(catalog), sum(1 for p in catalog for v in p['variants'] if v['sku'] not in ambiguous), len(articles), len(ambiguous)

def migrate(conn):
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute('CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())')
            for path in sorted((ROOT / 'migrations').glob('*.sql')):
                cur.execute('SELECT 1 FROM schema_migrations WHERE version=%s', (path.name,))
                if not cur.fetchone():
                    cur.execute(path.read_text())
                    cur.execute('INSERT INTO schema_migrations (version) VALUES (%s)', (path.name,))

def main():
    try:
        with connect() as conn:
            migrate(conn)
            products, variants, articles, ambiguous = ingest(conn)
        print(f'Imported {products} products, {variants} variants, {articles} articles; excluded {ambiguous} duplicate SKUs with ambiguous records.')
    except Exception as exc:
        print(f'Import failed: {exc}', file=sys.stderr); sys.exit(1)
if __name__ == '__main__': main()
