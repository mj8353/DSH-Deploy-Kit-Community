"""Reproducible recipe identities for two locally built, ARM64-only images."""
from hashlib import sha256
from pathlib import Path
import re

BUILD=Path(__file__).resolve().parent/"build"
RECIPES={"dsh":"DSH.Containerfile","db":"DB.Containerfile"}
LABEL="io.dshkit.community.recipe"
LOCKS={
    "apps/desktop/tsdown.config.ts":"1bbed4a077fbdd7db0ed3e9fa57e46d431fa9eddae5b5a50a2a690fbadc66fc5",
    "pnpm-lock.yaml":"9c2b056dd5fbc025de0dd47ea7082d010183ebce5752bb509550ded68bc15a67",
    "pnpm-workspace.yaml":"38db35204375581d8eb2ca711e8532260c4dd993aa5068cd406492c8f6cceb89",
}
DESCRIBE="dsh-v0.3.0-rc.4-privacy.2-2-g6f66f4d63f"


def recipe(name,pin):
    file=BUILD/RECIPES[name]
    sources=re.findall(r"docker.io/library/[a-z]+@sha256:[0-9a-f]{64}",file.read_text())
    if name=="db" and sources!=["docker.io/library/postgres@"+pin]:
        raise RuntimeError("数据库基础镜像与清单不一致")
    if name=="dsh" and (len(sources)!=2 or not all(s.startswith("docker.io/library/node@") for s in sources)):
        raise RuntimeError("DSH 需要两个锁定的 Node 基础镜像")
    content=[pin.encode(),file.read_bytes()]
    if name=="dsh":
        content.extend([(BUILD/"deps.patch").read_bytes(),DESCRIBE.encode(),*map(str.encode,LOCKS.values())])
    return file,sources,sha256(b"\0".join(content)).hexdigest()


def verify_locks(root):
    for name,want in LOCKS.items():
        path=Path(root)/name
        if path.is_symlink() or sha256(path.read_bytes()).hexdigest()!=want:
            raise RuntimeError("依赖锁定校验失败 "+name)
