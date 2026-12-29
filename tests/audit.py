"""Offline release check. Supply a trusted Trivy executable with a current local DB."""
from collections import Counter
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from kit import BASE, HARD, inspect_images, pm, require

BASELINE=set("""
CVE-2023-45853 CVE-2023-5841 CVE-2023-6879 CVE-2024-24790 CVE-2025-68121
CVE-2025-7458 CVE-2026-137199 CVE-2026-140097 CVE-2026-143060 CVE-2026-157469
CVE-2026-42216 CVE-2026-42217 CVE-2026-58016 CVE-2026-60002 CVE-2026-6653
CVE-2026-120506
""".split())


def findings(data):
    return sorted({(v['Severity'],v['VulnerabilityID'],v['PkgName'],v['InstalledVersion'],
                    v.get('FixedVersion',''),result.get('Type',''))
                   for result in data['Results'] for v in result.get('Vulnerabilities',[])})


def gate(rows):
    return sorted({row[1] for row in rows if row[0]=='CRITICAL' or row[1] in BASELINE})


def inventory(raw,root):
    # Ubuntu Rock images keep a package list even when the dpkg database is absent.
    info,listing=raw.split('# dpkg-query')
    require('ID=ubuntu' in info and 'VERSION_ID="26.04"' in info,"代理发行版变化，需重新审查")
    packages=[]
    for line in listing.strip().splitlines():
        status,name,version,src,srcver=line.split(',')
        require(status=='ii' and name and version and not (src or srcver),"代理包清单格式变化")
        packages.append(f'Package: {name}\nStatus: install ok installed\nArchitecture: arm64\nVersion: {version}\n\n')
    require(len(packages)==75 and any(x.startswith("Package: squid\n") for x in packages),"代理包清单不完整")
    (root/'etc').mkdir(parents=True)
    (root/'var/lib/dpkg').mkdir(parents=True)
    (root/'etc/os-release').write_text(info)
    (root/'var/lib/dpkg/status').write_text(''.join(packages))
    return len(packages)


def check_packages(name,data):
    packages={}
    for result in data["Results"]:
        for pkg in result.get("Packages",[]):
            packages.setdefault(pkg["Name"],set()).add(pkg.get("Version") or "unknown")
    require(packages,"扫描缺少软件包明细 "+name)
    if name=="gateway":
        require("orjson" not in packages and packages.get("meteorjson")=={"3.13.0"} and
                packages.get("litellm")=={"1.115.1"},"网关依赖与预期不符")
    if name=="db":
        require(packages.get("libxml2")=={"2.13.9-r5"} and "stdlib" not in packages,
                "数据库依赖与预期不符")
    if name=="dsh":
        require(not {"openssh-client","linux-libc-dev","libxml2","libaom3","libopenexr-3-1-30",
                     "libglib2.0-0","@tencentcloud/tmeet"} & packages.keys(),"发现预期之外的运行依赖")
        require(packages.get("vite")=={"6.4.6","8.4.6"} and packages.get("esbuild")=={"0.28.2"} and
                packages.get("cross-spawn")=={"7.1.2"},"前端依赖与预期不符")
    wanted={"zlib1g","libsqlite3-0","libxml2","stdlib","vite","esbuild","cross-spawn","meteorjson",
            "litellm","squid","rolldown","orjson","openssh-client","linux-libc-dev"}
    return {k:sorted(v) for k,v in packages.items() if k in wanted}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--trivy",default="trivy")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    tool=shutil.which(args.trivy)
    require(tool,"找不到 Trivy")
    tool=str(Path(tool).resolve())
    out=args.output.resolve()
    require(not out.exists() and not out.is_relative_to(BASE),"请在源码外指定新的报告目录")
    os.umask(0o077)
    out.mkdir(mode=0o700)
    require(pm("info","--format","{{.Host.Security.Rootless}}")=="true","需要 rootless Podman")
    images=inspect_images([])
    sp.run([sys.executable,"-IB",BASE/"tests/check-clean.py"],check=True)
    env={k:v for k,v in os.environ.items() if not k.startswith('TRIVY_')}
    def scan(name,mode,*args):
        path=out/(name+".json")
        flags=["--disable-telemetry","--no-progress","--offline-scan","--format","json","--output",str(path)]
        if mode=="fs":
            flags+=["--scanners","secret"]
        else:
            flags+=["--scanners","vuln","--skip-db-update","--skip-java-db-update","--parallel","2"]
        with (out/(name+".log")).open('w') as log:
            sp.run([tool,mode,*flags,*args],cwd=out,env=env,stderr=log,check=True)
        return json.loads(path.read_text())
    summary={}
    blocked=set()
    secrets=scan("source","fs",str(BASE))
    require(not any(item.get("Secrets") for item in secrets.get("Results",[])),"源包发现疑似密钥")
    for name,image in images.items():
        with tempfile.TemporaryDirectory(dir=out) as folder:
            tar=Path(folder)/"runtime.tar"
            pm("save","-o",tar,image,timeout=900)
            data=scan(name,"image","--input",str(tar))
            require(data["Metadata"]["ImageID"].removeprefix('sha256:')==image.removeprefix('sha256:'),"扫描对象不符")
            require(data.get("Results"),"镜像扫描无结果")
            rows=findings(data)
            versions=check_packages(name,data)
            if name=="proxy":
                raw=pm("run","--rm","--network=none","--pull=never","--read-only",*HARD,
                       "--entrypoint=sh",image,"-ec",
                       'while IFS= read -r line;do printf "%s\\n" "$line";done </usr/share/rocks/dpkg.query')
                root=Path(folder)/"inventory"
                inventory(raw,root)
                (out/"proxy.dpkg").write_text(raw+'\n')
                extra=scan("proxy-packages","rootfs",str(root))
                require(any(r.get('Type')=='ubuntu' for r in extra['Results']),"代理补扫缺失")
                require(sum(len(r.get("Packages",[])) for r in extra["Results"])==75,"代理补扫包数不符")
                versions.update(check_packages("proxy-packages",extra))
                rows=sorted(set(rows+findings(extra)))
            elif not any(r.get("Class")=="os-pkgs" for r in data["Results"]):
                raise RuntimeError("缺少系统包扫描 "+name)
            blocked.update(gate(rows))
            counts=dict(Counter(row[0] for row in rows))
            unversioned=sorted({p["Name"] for r in data["Results"] for p in r.get("Packages",[]) if not p.get("Version")})
            summary[name]=dict(image=image,versions=versions,unversioned=unversioned,counts=counts,findings=rows)
            print(name,counts,flush=True)
    report=dict(baseline=sorted(BASELINE),blocked=sorted(blocked),images=summary)
    (out/"summary.json").write_text(json.dumps(report,indent=1))
    require(not blocked,"存在严重告警或基线回归 "+", ".join(sorted(blocked)))
    print("运行镜像检查通过，未匹配基线 16 个公告或其他严重项")


if __name__=="__main__":
    main()
