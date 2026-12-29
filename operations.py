import http.client
import json
import re
import subprocess as sp
import sys
import time
from kit import KEYS, BASE, PIPATH, pm, require, write


def web(s):
    for _ in range(50):
        conn=http.client.HTTPConnection("127.0.0.1",s.c["web_port"],timeout=2)
        try:
            conn.request("GET","/")
            if conn.getresponse().status==401:
                return
        except (OSError,http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(1)
    raise RuntimeError("DSH Web 未就绪或未要求身份验证")


def verify(s):
    require(set(s.links)==s.owned["container"] and set(s.net)==s.owned["network"]
            and set(s.vol)==s.owned["volume"],"缺失实例资源")
    networks=json.loads(pm("network","inspect",*[s.name(n) for n in s.net]))
    for i in networks:
        require(i["internal"]==s.net[i["name"].removeprefix(s.prefix)],"网络隔离不符")
    containers=json.loads(pm("inspect",*[s.name(k) for k in s.links]))
    for item in containers:
        k=item["Name"].lstrip("/").removeprefix(s.prefix)
        require(item["State"]["Running"],k+" 未运行")
        require(set(item["NetworkSettings"]["Networks"])=={s.name(n) for n in s.links[k]},k+" 网络不符")
        h=item["HostConfig"]
        ports=h.get("PortBindings") or {}
        mapping={"dsh":("3080/tcp",s.c["web_port"]),"gateway":("4000/tcp",s.c["gateway_port"])}
        if k in mapping:
            key,port=mapping[k]
            require(ports=={key:[{"HostIp":"127.0.0.1","HostPort":str(port)}]},k+" 监听地址不符")
        else:
            require(not ports,k+" 不应发布端口")
        require(not h["Privileged"],k+" 非预期特权容器")
        mounts={m["Destination"]:m for m in item["Mounts"]}
        if k in ("proxy","gateway"):
            dest="/etc/squid/squid.conf" if k=="proxy" else "/app/config.yaml"
            require(not h["Privileged"] and not mounts[dest]["RW"],k+" 配置必须只读")
            # Some shells implement test -w using mode bits alone. Verify the
            # effective per-mount flag in the service's own mount namespace.
            s.exec(k,"sh","-ec",'''test -r "$1"
while read -r mid parent dev root target opts rest; do
    if test "$target" = "$1"; then
        case ",$opts," in *,ro,*) exit 0;; *) exit 1;; esac
    fi
done < /proc/self/mountinfo
exit 1''',"check-config",dest)
        if k in ("fixture","dsh","db"):
            require(not h["Privileged"] and "no-new-privileges" in h["SecurityOpt"],k+" 提权风险")
        if k=="db":
            require(item["Config"]["User"]=="70:70" and
                    mounts["/var/lib/postgresql"]["Name"]==s.name("pgdata"),"数据库用户或数据卷不符")
            s.exec(k,"sh","-ec",'test "$(id -u)" = 70 && test ! -e /usr/local/bin/gosu && grep -Eq "^CapEff:[[:space:]]+0+$" /proc/self/status')
        if k=="fixture":
            require(h["ReadonlyRootfs"] and not mounts["/fixture"]["RW"],"模拟服务必须只读")
        if k=="dsh":
            forbidden={"DATABASE_URL","POSTGRES_PASSWORD","LITELLM_MASTER_KEY","LITELLM_SALT_KEY",*KEYS.values()}
            require(not forbidden.intersection(v.partition("=")[0] for v in item["Config"]["Env"]),"上游凭据不应注入 Cell")
            want={"/workspace":"workspace","/home/node":"home","/state/dsh":"state","/cache":"cache"}
            require(set(mounts)==set(want)|{"/state/dsh/sessions"} and
                all(mounts[d]["Source"]==str(s.r/f) for d,f in want.items()) and
                mounts["/state/dsh/sessions"]["Name"]==s.name("sessions"),"Cell 挂载不符")
    for f in [s.cred,s.r/"secrets/db.env",s.r/"secrets/proxy.env"]:
        require(not f.is_symlink() and f.stat().st_mode & 0o777==0o600,"凭据权限错误")
    web(s)
    print("通过 · 资源归属、网络、挂载、回环端口、Web 401、凭据权限")
    s.exec("dsh","sh","-ec",'''test "$(id -u)" = 1000
test ! -e /Users && test ! -e /run/podman && test ! -e /var/run/docker.sock || exit 1
grep -Eq '^CapEff:[[:space:]]+0+$' /proc/self/status
grep -Eq '^NoNewPrivs:[[:space:]]+1$' /proc/self/status
if grep -Eq '^[^[:space:]]+[[:space:]]+00000000[[:space:]]' /proc/net/route; then exit 1; fi
for host in postgres fixture; do
  if getent hosts "$host"; then exit 1; fi
done
for url in http://127.0.0.1:4000/ http://192.168.1.1/; do
  test "$(curl -s -m 5 --noproxy '' -o /dev/null -w '%{http_code}' "$url")" = 403
done
cd /state/dsh/sessions
d=$(mktemp -d .kit-XXXXXXXX)
trap 'rm -f "$d/a" "$d/b"; rmdir "$d"' EXIT
printf first > "$d/a"
ln "$d/a" "$d/b"
unlink "$d/a"
printf second >> "$d/b"
test "$(cat "$d/b")" = firstsecond''')
    print("通过 · 无默认路由、不可解析后端、Squid 拒绝回环与内网、会话硬链接及追加")
    script=(BASE/"tests/probe.mjs").read_text()
    result=s.exec("dsh","node","--input-type=module","-",json.dumps(s.models),"lab" if s.lab else "live",
                  data=script,timeout=200)
    print(result)
    require(result.endswith("OK"),"路由检查未通过")
    if s.lab:
        def run(file,*args):
            return pm("exec","-i","-w",PIPATH,s.name("dsh"),"node","--input-type=module","-",*args,
               data=(BASE/"tests"/file).read_text())
        streams=run("stream.mjs")
        require(streams.endswith(f"{len(s.models)} OK"),"DSH 流式请求失败 "+streams[:100])
        print(streams)
        providers=s.patch[1]["config"]["providers"]
        if "go" in s.mods:
            run("test_go.mjs",json.dumps(dict(provider=providers["litellm-go"],plugin=(s.code/"go-session.mjs").read_text())))
            print("通过 · DSH Go 会话头与模型参数")
        from usage_report import gateway
        for _ in range(25):
            rows=gateway(s)["rows"] or []
            if set(s.models)<={r["model"] for r in rows if r["ok"]}:
                break
            time.sleep(2)
        else:
            raise RuntimeError("网关用量未覆盖全部路由")
        print("通过 · PostgreSQL 用量覆盖",len(s.models),"条路由")
    print("验收通过",s.c["mode"])


def operate(s,args):
    if args.action=="verify":
        return verify(s)
    if args.action=="report":
        from usage_report import report
        write(s.r/"usage.html",report(s))
        print("报表已生成",s.r/"usage.html")
    if args.action=="open":
        require("dsh" in s.owned["container"],"请先启动实例")
        web(s)
        require(sys.platform=="darwin","open 仅支持 macOS 桌面")
        logs=pm("logs",s.name("dsh"))
        urls=re.findall(r"http://127\.0\.0\.1:"+str(s.c["web_port"])+r"/\?token=[A-Za-z0-9._~-]+",logs)
        require(urls,"未找到本机登录链接")
        sp.run(["/usr/bin/open",urls[-1]],check=True)
