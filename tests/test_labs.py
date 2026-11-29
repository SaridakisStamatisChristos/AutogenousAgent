import unittest
from autogenesis.labs import (
    InvalidExperiment, run, independently_verify, insertion_sort, merge_sort,
    affine_orbit, affine_floyd, sieve, trial_prime,
)

class LabTests(unittest.TestCase):
    def test_sort_correctness_with_duplicates(self):
        for arr in ([3,1,3,-1,0],[],[5],[9,8,7,6,5],list(range(100))):
            self.assertEqual(insertion_sort(arr),sorted(arr))
            self.assertEqual(merge_sort(arr),sorted(arr))

    def test_floyd_matches_exhaustive_orbit(self):
        for m in range(2,24):
            for a in range(m):
                for c in range(m):
                    self.assertEqual(affine_orbit(m,a,c),affine_floyd(m,a,c))

    def test_sieve_matches_trial_division(self):
        self.assertEqual(sieve(5000),[x for x in range(5001) if trial_prime(x)])

    def test_independent_validation_all_families(self):
        items=[('affine_period',{'modulus':19,'multiplier':1,'increment':3}),
               ('modular_permutation',{'modulus':35,'factor':12}),
               ('prime_gaps',{'limit':400}),
               ('sort_benchmark',{'length':50,'seed':42,'pattern':2})]
        for family,params in items:
            with self.subTest(family=family):
                result=run(family,params)
                ok,method=independently_verify(family,params,result.observations)
                self.assertTrue(ok,method)

    def test_parameter_rejection(self):
        for family,params in [
            ('affine_period',{'modulus':100000,'multiplier':1,'increment':3}),
            ('modular_permutation',{'modulus':12,'factor':True}),
            ('sort_benchmark',{'length':100000,'seed':0,'pattern':0}),
            ('__import__',{}),
            ('prime_gaps',{'limit':500, 'shell':'rm -rf /'}),
        ]:
            with self.subTest(family=family),self.assertRaises(InvalidExperiment):
                run(family,params)

    def test_tampered_observation_rejected(self):
        p={'modulus':11,'factor':2}
        o=run('modular_permutation',p).observations.copy()
        o['is_permutation']=False
        ok,_=independently_verify('modular_permutation',p,o)
        self.assertFalse(ok)

if __name__=='__main__': unittest.main()
