import unittest
from pathlib import Path
from mdm_ron import read_mdm, closest

class TestReference(unittest.TestCase):
    def test_sample(self):
        params, rows = read_mdm(Path(__file__).with_name('sample_excerpt.mdm'))
        self.assertEqual(params['MAIN.W'], '5.000u')
        self.assertEqual(len(rows), 9)
        self.assertAlmostEqual(closest(rows, 1.35, 0.1)['r_secant_ohm'], 0.1/0.0008036)
        self.assertAlmostEqual(closest(rows, 0.918, 0.05)['id_A'], 0.00023428)

if __name__ == '__main__': unittest.main()
