import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from github_qa_client import GithubQA,cdn_target,API

class GithubClientTests(unittest.TestCase):
    def test_cdn_host_exact(self):
        self.assertEqual(cdn_target("https://productionresultssa17.blob.core.windows.net/a?sig=synthetic"),("productionresultssa17.blob.core.windows.net","/a?sig=synthetic"))
        for url in ("http://productionresultssa17.blob.core.windows.net/a?x=1","https://productionresultssa17.blob.core.windows.net.other.net/a?x=1","https://evil.net/a?x=1","https://user:pass@productionresultssa17.blob.core.windows.net/a?x=1"):
            with self.assertRaises(ValueError):cdn_target(url)
    def test_token_only_to_api(self):
        g=GithubQA("github_pat_"+"A"*50)
        with patch('github_qa_client.http.client.HTTPSConnection') as conn:
            response=conn.return_value.getresponse.return_value;response.status=200;response.read.return_value=b'{}'
            g._get(API,"/repos/example",authorized=True,limit=100)
            self.assertIn('Authorization',conn.return_value.request.call_args.kwargs['headers'])
            g._get("productionresultssa17.blob.core.windows.net","/file?sig=x",authorized=False,limit=100)
            self.assertNotIn('Authorization',conn.return_value.request.call_args.kwargs['headers'])
            with self.assertRaises(ValueError):g._get("evil.net","/",authorized=True,limit=100)

    def test_latest_skips_unapproved_and_never_applies(self):
        from github_qa_policy import BASE,BRANCH
        g=GithubQA("github_pat_"+"A"*50)
        dummy=lambda sha:{"head_sha":sha,"head_branch":BRANCH,"event":"push","workflow_id":BASE,"status":"completed","conclusion":"success"}
        rows={"workflow_runs":[dummy("a"*40),dummy("b"*40)]}
        with patch.object(g,"verify_access",return_value=True),patch.object(g,"json",return_value=rows),patch.object(g,"download",side_effect=[ValueError("pending"),({"sha":"b"*40},{"build":"000167"})]) as fetch:
            self.assertEqual(g.latest("000166"),{"latest":True,"build":"000167","sha":"b"*40})
            self.assertEqual(fetch.call_count,2)


    def test_latest_keeps_package_private_and_inconclusive_is_not_current(self):
        from github_qa_policy import BASE,BRANCH
        g=GithubQA("github_pat_"+"A"*50)
        sha="a"*40
        row={"head_sha":sha,"head_branch":BRANCH,"event":"push","workflow_id":BASE,"status":"completed","conclusion":"success"}
        approved={"sha":sha};archive={"build":"000172","tar":b"synthetic"}
        with patch.object(g,"verify_access",return_value=True),patch.object(g,"json",return_value={"workflow_runs":[row]}),patch.object(g,"download",return_value=(approved,archive)) as fetch:
            candidate,prepared=g.latest_package("000171")
            self.assertEqual(candidate,{"latest":True,"build":"000172","sha":sha})
            self.assertIs(prepared[0],approved);self.assertIs(prepared[1],archive)
            fetch.assert_called_once_with(sha)
            self.assertEqual(g.latest("000171"),candidate)
        with patch.object(g,"verify_access",return_value=True),patch.object(g,"json",return_value={"workflow_runs":[row]}),patch.object(g,"download",side_effect=ValueError("temporary download failure")):
            with self.assertRaises(ValueError):g.latest_package("000171")
