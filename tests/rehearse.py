"""Reproduce the lab in a new private instance. Never touches other installations."""
from pathlib import Path
import json
import os
import secrets
import subprocess as sp
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from kit import BASE, Stack, require
from usage_report import gateway


def run(*args):
    sp.run([BASE/"kit",*args],check=True)


def main():
    name="lab-"+secrets.token_hex(5)
    root=Path(os.environ.get("DSHKIT_HOME",Path.home()/".dshkit-community")).expanduser().resolve()/name
    c=json.loads((BASE/"config.example.json").read_text())
    require(c["mode"]=="lab" and not root.exists(),"需要空目录和 lab 模式")
    print("新建演练",name,flush=True)
    run("install",name)
    run("verify",name)
    s=Stack(root)
    s.scan()
    expected=2*len(s.models)
    for _ in range(25):
        rows=gateway(s)["rows"] or []
        if sum(r["ok"] for r in rows)>=expected:
            break
        time.sleep(2)
    require(sum(r["ok"] for r in rows)==expected and not any(r["other"] for r in rows),"请核对演练请求记录")
    print("网关成功请求",expected,"失败 0",flush=True)
    s.lock.close()
    run("report",name)
    print("保留演练供检查。清理本次演练的容器、网络与卷可运行")
    print("./kit purge",name,"--confirm",s.prefix.rstrip("-"))


if __name__=="__main__":
    main()
