"""Independent, read-only verification of an exact private QA GitHub release.

No credentials, network, installation or changing branch in this module.
"""
import hashlib
import io
import re
import tarfile
import zipfile
from pathlib import Path,PurePosixPath

REPOSITORY="uilian-caetano/vps-control"
REPOSITORY_ID=1507380128
BRANCH="feature/lite-qa"
WORKFLOWS={464257927:".github/workflows/phase-01.yml",464369420:".github/workflows/phase-02-base.yml",
           464671647:".github/workflows/phase-03-monitoring.yml",465461862:".github/workflows/phase-04-sites.yml"}
BASE=464369420
SHA=re.compile(r"[0-9a-f]{40}\Z")
DIGEST=re.compile(r"sha256:([0-9a-f]{64})\Z")
BUILD=re.compile(r"[0-9]{6}\Z")
LIMIT=20*1024*1024


def require(ok,message):
    if not ok:raise ValueError(message)


def runs_for(value,sha,event):
    require(isinstance(sha,str) and SHA.fullmatch(sha) and event in ("pull_request","push"),"revisao invalida")
    require(isinstance(value,dict) and isinstance(value.get("workflow_runs"),list)
            and type(value.get("total_count")) is int and value["total_count"]==len(value["workflow_runs"])<=100,"lista CI incompleta")
    result={}
    for run in value["workflow_runs"]:
        require(isinstance(run,dict),"run invalido")
        workflow=run.get("workflow_id")
        if workflow not in WORKFLOWS:continue
        require(run.get("head_sha")==sha and run.get("head_branch")==BRANCH and run.get("event")==event
                and run.get("repository",{}).get("id")==REPOSITORY_ID and run.get("head_repository",{}).get("id")==REPOSITORY_ID
                and isinstance(run.get("path"),str) and run["path"].split("@",1)[0]==WORKFLOWS[workflow]
                and run.get("status")=="completed" and run.get("conclusion")=="success"
                and type(run.get("id")) is int and run["id"]>0,"CI pendente, recusado ou de outro contexto")
        require(workflow not in result,"run CI ambiguo")
        result[workflow]=run["id"]
    return result


def release_run(sha,pr,push):
    approved=runs_for(pr,sha,"pull_request");published=runs_for(push,sha,"push")
    require(set(approved)==set(WORKFLOWS) and BASE in published,"faltam verificacoes CI")
    return published[BASE]


def artifact(value,sha,run_id):
    require(isinstance(value,dict) and isinstance(value.get("artifacts"),list)
            and value.get("total_count")==len(value["artifacts"])==1,"artefato ambiguo ou ausente")
    item=value["artifacts"][0];require(isinstance(item,dict),"artefato invalido")
    run=item.get("workflow_run",{})
    require(item.get("name")=="vps-control-qa-"+sha and item.get("expired") is False
            and type(item.get("id")) is int and item["id"]>0 and type(item.get("size_in_bytes")) is int
            and 0<item["size_in_bytes"]<=LIMIT and isinstance(item.get("digest"),str) and DIGEST.fullmatch(item["digest"])
            and run.get("id")==run_id and run.get("repository_id")==REPOSITORY_ID and run.get("head_repository_id")==REPOSITORY_ID
            and run.get("head_sha")==sha and run.get("head_branch")==BRANCH,"artefato nao corresponde ao CI aprovado")
    return {"id":item["id"],"digest":item["digest"][7:],"size":item["size_in_bytes"],"sha":sha,"run":run_id}


def digest(data):return hashlib.sha256(data).hexdigest()


def verified_archive(data,approved):
    require(type(data) is bytes and 0<len(data)<=LIMIT and len(data)==approved["size"] and digest(data)==approved["digest"],"digest ZIP divergente")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members=z.infolist();require(len(members)==2,"formato ZIP divergente")
        names={m.filename for m in members};archives=[name for name in names if re.fullmatch(r"vps-control-[0-9]{6}\.tar\.gz",name)]
        require(len(archives)==1 and names=={archives[0],archives[0]+".sha256"},"nomes ZIP divergentes")
        name=archives[0];build=name[12:18]
        require(BUILD.fullmatch(build) and all(not m.is_dir() and 0<m.file_size<=LIMIT and not (m.flag_bits & 1) for m in members),"entrada ZIP insegura")
        payload=z.read(name);checksum=z.read(name+".sha256")
        require(checksum==(digest(payload)+"  "+name+"\n").encode("ascii"),"digest TAR divergente")
    with tarfile.open(fileobj=io.BytesIO(payload),mode="r:gz") as tar:
        seen=set();total=0;revision=None;actual_build=None
        for member in tar:
            path=PurePosixPath(member.name);name=path.as_posix()
            require(len(seen)<5000 and not path.is_absolute() and ".." not in path.parts and "\\" not in member.name
                    and (member.isfile() or member.isdir()) and name not in seen
                    and (bool(path.parts) or (member.name=="." and member.isdir())),"entrada TAR insegura")
            seen.add(name);total+=member.size
            require(0<=member.size<=LIMIT and total<=80*1024*1024,"TAR excede limites")
            if name in ("REVISION","BUILD"):
                require(member.isfile() and member.size<=128,"metadados invalidos")
                value=tar.extractfile(member).read().decode("ascii").strip()
                if name=="REVISION":revision=value
                else:actual_build=value
        require(revision==approved["sha"] and actual_build==build,"revisao ou build divergente")
    return {"build":build,"tar":payload,"tar_sha256":digest(payload)}
