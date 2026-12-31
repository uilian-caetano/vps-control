from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_cloudflare_admin import verify_setup,configure_envelope


class SetupTests(unittest.TestCase):
    def test_only_read_and_reserved_names(self):
        config={"zone_name":"example.net","zone_id":"a"*32,"allowed_domains":["qa.example.net"]}
        client=Mock();factory=Mock(return_value=client)
        self.assertEqual(verify_setup(config,"synthetic_token_000000",{"qa.example.net"},set(),client_type=factory),{"qa.example.net"})
        client.verify_zone.assert_called_once()
        client.records.assert_called_once_with("qa.example.net")
        self.assertEqual([call[0] for call in client.method_calls],["verify_zone","records"])

    def test_envelope_only_selected_site(self):
        value={"slug":"qa-site","action":"dns-configure","zone_name":"example.net","zone_id":"a"*32,
               "ciphertext":"A"*512}
        with patch("cloudflare_ingress.decrypt",return_value="synthetic_token_000000") as decrypt,patch("site_cloudflare_admin.save_configuration",return_value=True) as save:
            self.assertTrue(configure_envelope(value))
            decrypt.assert_called_once_with(value["ciphertext"])
            save.assert_called_once_with({"zone_name":"example.net","zone_id":"a"*32},
                                         "synthetic_token_000000",selected_slug="qa-site")
            with self.assertRaises(ValueError):configure_envelope(value|{"allowed_domains":["other.example.net"]})
            with self.assertRaises(ValueError):configure_envelope(value|{"slug":"../other"})

    def test_refuse_unreserved_or_existing_nginx_name(self):
        config={"zone_name":"example.net","zone_id":"a"*32,"allowed_domains":["qa.example.net"]}
        client=Mock()
        for reserved,occupied in ((set(),set()),({"qa.example.net"},{"qa.example.net"})):
            with self.assertRaises(ValueError):
                verify_setup(config,"synthetic_token_000000",reserved,occupied,client_type=client)
        client.assert_not_called()


if __name__=="__main__":
    unittest.main()
