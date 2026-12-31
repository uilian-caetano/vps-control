import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from hosting_runtime import mixed_capacity,worker_capacity,admission_profile,CapacityError

class MixedCapacityTests(unittest.TestCase):
    def test_optional_cache_is_charged_in_addition_to_runtime(self):
        mixed_capacity(704*1024,2,[192],optional_mib=64)
        with self.assertRaises(CapacityError):mixed_capacity(703*1024,2,[192],optional_mib=64)
        with self.assertRaises(CapacityError):admission_profile(704*1024,2,python_limits=[192],optional_mib=64)
        with self.assertRaises(RuntimeError):mixed_capacity(704*1024,2,[192],optional_mib=-1)

    def test_charge_configured_maxima(self):
        mixed_capacity(640*1024,2,[192])
        with self.assertRaises(CapacityError):mixed_capacity(639*1024,2,[192])
        with self.assertRaises(CapacityError):mixed_capacity(640*1024,2,[192,192])
        mixed_capacity(832*1024,2,[192,192])
        worker_capacity(448*1024,2)
        with self.assertRaises(CapacityError):worker_capacity(447*1024,2)
    def test_reject_unknown_or_invalid_inventory(self):
        for invalid in ([True],[0],[4097],None,{'site':192},[192]*101):
            with self.assertRaises(RuntimeError):mixed_capacity(1024*1024,2,invalid)

    def test_php_admission_charges_python_sockets(self):
        self.assertEqual(admission_profile(704*1024,2,python_limits=[192]),1)
        with self.assertRaises(CapacityError):admission_profile(703*1024,2,python_limits=[192])
        self.assertEqual(admission_profile(768*1024,2,python_limits=[192]),2)
