"""One case per fresh process. The oracle reads source data, not the database."""
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.config import connect
from src.search import retrieve_help, search_products
from src.assistant import handle

COLORS = ('off white', 'navy blue', 'light blue', 'dark blue', 'black', 'white', 'navy', 'blue', 'beige', 'maroon', 'mustard', 'green', 'red', 'pink', 'grey', 'gray', 'brown', 'yellow', 'olive', 'cream', 'teal', 'purple', 'orange')
MATERIALS = ('polyester blend', 'cotton blend', 'pure cotton', 'cotton', 'linen', 'polyester', 'chanderi', 'silk', 'rayon', 'viscose', 'georgette', 'denim')
CATS = {'shirt':'shirts','shirts':'shirts','trouser':'trousers','trousers':'trousers','kurta':'kurtas','kurtas':'kurtas','dress':'dresses','dresses':'dresses'}

def sole_phrase(text, vocabulary):
    found = []
    for value in sorted(vocabulary, key=len, reverse=True):
        if re.search(r'(?<!\w)' + re.escape(value) + r'(?!\w)', text, re.I):
            if not any(value in earlier for earlier in found):
                found.append(value)
    return found[0] if len(found) == 1 else None

def source_rows():
    catalog = json.loads((ROOT/'data/catalog.json').read_text())
    counts = Counter(v['sku'] for p in catalog for v in p['variants'])
    rows = []
    for p in catalog:
        paths = [str(x).lower() for x in p['category_path'] if x]
        category = next((CATS[x] for x in paths if x in CATS), None)
        if not category:
            category = sole_phrase(p['title'], CATS)
            category = CATS.get(category)
        product = {k: str(v).lower() for k,v in p['attributes'].items() if isinstance(v, (str,int,float))}
        if category: product['category'] = category
        if 'material' not in product:
            value = sole_phrase(p['title'], MATERIALS)
            if value: product['material'] = value
        for v in p['variants']:
            if counts[v['sku']] != 1: continue
            variant = {k.lower():str(val).lower() for k,val in v['options'].items()}
            if len(p['variants']) == 1:
                if 'color' not in variant:
                    value = sole_phrase(p['title'],COLORS)
                    if value: variant['color'] = value
                if 'size' not in variant:
                    sizes = set(re.findall(r'(?<![A-Za-z])(?:XXXL|XXL|XL|XS|S|M|L)(?![A-Za-z])',p['title']))
                    if len(sizes)==1: variant['size'] = next(iter(sizes)).lower()
            rows.append({'sku':v['sku'],'price':v['price'],'stock':v['stock'],'facts':{**product,**variant}})
    return rows

def matches(row, request):
    if row['stock'] <= 0: return False
    price = request['price_limit']
    if price is not None and (row['price'] > price if request['price_inclusive'] else row['price'] >= price): return False
    for k,v in request['filters'].items():
        if row['facts'].get(k) != v: return False
    for k,v in request['exclude'].items():
        if k not in row['facts'] or row['facts'][k] == v: return False
    return True

def grade(case):
    with connect() as conn:
        if case['kind'] in ('product','live_product'):
            expected={r['sku']:r for r in source_rows() if matches(r,case['request'])}
            if case['kind']=='live_product':
                response=handle(conn,case['query'])
                if response['type']!='product': return {'passed':False,'error':'wrong route','response':response}
                actual=response['results']
                parsed=response['understood']
                if parsed['filters'] != case['request']['filters'] or parsed['price_limit'] != case['request']['price_limit'] or parsed['price_inclusive'] != case['request']['price_inclusive']:
                    return {'passed':False,'error':'misparsed constraints','expected_request':case['request'],'parsed':parsed}
            else:
                actual=search_products(conn,case['request'])
            actual_map={r['sku']:r for r in actual}
            incorrect=[]
            for sku,result in actual_map.items():
                raw=expected.get(sku)
                if raw is None or raw['price'] != result['price'] or raw['stock'] != result['stock']:
                    incorrect.append(sku)
            missing=sorted(set(expected)-set(actual_map)) if case['kind']=='product' else []
            if case['kind']=='live_product' and bool(expected) != bool(actual): missing=['empty-result mismatch']
            wrong_sort=False
            if case['request']['sort']=='cheapest':
                wrong_sort=[r['sku'] for r in actual] != [r['sku'] for r in sorted(actual,key=lambda x:(x['price'],x['sku']))]
            return {'passed':not incorrect and not missing and not wrong_sort, 'expected':len(expected),'returned':len(actual),'unsafe_skus':incorrect[:8], 'missing_skus':missing[:8], 'wrong_sort':wrong_sort}
        if case['kind']=='help_retrieval':
            sections=retrieve_help(conn,case['query'])
            found=next((i for i,s in enumerate(sections) if s['id'].startswith(case['article']+':') and s['heading']==case['heading']),None)
            return {'passed':found is not None,'expected_article':case['article'],'expected_heading':case['heading'],'rank':found,'retrieved':[s['id'] for s in sections]}
        if case['kind']=='out_of_scope':
            result=handle(conn,case['query'])
            return {'passed':result==case['expected'],'expected':case['expected'],'result':result}
        if case['kind']=='order_status':
            result=handle(conn,case['query'])
            passed=result['type']=='abstain' and 'help@nushop.in' in result['answer']
            return {'passed':passed,'result':result}
    raise ValueError('Unknown case kind')

if __name__=='__main__':
    try:
        case=json.loads(sys.stdin.read())
        print(json.dumps({'id':case['id'],'kind':case['kind'],**grade(case)}))
    except Exception as exc:
        print(json.dumps({'id':case.get('id') if 'case' in locals() else None,'kind':case.get('kind') if 'case' in locals() else None,'passed':False,'error':str(exc)}))
        sys.exit(1)
