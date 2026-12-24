"""Guard the order and scope of the future QA certificate transaction."""

import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'installer/debian'))
from site_acme_release import plan  # noqa: E402
from site_specs import SiteSpec  # noqa: E402


class ReleasePlanTests(unittest.TestCase):
    def test_plan_scopes_paths_and_orders_validation_before_reload(self):
        result = plan(SiteSpec('sample', 'site.example.org'))
        self.assertEqual(result.lock, '/run/lock/vps-control-acme-sample.lock')
        self.assertEqual(result.nginx_config, '/etc/nginx/sites-available/vps-site-sample.conf')
        self.assertLess(next(i for i, step in enumerate(result.steps) if 'validar cadeia' in step),
                        next(i for i, step in enumerate(result.steps) if 'recarregar Nginx' in step))
        self.assertLess(next(i for i, step in enumerate(result.steps) if 'testar sintaxe' in step),
                        next(i for i, step in enumerate(result.steps) if 'recarregar Nginx' in step))
        self.assertIn('restaurar apontamento', result.rollback_steps[0])

    def test_local_site_is_rejected(self):
        with self.assertRaises(ValueError):
            plan(SiteSpec('sample', 'sample.test', local=True))


if __name__ == '__main__':
    unittest.main()
