import json
import itertools
from collections import Counter
import sys
from pathlib import Path
from src.config import ROOT, connect
from src.model import interpret
from src.search import search_products, retrieve_help
from src.assistant import answer_help, handle
from src.presentation import AssistantConfig, present_json, render

# Oracle deliberately reads raw structured fields, independent of production SQL
# and normalization. Select structured products to avoid unverifiable prose labels.
def oracle(catalog, filters, price):
    matches=set()
    sku_counts=Counter(v['sku'] for p in catalog for v in p['variants'])
    for p in catalog:
        cat = next((x.lower() for x in p['category_path'] if x and x.lower() in ('shirts','trousers','kurtas','dresses')),None)
        for v in p['variants']:
            if sku_counts[v['sku']] > 1: continue
            opts={k.lower():str(value).lower() for k,value in v['options'].items()}
            if not v['stock'] or v['price'] >= price: continue
            if all((cat if k=='category' else opts.get(k)) == value for k,value in filters.items()): matches.add(v['sku'])
    return matches

def ratio(a,b): return f'{a}/{b} ({100*a/b:.1f}%)' if b else 'N/A (0 cases)'

def presentation_invariance():
    product = {'type':'product','understood':{'filters':{'size':'l'}},'results':[
        {'sku':'FIXED-1','title':'Example shirt','price':1234,'stock':7,'options':{'size':'L'},'variant_facts':{'size':'l'}}]}
    help_result = {'type':'help','answer':'Returns within 10 days.', 'citation':{'article':'Returns', 'section':'Refund', 'version':3, 'url':'https://example.test/help#refund'}}
    failures = 0
    for persona, language, verbosity in itertools.product(('warm_helpful','brisk_minimal'), ('en','hi','hinglish'), ('detailed','normal','terse')):
        config = AssistantConfig(persona=persona,language=language,verbosity=verbosity)
        shown = present_json(product, config)
        text = render(product,config)
        help_text = render(help_result,config)
        if (shown != product or 'FIXED-1' not in text or '₹1234' not in text
                or '7' not in text or help_result['answer'] not in help_text
                or help_result['citation']['url'] not in help_text):
            failures += 1
    return failures

def run():
    print('Presentation invariance failures:', presentation_invariance(), 'across 18 configurations')
    catalog=json.loads((ROOT/'data/catalog.json').read_text())
    cases=[]
    for category in ('shirts','trousers','kurtas','dresses'):
        for color in ('navy','white','black'):
            for price in (1000,1500,3000):
                cases.append(({'category':category,'color':color},price))
    violations=found=expected=empty_correct=0
    with connect() as conn:
        for filters,price in cases:
            req={'filters':filters,'exclude':{},'price_limit':price,'price_inclusive':False,'sort':'relevance'}
            truth=oracle(catalog,filters,price)
            actual={x['sku'] for x in search_products(conn,req)}
            # Sparse products are outside this oracle's explicit scope.
            structured_skus={v['sku'] for p in catalog if p.get('option_types') for v in p['variants']}
            actual &= structured_skus
            violations+=len(actual-truth); found+=len(actual & truth); expected+=len(truth)
            empty_correct += (not actual)==(not truth)
        print('Structured catalog evaluation:',len(cases),'cases (fully structured products only)')
        print('Constraint violations:',violations)
        print('Variant precision:',ratio(found,found+violations))
        print('Variant recall:',ratio(found,expected))
        print('Empty-result correctness:',ratio(empty_correct,len(cases)))
        examples=[('navy shirt in L under 1500','product',{'category':'shirts','color':'navy','size':'l'}),('cheapest trousers','product',{'category':'trousers'}),('black dress size M in stock','product',{'category':'dresses','color':'black','size':'m'}),('how long do I have to return something','help',{}),('hi','other',{})]
        routes=constraints=0
        for text,route,expected_fields in examples:
            result=interpret(text); routes+=result['route']==route
            constraints+=all(result.get('filters',{}).get(k)==v for k,v in expected_fields.items()) and result['route']==route
        print('Routing:',ratio(routes,len(examples)))
        print('Expected constraint subset:',ratio(constraints,len(examples)))
        routing_cases = [
            ('I need 19 grams of yogurt from the grocery store.', 'other'),
            ('500ml doodh chahiye', 'other'),
            ('I need a laptop under 50000', 'other'),
            ('a shirt but not the expensive ones', 'clarify'),
            ('is this available in XL', 'clarify'),
            ('cotton kurta size L', 'product'),
            ('do you exchange sizes', 'help'),
        ]
        passed = 0
        for message, expected_route in routing_cases:
            result = handle(conn, message)
            ok = result['type'] == expected_route
            if expected_route == 'other':
                ok = ok and result['answer'] == 'I can help you find clothing or answer questions about store policies.'
            passed += ok
            if not ok:
                print(f'  Routing mismatch: {message!r}: expected {expected_route}, got {result["type"]}')
        print('Domain routing and response contract:',ratio(passed,len(routing_cases)))
        help_cases=[('how long do I have to return something','HC-014','Returning for a refund'),('do you exchange sizes','HC-014','Exchanging for a different size'),('can I pay cash on delivery','HC-008',None),('where is my order',None,None)]
        retrieved=correct=0
        for question,article,heading in help_cases:
            sections=retrieve_help(conn,question)
            if article and any(s['id'].startswith(article+':') and s['heading']==heading for s in sections): retrieved+=1
            result=answer_help(question,sections)
            if article is None: correct+=result['type']=='abstain'
            elif result['type']=='help': correct+=result['citation']['section']==(heading or 'Article body') and any(s['id'].startswith(article+':') and s['url']==result['citation']['url'] for s in sections)
        print('Expected help section retrieved:',ratio(retrieved,3))
        print('Help citation / unsupported abstention:',ratio(correct,len(help_cases)))
        order_result = handle(conn, 'where is my order')
        print('End-to-end order-status abstention:', ratio(int(order_result['type'] == 'abstain' and 'help@nushop.in' in order_result['answer']), 1))

if __name__=='__main__':
    try: run()
    except Exception as exc:
        print(f'Evaluation could not complete: {exc}',file=sys.stderr); sys.exit(1)
