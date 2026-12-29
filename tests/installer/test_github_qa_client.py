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
