"""Offline local snapshots. Never import untrusted backups or overwrite an instance."""
from hashlib import sha256
import json
import os
import tarfile
from pathlib import Path
import secrets
import shutil
import stat
import time
from kit import Stack, claim_ports, inspect_images, pm, require, validate, write, stage_code


def manifest(path):
    out={}
    for file in sorted(path.rglob("*")):
        name=str(file.relative_to(path))
        if file.is_symlink():
            out[name]="link:"+str(file.readlink())
        elif file.is_file() and name!="checksums.json":
            h=sha256()
            with file.open("rb") as f:
                for block in iter(lambda:f.read(1024*1024),b""):
                    h.update(block)
            out[name]=h.hexdigest()
    return out


def backup(s):
    require(not s.owned["container"] and set(s.vol)==s.owned["volume"],"先执行 down，确认卷完整")
    dest=s.r.parent/"snapshots"/(s.r.name+"-"+str(time.time_ns()))
    dest.mkdir(mode=0o700,parents=True)
    shutil.copytree(s.r,dest/"instance",symlinks=True)
    for k in s.vol:
        pm("volume","export","-o",dest/(k+".tar"),s.name(k),timeout=600)
    write(dest/"checksums.json",manifest(dest))
    print("离线备份完成，含私密凭据，请勿分享",dest)


def check_volume(file):
    # Volume data stays in Podman. Accept only plain files, dirs and internal links.
    require(file.is_file() and not file.is_symlink(),"缺少卷文件")
    try:
        with tarfile.open(file,"r|") as tf:
            for entry in tf:
                name=Path(entry.name)
                require(not name.is_absolute() and ".." not in name.parts and
                        (entry.isfile() or entry.isdir() or entry.islnk() or entry.issym()),"卷内存在异常路径或类型")
                if entry.islnk() or entry.issym():
                    target=Path(entry.linkname)
                    require(not target.is_absolute() and ".." not in target.parts,"不接受跨目录链接")
    except tarfile.TarError:
        raise RuntimeError("卷归档无效") from None


def restore(root,src,upgrade=False):
    require(src and not root.exists() and not src.is_symlink(),"需要 --source 私有备份目录和全新实例名")
    src=src.resolve()
    require(stat.S_IMODE(src.stat().st_mode)==0o700 and not root.is_relative_to(src),"备份须为私有目录")
    require(src.stat().st_uid==os.getuid() and (src/"instance/instance.json").resolve()==src/"instance/instance.json"
            and not (src/"checksums.json").is_symlink(),"不受信的备份路径")
    require(manifest(src)==json.loads((src/"checksums.json").read_text()),"备份校验失败")
    original=src/"instance"
    meta=json.loads((original/"instance.json").read_text())
    require(meta.get("edition")=="community" and meta.get("version")==1,"需要兼容社区版备份")
    for volume in ("sessions","pgdata"):
        check_volume(src/(volume+".tar"))
    c=validate(meta["config"])
    claim_ports(c)
    require(inspect_images(c["modules"])==meta["images"],"镜像不符")
    meta["owner"]=secrets.token_hex(16)
    root.mkdir(mode=0o700,parents=True)
    write(root/"restore.pending","1")
    shutil.copytree(original,root,symlinks=True,dirs_exist_ok=True)
    write(root/"instance.json",meta)
    s=Stack(root)
    require(json.loads((root/"config.yaml").read_text())==s.gw,"模型路由变更，需单独迁移")
    if upgrade:
        # Keep the original backup and prior install intact. Never rewrite a user-edited profile.
        require(not s.code.is_symlink(),"无效代码目录")
        if "go" in s.mods:
            dest=s.profile.parent/"go-session.mjs"
            require(dest.resolve()==dest and dest.read_bytes()==(s.code/"go-session.mjs").read_bytes(),
                    "Go 扩展已更改，需人工检查")
        s.code.rename(root/("code.before-"+str(time.time_ns())))
        stage_code(s.code,s.lab)
        if "go" in s.mods:
            write(dest,(s.code/"go-session.mjs").read_text())
    for k in s.vol:
        pm("volume","create","--label",s.label,s.name(k))
        pm("volume","import",s.name(k),src/(k+".tar"),timeout=600)
    (root/"restore.pending").unlink()
    print("已恢复到独立实例，请用 up 启动并执行 verify")
