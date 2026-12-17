import unittest
from pathlib import Path
from src.config import ROOT
from src.ingest import parse_article, slug
from src.model import validate_request, ModelError
from src.normalize import normalized_product, normalized_variant
from unittest.mock import patch
from src.assistant import answer_help

class CoreTests(unittest.TestCase):
    def test_sparse_variant_inference(self):
        import json
        p=json.loads((ROOT/'data/catalog.json').read_text())[0]
        facts,src=normalized_variant(p,p['variants'][0])
        self.assertEqual((facts['color'],facts['size']),('off white','xxl'))
        self.assertEqual(src['size'],'title')
        self.assertEqual(normalized_product(p)[0]['category'],'kurtas')
    def test_no_variant_inference_for_multi_variant(self):
        p={'title':'Navy shirt L','variants':[{},{}]}
        self.assertEqual(normalized_variant(p,{'options':{}})[0],{})
    def test_old_policy_and_sectionless(self):
        meta,sections=parse_article(ROOT/'data/help_centre/HC-009_returns-policy-old.md')
        self.assertEqual(meta['status'],'superseded')
        meta,sections=parse_article(ROOT/'data/help_centre/HC-008_cod.md')
        self.assertIsNone(sections[0][0])
        self.assertEqual(slug('Returning for a refund'),'returning-for-a-refund')
    def test_invalid_constraints_rejected(self):
        with self.assertRaises(ModelError): validate_request({'route':'product','filters':{'invented':'x'}})
        with self.assertRaises(ModelError): validate_request({'route':'product','price_limit':True})
    def test_help_requires_exact_quote(self):
        sections=[{'id':'1','body':'Ten days.','heading':'Returns','title':'Policy','version':1,'url':'https://example.com'}]
        with patch('src.assistant.generate',return_value={'id':'1','quote':'Fourteen days.'}):
            with self.assertRaises(ModelError): answer_help('return?',sections)
        with patch('src.assistant.generate',return_value={'id':'1','quote':'Ten days.'}):
            self.assertEqual(answer_help('return?',sections)['citation']['section'],'Returns')

if __name__=='__main__': unittest.main()

class QueryTests(unittest.TestCase):
    def test_parameterized_variant_filters_and_exclusive_price(self):
        from unittest.mock import MagicMock
        from src.search import search_products
        conn=MagicMock()
        cur=conn.cursor.return_value.__enter__.return_value
        cur.fetchall.return_value=[]
        request={'filters':{'color':'navy','size':'l','category':'shirts'},'exclude':{},'price_limit':1500,'price_inclusive':False,'sort':'cheapest'}
        self.assertEqual(search_products(conn,request,3),[])
        sql,params=cur.execute.call_args.args
        self.assertIn('v.stock > 0',sql)
        self.assertIn('v.price < %s',sql)
        self.assertIn('ORDER BY v.price, v.sku',sql)
        self.assertNotIn('navy',sql)
        self.assertIn('navy',params)
        self.assertIn(1500,params)

    def test_empty_help_does_not_call_model(self):
        with patch('src.assistant.generate') as call:
            self.assertEqual(answer_help('where is my order',[])['type'],'abstain')
            call.assert_not_called()


class OrderStatusTests(unittest.TestCase):
    def test_order_status_abstains_before_model_routing(self):
        from src.assistant import handle
        for text in ('where is my order', 'Where is my package?', 'track my order', 'status of my parcel'):
            with self.subTest(text=text), patch('src.assistant.interpret') as model:
                result = handle(None, text)
                self.assertEqual(result['type'], 'abstain')
                self.assertIn('can’t access your order status', result['answer'])
                self.assertIn('help@nushop.in', result['answer'])
                model.assert_not_called()

    def test_general_delivery_question_still_uses_model(self):
        from src.assistant import handle
        with patch('src.assistant.interpret', return_value={'route':'other'}):
            self.assertEqual(handle(None, 'when will my order arrive')['type'], 'other')

class DomainRoutingTests(unittest.TestCase):
    def test_unrelated_request_uses_other_response_contract(self):
        from src.assistant import handle
        with patch('src.model.generate', return_value={'route':'other'}):
            self.assertEqual(handle(None, 'I need 19 grams of yogurt from the grocery store.'), {
                'type':'other',
                'answer':'I can help you find clothing or answer questions about store policies.',
            })

    def test_ambiguous_clothing_keeps_clarification(self):
        from src.assistant import handle
        with patch('src.model.generate', return_value={'route':'clarify','question':'What is your budget?'}):
            self.assertEqual(handle(None, 'a shirt but not the expensive ones'), {
                'type':'clarify', 'answer':'What is your budget?',
            })
