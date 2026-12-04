import copy
import unittest
from contract_sentinel import compare, SpecError
from contract_sentinel.__main__ import main
import tempfile
import json
from pathlib import Path


def spec(schema=None):
    return {'openapi':'3.0.3','paths':{'/users':{'post':{'requestBody':{'content':{'application/json':{'schema':schema or {'type':'object'}}}},'responses':{'200':{'content':{'application/json':{'schema':schema or {'type':'object'}}}}}}}}}

class CompatibilityTests(unittest.TestCase):
    def test_unchanged(self):
        self.assertEqual(compare(spec(), spec()), [])
    def test_removed_operation(self):
        after = spec(); after['paths'] = {}
        self.assertEqual(compare(spec(), after)[0].code, 'operation.removed')
    def test_enum_direction(self):
        a, b = spec({'type':'string','enum':['a','b']}), spec({'type':'string','enum':['a']})
        result = compare(a,b)
        self.assertEqual(len(result), 1)
        self.assertIn('/request/', result[0].location)
        result = compare(b,a)
        self.assertEqual(len(result), 1)
        self.assertIn('/200/', result[0].location)
    def test_required_direction(self):
        a = spec({'type':'object','properties':{'id':{'type':'string'}}})
        b = spec({'type':'object','properties':{'id':{'type':'string'}},'required':['id']})
        self.assertEqual([f.code for f in compare(a,b)], ['request.required'])
        self.assertEqual([f.code for f in compare(b,a)], ['response.required'])
    def test_bounds_direction(self):
        result = compare(spec({'type':'integer','minimum':0}), spec({'type':'integer','minimum':1}))
        self.assertEqual(len(result),1)
        self.assertIn('/request/', result[0].location)
    def test_reference(self):
        a = spec({'$ref':'#/components/schemas/User'})
        a['components'] = {'schemas':{'User':{'type':'string'}}}
        b = copy.deepcopy(a); b['components']['schemas']['User']['type'] = 'integer'
        self.assertEqual(len(compare(a,b)),2)
    def test_recursive_schema(self):
        a = spec({'$ref':'#/components/schemas/Node'})
        a['components'] = {'schemas':{'Node':{'type':'object','properties':{'child':{'$ref':'#/components/schemas/Node'}}}}}
        self.assertEqual(compare(a,copy.deepcopy(a)), [])
    def test_invalid_external_reference(self):
        with self.assertRaises(SpecError): compare(spec({'$ref':'other.json'}), spec())
    def test_missing_reference(self):
        with self.assertRaises(SpecError): compare(spec({'$ref':'#/missing'}), spec())
    def test_security_review(self):
        b = spec(); b['security'] = [{'bearer':[]}]
        self.assertEqual(compare(spec(),b)[0].severity,'review')
    def test_inherited_parameter(self):
        b = spec(); b['paths']['/users']['parameters'] = [{'in':'query','name':'tenant','required':True,'schema':{'type':'string'}}]
        self.assertEqual(compare(spec(),b)[0].code,'parameter.required')
    def test_composition_review(self):
        self.assertTrue(any(f.severity == 'review' for f in compare(spec(),spec({'allOf':[{'type':'object'}]}))))
    def test_cli_exit(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a.json',Path(d)/'b.json'
            a.write_text(json.dumps(spec())); b.write_text(json.dumps({'openapi':'3.0.3','paths':{}}))
            self.assertEqual(main([str(a),str(b),'--format','json']),1)
            self.assertEqual(main([str(a),str(b),'--fail-on','none']),0)

if __name__ == '__main__': unittest.main()
