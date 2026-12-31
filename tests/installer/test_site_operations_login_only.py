import re,unittest
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
class Tests(unittest.TestCase):
    def test_operational_forms_have_no_totp(self):
        for relative in ("src/resources/sites.php","src/resources/admin.php","src/resources/site_data.php"):
            source=(BASE/relative).read_text()
            self.assertNotIn('name="code"',source,relative)
        routes=(BASE/"src/routes/auth.php").read_text()
        authenticated=routes[routes.index("    if (!$signedIn) {"):]
        self.assertNotIn("authorizeComponent",authenticated)
        self.assertNotIn("$_POST['code']",authenticated)
        self.assertIn("authorizeOperation($session,$now)",authenticated)
        self.assertIn("AdminBoundary::allows",authenticated)
        self.assertIn("invalid_csrf",routes)
        self.assertIn("verifyChallenge",routes)
        self.assertIn("temporarilyLimited($limits->factor($challenge",routes)
    def test_domain_confirmation_replaces_checkbox_only_for_removal(self):
        routes=(BASE/"src/routes/auth.php").read_text()
        self.assertIn("!in_array($action,['remove','remove-resume'],true)&&($_POST['confirm']??null)!=='yes'",routes)
        sites=(BASE/"src/resources/sites.php").read_text()
        form=sites[sites.index('name="domain_confirm"'):sites.index('</form>',sites.index('name="domain_confirm"'))]
        self.assertNotIn('name="confirm"',form)
        self.assertIn('name="domain_confirm"',form)
        self.assertIn('name="confirm"',sites)
