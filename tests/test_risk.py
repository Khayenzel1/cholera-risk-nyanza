"""Offline tests for AHP, standardisation and the risk maths. Run: python -m unittest -v"""

import unittest

import numpy as np

from cholera import ahp, config, risk


class AHP(unittest.TestCase):
    def test_reciprocal_matrix(self):
        a = ahp.matrix_from_upper([[3, 5], [2]])
        self.assertEqual(a[0, 1], 3)
        self.assertAlmostEqual(a[1, 0], 1 / 3)
        self.assertAlmostEqual(a[2, 1], 0.5)

    def test_perfectly_consistent_matrix(self):
        # weights 0.6 / 0.3 / 0.1 -> a_ij = w_i / w_j, so CR must be 0
        w_true = np.array([0.6, 0.3, 0.1])
        a = w_true[:, None] / w_true[None, :]
        w, lam, ci, cr = ahp.weights(a)
        np.testing.assert_allclose(w, w_true, atol=1e-9)
        self.assertAlmostEqual(lam, 3.0, places=9)
        self.assertAlmostEqual(cr, 0.0, places=9)

    def test_saaty_textbook_example(self):
        # Classic 3x3 example: weights ~ (0.637, 0.258, 0.105), CR ~ 0.033
        w, _, _, cr = ahp.weights(ahp.matrix_from_upper([[3, 5], [3]]))
        np.testing.assert_allclose(w, [0.637, 0.258, 0.105], atol=0.002)
        self.assertAlmostEqual(cr, 0.033, delta=0.003)

    def test_project_judgements_are_consistent(self):
        weights, stats = risk.ahp_weights()
        self.assertLess(stats['cr'], config.CR_MAX)
        self.assertAlmostEqual(sum(weights.values()), 1.0)
        self.assertEqual(list(weights), [c[0] for c in config.CRITERIA])
        # the first-ranked criterion carries the largest weight
        self.assertEqual(max(weights, key=weights.get), config.CRITERIA[0][0])

    def test_rejects_wrong_row_length(self):
        with self.assertRaises(ValueError):
            ahp.matrix_from_upper([[3, 5], [2, 2]])


class Standardise(unittest.TestCase):
    def test_decreasing_distance(self):
        s = risk.standardise(np.array([0, 2500, 5000, 9000]), ('decreasing', 0, 5000))
        np.testing.assert_allclose(s, [1, 0.5, 0, 0])

    def test_increasing_with_log(self):
        s = risk.standardise(np.array([10, 100, 1000, 1e5]), ('increasing', 1, 3), log10=True)
        np.testing.assert_allclose(s, [0, 0.5, 1, 1])

    def test_percentile_rule_uses_land_only(self):
        x = np.array([0.0, 10, 20, 30, 1000])
        land = np.array([True, True, True, True, False])
        s = risk.standardise(x, ('increasing_pct', 0, 100), land=land)
        np.testing.assert_allclose(s, [0, 1 / 3, 2 / 3, 1, 1])


class Distance(unittest.TestCase):
    def test_distance_from_mask(self):
        mask = np.zeros((1, 5))
        mask[0, 0] = 1
        d = risk.distance_m(mask, bounds=(0, 0, 0.025, 0.005), res=0.005)
        cell = 0.005 * 111_320
        np.testing.assert_allclose(d[0], np.arange(5) * cell, rtol=1e-4)


class Lakes(unittest.TestCase):
    def test_small_ponds_are_not_lakes(self):
        frac = np.zeros((40, 40))
        frac[:, :20] = 1.0      # a big lake (~240 km2 at 0.005 deg)
        frac[30, 35] = 1.0      # a single-cell pond (~0.3 km2)
        big = risk.large_water(frac)
        self.assertTrue(big[0, 0])
        self.assertFalse(big[30, 35])


class Combine(unittest.TestCase):
    def test_weighted_sum_and_mask(self):
        layers = {'a': np.array([[1.0, 0.0]]), 'b': np.array([[0.0, 1.0]])}
        land = np.array([[True, False]])
        r = risk.combine(layers, {'a': 0.75, 'b': 0.25}, land)
        self.assertAlmostEqual(r[0, 0], 0.75)
        self.assertTrue(np.isnan(r[0, 1]))

    def test_quintile_classes(self):
        r = np.linspace(0, 1, 100).reshape(10, 10)
        land = np.ones_like(r, dtype=bool)
        cls, _ = risk.classify(r, land)
        self.assertEqual(sorted(np.bincount(cls.ravel()).tolist()), [20] * 5)

    def test_zone_stats(self):
        r = np.array([[0.2, 0.8]])
        cls = np.array([[0, 4]])
        pop = np.array([[100.0, 300.0]])
        labels = np.array([[0, 0]])
        z = risk.zone_stats(r, cls, pop, labels, ['Z'])[0]
        self.assertAlmostEqual(z['risk_pop_weighted'], 0.65)
        self.assertEqual(z['people_high_risk'], 300)


class Sensitivity(unittest.TestCase):
    def test_dominant_zone_always_top(self):
        layers = {'a': np.array([[1.0, 0.1, 0.0]]), 'b': np.array([[0.9, 0.2, 0.1]])}
        land = np.ones((1, 3), dtype=bool)
        labels = np.array([[0, 1, 2]])
        pop = np.ones((1, 3))
        std, per_zone = risk.sensitivity(layers, {'a': 0.5, 'b': 0.5}, land, labels,
                                         ['A', 'B', 'C'], pop, runs=200, top_n=1)
        self.assertEqual(per_zone['A']['top_n_share'], 1.0)
        self.assertEqual(per_zone['A']['median_rank'], 1)
        self.assertEqual(std.shape, (1, 3))


if __name__ == '__main__':
    unittest.main()
