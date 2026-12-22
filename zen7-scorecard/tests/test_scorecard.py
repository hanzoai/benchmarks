import unittest, sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
from scorecard import build_scorecard, VARIANTS, ADAPT_VARIANTS

class TestZen7Scorecard(unittest.TestCase):
    def test_deterministic_scorecard_and_release_gates(self):
        s1 = build_scorecard(seed=42)
        s2 = build_scorecard(seed=42)
        self.assertEqual(s1['scorecard_sha256'], s2['scorecard_sha256'])
        self.assertEqual([r['variant'] for r in s1['mlx_factorial']], list(VARIANTS))
        self.assertEqual([r['variant'] for r in s1['gguf_factorial']], list(VARIANTS))
        ps = s1['public_surface_qualification']
        self.assertGreaterEqual(ps['total_probes'], 100)
        self.assertEqual(ps['stale_abstention_rate'], 1.0)
        self.assertGreaterEqual(ps['hash_collisions_detected'], 1)
        self.assertFalse(ps['release_gates']['comprehensive_api_recall_claimed'])
        self.assertTrue(ps['release_gates']['secret_scan_clean'])
        self.assertEqual([r['variant'] for r in ps['adaptation_comparison']], list(ADAPT_VARIANTS))

if __name__ == '__main__':
    unittest.main()
