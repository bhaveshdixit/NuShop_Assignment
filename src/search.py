import re

VARIANT_FIELDS = {'color','size','waist','inseam'}

def search_products(conn, request, limit=None):
    clauses = ['v.stock > 0']
    params = []
    for negate, items in ((False,request.get('filters',{})), (True,request.get('exclude',{}))):
        for field, value in items.items():
            column = 'v.facts' if field in VARIANT_FIELDS else 'p.facts'
            # Unknown facts fail both positive and negative constraints.
            clauses.append(f"({column} ->> %s) IS NOT NULL AND ({column} ->> %s) {'<>' if negate else '='} %s")
            params.extend([field,field,str(value).lower()])
    if request.get('price_limit') is not None:
        clauses.append('v.price ' + ('<=' if request.get('price_inclusive') else '<') + ' %s')
        params.append(request['price_limit'])
    order = 'v.price, v.sku' if request.get('sort') == 'cheapest' else 'v.sku'
    sql = 'SELECT v.sku,p.title,v.price,v.stock,v.options,v.facts,p.facts FROM variants v JOIN products p ON p.product_id=v.product_id WHERE ' + ' AND '.join(clauses) + ' ORDER BY ' + order
    if limit is not None:
        sql += ' LIMIT %s'; params.append(limit)
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return [{'sku':r[0], 'title':r[1], 'price':float(r[2]), 'stock':r[3], 'options':r[4], 'variant_facts':r[5], 'product_facts':r[6]} for r in cur.fetchall()]

def retrieve_help(conn, message, limit=8):
    # OR search avoids requiring every conversational word to occur in a section.
    words = re.findall(r"[a-zA-Z0-9]+", message.lower())
    stop = {'a','an','the','i','me','my','is','do','can','how','what','when','will','to','of','in','for','on','you','your','it','are','does','have','long','something','please'}
    terms = list(dict.fromkeys(w for w in words if len(w)>1 and w not in stop))[:20]
    if 'cash on delivery' in message.lower(): terms.append('cod')
    if 'payment method' in message.lower(): terms.extend(('upi', 'card'))
    if not terms: return []
    query = ' OR '.join(terms)
    with conn.cursor() as cur:
        cur.execute("""SELECT s.id,a.title,a.version,s.heading,s.url,s.body,
          ts_rank_cd(s.search_vector, websearch_to_tsquery('english', %s)) + CASE WHEN %s AND s.search_vector @@ plainto_tsquery('english', 'cod') THEN 1 ELSE 0 END AS rank
          FROM sections s JOIN articles a ON a.article_id=s.article_id
          WHERE a.status='current' AND s.search_vector @@ websearch_to_tsquery('english', %s)
          ORDER BY rank DESC, s.id LIMIT %s""", (query,'cash on delivery' in message.lower(),query,limit))
        return [dict(zip(('id','title','version','heading','url','body','rank'), row)) for row in cur.fetchall()]
