import unittest
import torch
import numpy as np
from paired_eval import replace_day, select


class InterventionTests(unittest.TestCase):
    def test_same_hour_excludes_target_day(self):
        x = torch.arange(96).reshape(1,96,1).expand(2,-1,7).float()
        for k in range(4):
            z = replace_day(x,k)
            left = 24*k
            ref = 48 if k < 2 else 24
            self.assertTrue(torch.equal(z[:,left:left+24],x[:,ref:ref+24]))
            self.assertTrue(torch.equal(z[:,:left],x[:,:left]))
            self.assertTrue(torch.equal(z[:,left+24:],x[:,left+24:]))
            changed = x.clone()
            changed[:,left:left+24] += 999
            self.assertTrue(torch.equal(replace_day(changed,k),z))

    def test_nonpositive_rejection(self):
        gains = np.array([[0,-1,-2,-3],[-3,-2,-1,-2],[1,2,5,3]])
        np.testing.assert_array_equal(select(gains),[0,0,3])
