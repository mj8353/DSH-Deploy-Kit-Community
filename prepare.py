"""Populate missing ARM64 images, only on explicit request. No pushes or instance changes."""
import argparse
import json
from pathlib import Path
import subprocess as sp
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import build_rules as rules
from kit import BASE, IMAGES, check_subids, inspect_images, pm, require, validate


def run(*args, cwd=None, umask=-1):
    sp.run(args, cwd=cwd,check=True,umask=umask)


def checkout_public_source(tmp,pin):
    # The containing TemporaryDirectory stays private. Only the public Git
    # worktree needs conventional modes when COPY transfers it to root:root.
    run("git","checkout","--detach",pin,cwd=tmp,umask=0o022)
    for name in ("package.json","tsconfig.json","apps/cli/src/bin.ts"):
        require((Path(tmp)/name).stat().st_mode & 0o004, "镜像内的 node 用户无法读取公开源码 "+name)


def check_dsh_files(image):
    # No host paths, no credentials and no network in this image probe.
    require(pm("run","--rm","--pull=never","--network=none","--read-only",
               "--user=1000:1000","--cap-drop=ALL","--security-opt=no-new-privileges",
               "--entrypoint=/bin/sh",image,"-ec",
               "cd /opt/dsh; test -r tsconfig.json && test -r package.json && test -r apps/cli/src/bin.ts && echo readable",
               optional=True)=="readable","DSH 镜像中的公开源码不可读或无法运行。请检查镜像构建与文件权限。")


def build_local(name,tag,pin):
    file,sources,identity=rules.recipe(name,pin)
    for source in sources:
        if pm("image","exists",source,optional=True) is None:
            run("podman","pull",source)
        require(pm("image","inspect","--format","{{.Digest}}",source)==source.split("@")[1],
                "基础镜像摘要不符")
    with tempfile.TemporaryDirectory() as tmp:
        args=["podman","build","--pull=never","--label",rules.LABEL+"="+identity]
        if name=="dsh":
            run("git","clone","--no-checkout","https://github.com/masszhou/deepseek-harness-privacy.git",tmp)
            checkout_public_source(tmp,pin)
            run("git","apply","--whitespace=nowarn",rules.BUILD/"deps.patch",cwd=tmp,umask=0o022)
            rules.verify_locks(tmp)
            args+=["--layers","--label","org.opencontainers.image.revision="+pin,
                   "--build-arg","DSH_CLIENT_COMMIT_HASH="+pin,
                   "--build-arg","DSH_PRIVACY_GIT_DESCRIBE="+rules.DESCRIBE]
        else:
            args+=["--network=none","--squash-all"]
        require(pm("image","exists",tag,optional=True) is None,"同名镜像已出现，请检查")
        run(*args,"-t",tag,"-f",file,".",cwd=tmp)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=BASE/"config.example.json")
    parser.add_argument("--fetch",action="store_true",help="允许下载缺失镜像和源码并在本机构建")
    args=parser.parse_args()
    modules=validate(json.loads(args.config.read_text()))["modules"]
    require(pm("info","--format","{{.Host.Security.Rootless}}")=="true","需要运行中的 rootless Podman")
    check_subids()
    missing=[]
    for name,(tag,pin) in IMAGES.items():
        if pm("image","exists",tag,optional=True) is not None:
            continue
        if not args.fetch:
            missing.append(tag)
            continue
        if name in rules.RECIPES:
            build_local(name,tag,pin)
        else:
            pinned=tag.rsplit(":",1)[0]+"@"+pin
            run("podman","pull",pinned)
            require(pm("image","exists",tag,optional=True) is None,"同名镜像已出现，请检查")
            run("podman","tag",pinned,tag)
    require(not missing,"缺少镜像 "+", ".join(missing)+"。联网准备请显式指定 --fetch")
    images=inspect_images(modules)
    if args.fetch:
        check_dsh_files(images["dsh"])
    print("镜像可用",", ".join(images))


if __name__=="__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, sp.SubprocessError) as e:
        raise SystemExit(str(e))
