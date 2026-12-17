import copy
import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src.presentation import AssistantConfig, ConfigError, load_assistant_config, present_json, render

PRODUCT = {'type':'product','understood':{'route':'product','filters':{'size':'l'}},'results':[
    {'sku':f'SKU-{i}','title':f'Shirt {i}','price':1000+i,'stock':i,'variant_facts':{'size':'l'},'options':{'size':'L'}} for i in range(1,5)]}
HELP = {'type':'help','answer':'Returns are accepted within 10 days.','citation':{'article':'Returns','section':'Refund','version':3,'url':'https://example.test/help#refund'}}

class ConfigTests(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / 'config.yaml'; p.write_text(text)
            return load_assistant_config(p)
    def test_defaults_and_supported_values(self):
        self.assertEqual(self.read('{}'), AssistantConfig())
        self.assertEqual(self.read('persona: brisk_minimal\nlanguage: hi\nverbosity: terse\nmax_results: 2\ncurrency: INR\nshow_reasoning: false\n').max_results, 2)
    def test_invalid_values(self):
        for text in ('[', '[]', 'unknown: 1', 'persona: nope', 'language: xx', 'verbosity: long', 'currency: USD', 'max_results: 0', 'max_results: true', 'show_reasoning: 1', 'show_reasoning: "false"'):
            with self.subTest(text=text), self.assertRaises(ConfigError): self.read(text)
    def test_missing_file(self):
        with self.assertRaises(ConfigError): load_assistant_config('/nonexistent/nushop-config.yaml')
    def test_invalid_config_precedes_connection(self):
        from src.__main__ import main
        with patch('src.__main__.load_assistant_config', side_effect=ConfigError('invalid')), patch('src.__main__.connect') as conn, patch('sys.argv',['src','hello']), patch('sys.stderr'):
            with self.assertRaises(SystemExit): main()
            conn.assert_not_called()

class RenderingTests(unittest.TestCase):
    def test_all_combinations_preserve_product_and_help_facts(self):
        original = copy.deepcopy(PRODUCT)
        for persona, language, verbosity in itertools.product(('warm_helpful','brisk_minimal'),('en','hi','hinglish'),('detailed','normal','terse')):
            config = AssistantConfig(persona=persona,language=language,verbosity=verbosity)
            with self.subTest(config=config):
                result = present_json(PRODUCT, config)
                self.assertEqual(result['results'],PRODUCT['results'][:3])
                text = render(PRODUCT, config)
                for row in PRODUCT['results'][:3]:
                    self.assertIn(row['sku'],text); self.assertIn('₹'+str(row['price']),text)
                    self.assertIn(str(row['stock']),text); self.assertIn(row['title'],text)
                self.assertNotIn('SKU-4',text)
                help_text = render(HELP,config)
                self.assertIn(HELP['answer'],help_text)
                self.assertIn(HELP['citation']['url'],help_text)
                self.assertIn(HELP['citation']['article'],help_text)
        self.assertEqual(PRODUCT,original)
    def test_limit_and_reasoning_json_contract(self):
        config=AssistantConfig(max_results=1,show_reasoning=False)
        self.assertEqual(present_json(PRODUCT,config)['results'],PRODUCT['results'][:1])
        self.assertIn('understood',present_json(PRODUCT,config))
        self.assertNotIn('Understood:',render(PRODUCT,config))
        self.assertIn('Understood:',render(PRODUCT,AssistantConfig()))
    def test_other_response_types(self):
        cases=[{'type':'product','understood':{},'results':[]}, {'type':'abstain','answer':'I can’t access your order status. Contact support at help@nushop.in or via chat in My Orders.'}, {'type':'abstain','answer':'The available help articles do not answer that question.'}, {'type':'other','answer':'Other'}, {'type':'clarify','answer':'Which size?'}]
        for language in ('en','hi','hinglish'):
            for case in cases:
                with self.subTest(language=language,kind=case['type']):
                    self.assertTrue(render(case,AssistantConfig(language=language,verbosity='terse')))
                    if case['type']=='abstain': self.assertIn('help@nushop.in',render(case,AssistantConfig(language=language)))
        self.assertIn('Which size?',render(cases[-1],AssistantConfig(language='hi')))
    def test_tone_and_verbosity_change_output(self):
        self.assertNotEqual(render(PRODUCT,AssistantConfig()), render(PRODUCT,AssistantConfig(persona='brisk_minimal')))
        self.assertNotEqual(render(PRODUCT,AssistantConfig()), render(PRODUCT,AssistantConfig(verbosity='terse')))
