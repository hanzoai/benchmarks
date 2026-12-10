import importlib.util
import os
import unittest

from harness import canonical, compare, evaluate, sdk_plan, sha, wilson


class CodingFixturesTests(unittest.TestCase):
    def test_reference(self):
        result = evaluate('reference')['evidence']
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(result['metrics']['correct'], 12)
        self.assertEqual(result['metrics']['accuracy_attempted'], 1)
        self.assertEqual(result['negative_results'], [])

    def test_negative_control(self):
        result = evaluate('negative-control')['evidence']
        self.assertEqual(result['metrics']['correct'], 4)
        self.assertEqual(len(result['negative_results']), 8)
        self.assertEqual(result['metrics']['coverage'], 1)

    def test_determinism(self):
        a = evaluate('reference')
        b = evaluate('reference')
        self.assertEqual(a['evidence_sha256'], b['evidence_sha256'])
        self.assertNotEqual(a['run_id'], b['run_id'])
        self.assertEqual(a['evidence_sha256'], sha(canonical(a['evidence'])))

    def test_partial_and_empty(self):
        p = evaluate('reference', max_cases=3)['evidence']
        self.assertEqual(p['status'], 'partial')
        self.assertEqual(p['metrics']['coverage'], .25)
        z = evaluate('reference', max_cases=0)['evidence']
        self.assertIsNone(z['metrics']['accuracy_attempted'])
        self.assertIsNone(z['metrics']['accuracy_ci95_wilson'])

    def test_fault_is_not_success(self):
        def broken(*args):
            raise RuntimeError('not included in receipt')
        result = evaluate('reference', evaluator=broken)['evidence']
        self.assertEqual(result['status'], 'faulted')
        self.assertEqual(result['metrics']['answered'], 0)
        self.assertEqual(result['metrics']['faulted'], 12)
        self.assertEqual(result['metrics']['accuracy_attempted'], 0)
        self.assertNotIn('not included', str(result))

    def test_invalid_budget(self):
        for n in (-1, 13):
            with self.assertRaises(ValueError):
                evaluate('reference', max_cases=n)

    def test_compare_matched_only(self):
        self.assertAlmostEqual(compare(evaluate('reference'), evaluate('negative-control')), -8/12)
        with self.assertRaises(ValueError):
            compare(evaluate('reference'), evaluate('negative-control', max_cases=1))

    def test_wilson(self):
        lo, hi = wilson(12, 12)
        self.assertGreater(lo, .7)
        self.assertAlmostEqual(hi, 1)

    def test_sdk_offline_wire_plan(self):
        if importlib.util.find_spec('hanzo_research') is None:
            if os.environ.get('REQUIRE_HANZO_SDK') == '1':
                self.fail('Hanzo SDK required in CI')
            self.skipTest('Hanzo SDK not installed')
        from hanzo_research import Run, completion
        receipt = evaluate('negative-control')
        plan = sdk_plan(receipt)
        row = plan['runs'][0]
        self.assertEqual(completion(Run.load(row)), 'complete')
        self.assertEqual(row['questions'], 12)
        self.assertEqual(row['answered'], 12)
        self.assertEqual(row['by'], '')
        self.assertFalse(row['publishable'])
        self.assertFalse(row['trainable'])
        self.assertEqual(row['dataset_digest'], receipt['evidence']['fixture_sha256'])
        partial = sdk_plan(evaluate('reference', max_cases=3))['runs'][0]
        self.assertEqual(completion(Run.load(partial)), 'partial')
        receipt['evidence']['status'] = 'changed'
        with self.assertRaises(ValueError):
            sdk_plan(receipt)


if __name__ == '__main__':
    unittest.main()
