"""Fail closed on unexpected release files. Do not print matched content."""
from pathlib import Path
import re
import sys

root=Path(__file__).resolve().parents[1]
allowed=set("""
.gitattributes .gitignore AGENTS.md CHANGELOG.md LICENSE NOTICE.md README.md README.en.md SECURITY.md
build_rules.py build/DB.Containerfile build/DSH.Containerfile build/deps.patch
config.example.json docs/operations.md go-session.mjs go_models.json go_routes.py images.json
kit kit.py operations.py prepare.py routes.py shared/scheduler.mjs shared/test.mjs snapshot.py
templates/LICENSE.upstream templates/squid.conf tests/audit.py tests/check-clean.py tests/fixture.mjs
tests/minimal.json tests/probe.mjs tests/rehearse.py tests/responses.mjs tests/stream.mjs
tests/test_go.mjs tests/unit.py usage_report.py
""".split())
patterns=[
    r"(?:sk-|oc_sk_)[a-zA-Z0-9_-]{18,}", r"(?i)bearer [a-z0-9._-]{24,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY", r"(?i)https?://[^/\s]+:[^/\s]+@",
    r"/Users/[a-zA-Z0-9_-]+/",r"\beyJ[A-Za-z0-9_-]{30,}\.",
    r"(?i)^(?:DSH_[A-Z_]*KEY|LITELLM_[A-Z_]*KEY|POSTGRES_PASSWORD)=.+$"]
patterns += [r"AIza[0-9A-Za-z_-]{30,}",r"gh[pousr]_[0-9a-zA-Z]{22,}",r"AKIA[A-Z0-9]{16}",
             r"(?i)github_pat_[a-z0-9_]{30,}",r"(?i)[?&]token=[0-9a-z._~-]{12,}"]
files=set()
bad=[]
for f in root.rglob("*"):
    rel=f.relative_to(root)
    if rel.parts[0]==".git":
        continue
    if f.is_symlink():
        bad.append(str(rel))
    elif not f.is_dir():
        files.add(str(rel))
        if str(rel) in allowed and any(re.search(p,f.read_text(),re.M) for p in patterns):
            bad.append(str(rel))
bad.extend(files^allowed)
if bad:
    sys.exit("请检查发布范围或疑似敏感文件 "+str(sorted(bad)))
print("文件清单与敏感信息模式检查通过",len(files))
