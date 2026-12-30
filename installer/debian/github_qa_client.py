"""Fixed-origin GitHub client for QA artifacts, never forwards authorization.

Uses a dedicated fine-grained read-only repository credential. No response
body, token or signed download URL is included in logs/errors.
"""
import http.client,json,re,ssl
from urllib.parse import urlencode,urlsplit
from github_qa_policy import REPOSITORY,REPOSITORY_ID,BRANCH,SHA,BUILD,BASE,LIMIT,release_run,artifact,verified_archive,require

API="api.github.com"
TOKEN=re.compile(r"github_pat_[A-Za-z0-9_]{30,240}\Z")
CDN=re.compile(r"productionresultssa[0-9]+\.blob\.core\.windows\.net\Z")
JSON_LIMIT=4*1024*1024


def cdn_target(location):
    require(isinstance(location,str) and 0<len(location)<=4096,"redirecionamento invalido")
    url=urlsplit(location)
    require(url.scheme=="https" and url.hostname is not None and CDN.fullmatch(url.hostname)
            and url.username is None and url.password is None and url.port in (None,443)
            and url.path.startswith("/") and url.query and not url.fragment,"destino de artefato nao aprovado")
    return url.hostname,url.path+"?"+url.query


class GithubQA:
    def __init__(self,token):
        require(isinstance(token,str) and TOKEN.fullmatch(token),"credencial fine-grained invalida")
        self._token=token

    def _get(self,host,path,*,authorized,limit):
        require((authorized and host==API) or (not authorized and CDN.fullmatch(host)),"origem nao autorizada")
        headers={"User-Agent":"VPS-Control-QA","Accept":"application/vnd.github+json" if authorized else "application/octet-stream"}
        if authorized:
            headers["Authorization"]="Bearer "+self._token;headers["X-GitHub-Api-Version"]="2022-11-28"
        conn=http.client.HTTPSConnection(host,443,timeout=15,context=ssl.create_default_context())
        try:
            conn.request("GET",path,headers=headers);response=conn.getresponse()
            if response.status==302 and authorized:return response.status,response.getheader("Location"),b""
            require(response.status==200,"GitHub recusou consulta")
            data=response.read(limit+1);require(0<len(data)<=limit,"resposta GitHub excede limite")
            return response.status,None,data
        except (OSError,http.client.HTTPException,ValueError):raise ValueError("consulta GitHub recusada ou inconclusiva") from None
        finally:conn.close()

    def json(self,suffix,query=None):
        # Call sites use only fixed routes and validated numeric IDs/hex SHA.
        path="/repos/"+REPOSITORY+suffix
        if query:path+="?"+urlencode(query)
        code,_,data=self._get(API,path,authorized=True,limit=JSON_LIMIT)
        require(code==200,"redirecionamento de API recusado")
        try:return json.loads(data)
        except (ValueError,UnicodeError):raise ValueError("resposta GitHub invalida") from None

    def verify_access(self):
        repo=self.json("")
        require(repo.get("id")==REPOSITORY_ID and repo.get("full_name")==REPOSITORY and repo.get("archived") is False,"repositorio QA divergente")
        value=self.json("/actions/runs",{"branch":BRANCH,"per_page":1,"event":"push"})
        require(isinstance(value,dict) and isinstance(value.get("workflow_runs"),list),"permissao Actions Read obrigatoria")
        return True

    def approved(self,sha):
        require(isinstance(sha,str) and SHA.fullmatch(sha),"revisao invalida")
        self.verify_access()
        def runs(event):return self.json("/actions/runs",{"head_sha":sha,"event":event,"per_page":100})
        run=release_run(sha,runs("pull_request"),runs("push"))
        return artifact(self.json("/actions/runs/"+str(run)+"/artifacts",{"per_page":100}),sha,run)

    def download(self,sha):
        approved=self.approved(sha)
        status,location,_=self._get(API,"/repos/"+REPOSITORY+"/actions/artifacts/"+str(approved["id"])+"/zip",authorized=True,limit=LIMIT)
        require(status==302,"download oficial nao confirmado")
        host,path=cdn_target(location)
        status,_,data=self._get(host,path,authorized=False,limit=LIMIT)
        require(status==200,"download incompleto")
        return approved,verified_archive(data,approved)


    def latest_package(self,current_build):
        """Find one newer fully verified release and retain the bounded package in memory.

        Used only inside the updater; the public latest() projection never
        returns the package or artifact metadata. No files or jobs created.
        """
        require(isinstance(current_build,str) and BUILD.fullmatch(current_build),"build atual invalida")
        self.verify_access()
        value=self.json("/actions/workflows/"+str(BASE)+"/runs",{"branch":BRANCH,"event":"push","status":"success","per_page":5})
        runs=value.get("workflow_runs") if isinstance(value,dict) else None
        require(isinstance(runs,list) and len(runs)<=5,"lista de builds invalida")
        uncertain=False
        for run in runs:
            sha=run.get("head_sha") if isinstance(run,dict) else None
            if not isinstance(sha,str) or not SHA.fullmatch(sha) or run.get("head_branch")!=BRANCH or run.get("event")!="push" or run.get("workflow_id")!=BASE or run.get("status")!="completed" or run.get("conclusion")!="success":continue
            try:approved,archive=self.download(sha)
            except (OSError,ValueError):
                uncertain=True;continue  # Another suite or CDN may still be pending.
            require(approved["sha"]==sha,"revisao divergente")
            if int(archive["build"])>int(current_build):
                return {"latest":True,"build":archive["build"],"sha":sha},(approved,archive)
        # A skipped newer artifact is not evidence that the active build is
        # current. Inconclusive checks can be retried without an install attempt.
        require(not uncertain,"consulta de revisao inconclusiva")
        return {"latest":False},None

    def latest(self,current_build):
        """Public read-only projection. Never returns package contents."""
        return self.latest_package(current_build)[0]
