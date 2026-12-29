"""Private, per-instance rootless Podman deployment. No global compose project."""
import argparse
import fcntl
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess as sp
import sys
import warnings

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from routes import catalogue, KEYS, REF
import build_rules

LABEL = "io.dshkit.community.owner"
IMAGES = json.loads((BASE/"images.json").read_text())
USER = ["--userns=keep-id:uid=1000,gid=1000", "--user=1000:1000"]
HARD = ["--cap-drop=ALL","--security-opt=no-new-privileges"]
PRIVATE = USER + HARD + ["--read-only"]
PIPATH = "/opt/dsh/packages/llm/llm-pi-ai"


def require(cond, msg):
    if not cond:
        raise RuntimeError(msg)


def write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not path.parent.is_symlink() and not path.is_symlink(), "拒绝符号链接")
    tmp = path.with_name(".new-"+secrets.token_hex(8))
    with tmp.open("x") as f:
        f.write(data if isinstance(data,str) else json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    tmp.replace(path)


def pm(*args, data=None, optional=False, timeout=100):
    proc = sp.run(["podman", *map(str,args)], text=True, capture_output=True, input=data, timeout=timeout)
    if proc.returncode:
        if optional:
            return None
        # Do not echo commands, environment files, stack traces or container output.
        detail = proc.stderr.strip().splitlines()[-1][:190] if args[0] in ("run","network","volume","start") and proc.stderr.strip() else ""
        raise RuntimeError(f"podman {args[0]} 失败 {detail}")
    return (proc.stdout+proc.stderr if args[0]=="logs" else proc.stdout).strip()


def validate(c):
    require(set(c)=={"mode","modules","web_port","gateway_port"}, "配置字段不匹配")
    require(c["mode"] in ("lab","live"), "mode 必须是 lab 或 live")
    m=c["modules"]
    require(type(m)==list and m and set(m)<=KEYS.keys() and len(set(m))==len(m),"模块名称错误、为空或重复")
    ports=c["web_port"],c["gateway_port"]
    require(len(set(ports))==2 and all(type(p)==int and 1024<=p<=65535 for p in ports),"端口无效或重复")
    return c


# Numeric users of the digest-pinned images. Direct Linux bind mounts enforce
# the host file owner (0600), unlike the default Mac VM sharing implementation.
SERVICE_USERS = {"proxy":584792, "gateway":65532}


def service_mapping(service):
    if not sys.platform.startswith("linux"):
        return []
    uid=SERVICE_USERS[service]
    return [f"--userns=keep-id:uid={uid},gid={uid}",f"--user={uid}:{uid}"]


def check_subids():
    if not sys.platform.startswith("linux"):
        return
    for kind in ("uid","gid"):
        lines=pm("unshare","cat",f"/proc/self/{kind}_map").splitlines()
        spans=[list(map(int,line.split())) for line in lines]
        for need in SERVICE_USERS.values():
            require(any(lo<=need<lo+count for lo,_,count in spans),
                    f"rootless {kind.upper()} 映射未覆盖 {need}。请按 README 检查独立从属 ID 段。")


def inspect_images(modules):
    names=["dsh","gateway","db","proxy"]
    images=json.loads(pm("image","inspect",*[IMAGES[k][0] for k in names]))
    ids={}
    for k,i in zip(names,images):
        pin=IMAGES[k][1]
        require(i["Architecture"]=="arm64" and i["Os"]=="linux","仅支持 Linux ARM64 镜像")
        if k in build_rules.RECIPES:
            labels=i.get("Labels") or {}
            require(labels.get(build_rules.LABEL)==build_rules.recipe(k,pin)[2],"镜像构建标记不符 "+k)
            if k=="dsh":
                require(labels.get("org.opencontainers.image.revision")==pin,"DSH commit 不符")
            else:
                require(i["Config"]["User"]=="70:70","数据库必须直接以 postgres 身份启动")
        elif pin:
            require(i["Digest"]==pin, "镜像摘要不符 "+k)
        ids[k]=i["Id"]
    require(set(ids)==set(names),"缺少镜像")
    return ids


def envfile(d):
    return "".join(f"{k}={v}\n" for k,v in d.items())


def claim_ports(c):
    for port in (c["web_port"],c["gateway_port"]):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",port))


def stage_code(target,lab):
    for name in ("templates/squid.conf","go-session.mjs"):
        write(target/name,(BASE/name).read_text())
    if lab:
        for src in [BASE/"tests"/f for f in ("fixture.mjs","responses.mjs")]:
            write(target/"tests"/src.name,src.read_text())


def init(root, c):
    require(not root.exists(), "实例目录已存在，拒绝覆盖。已有实例请用 up。")
    claim_ports(c)
    imgs=inspect_images(c["modules"])
    lab=c["mode"]=="lab"
    pw=secrets.token_hex(24)
    env=dict(LITELLM_MASTER_KEY="sk-"+secrets.token_urlsafe(32),LITELLM_SALT_KEY=secrets.token_hex(32),
        DATABASE_URL=f"postgresql://litellm:{pw}@postgres:5432/litellm",DISABLE_AIOHTTP_TRANSPORT="True",
        LITELLM_LOCAL_MODEL_COST_MAP="True",LITELLM_TELEMETRY="False")
    for mod in c["modules"]:
        if lab:
            v=secrets.token_urlsafe(32)
        else:
            require(sys.stdin.isatty(),"请在个人终端输入密钥")
            warnings.simplefilter("error",getpass.GetPassWarning)
            v=getpass.getpass(mod+" API Key: ")
            require(re.fullmatch(r"[a-zA-Z0-9._~-]{12,1024}",v),"无效密钥格式")
        env[KEYS[mod]]=v
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    for folder in ("workspace","home","state","cache","secrets","code"):
        (root/folder).mkdir(mode=0o700)
    write(root/"secrets/db.env",envfile(dict(POSTGRES_DB="litellm",POSTGRES_USER="litellm",POSTGRES_PASSWORD=pw)))
    write(root/"secrets/proxy.env",envfile(env))
    stage_code(root/"code",lab)
    gw,_=catalogue(c["modules"],lab)
    write(root/"config.yaml",gw)
    write(root/"instance.json",dict(edition="community",version=1,owner=secrets.token_hex(16),config=c,images=imgs))


class Stack:
    def __init__(self,root):
        self.r=root
        require(root.is_dir() and root.stat().st_uid==os.getuid() and not root.stat().st_mode & 0o077,"需要私有实例目录")
        for name in ("instance.json","config.yaml","secrets/db.env","secrets/proxy.env","code/templates/squid.conf",
                     "state/.credentials.yaml","state/profiles/web/cordis.patch.yml","state/profiles/web/go-session.mjs",
                     "code/go-session.mjs","code/tests","workspace","home","state","cache","secrets","code"):
            target=root/name
            require(target.resolve()==target,"拒绝重定向实例路径 "+name)
        self.lock=(root/"instance.json").open()
        fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        meta=json.load(self.lock)
        self.owner=meta.get("owner","")
        if not (meta.get("edition")=="community" and meta.get("version")==1 and re.fullmatch("[a-f0-9]{32}",self.owner)):
            self.lock.close()
            raise RuntimeError("实例标记无效")
        self.prefix="dskc-"+self.owner[:12]+"-"
        self.label=LABEL+"="+self.owner
        self.c=validate(meta["config"])
        self.img=meta["images"]
        self.lab=self.c["mode"]=="lab"
        self.mods=self.c["modules"]
        self.gw,self.patch=catalogue(self.mods,self.lab)
        self.models=[m["model_name"] for m in self.gw["model_list"]]
        self.net={"cell":True,"sql":True,"upstream":self.lab,"internet":self.lab}
        self.vol=["sessions","pgdata"]
        self.links={"db":["sql"],"proxy":["internet","cell"]}
        if self.lab:
            self.links["fixture"]=["upstream"]
        self.links.update(gateway=["upstream","sql","cell"],dsh=["cell"])
        self.code=root/"code"
        self.cred=root/"state/.credentials.yaml"
        self.profile=root/"state/profiles/web/cordis.patch.yml"
        self.owned={}

    def name(self,key):
        return self.prefix+key

    def scan(self):
        for kind,names in [("network",self.net),("volume",self.vol),("container",self.links)]:
            fmt="{{.Name}}" if kind!="container" else "{{.Names}}"
            ls=["ls"]+(["-a"] if kind=="container" else [])
            found=set(pm(kind,*ls,"--filter","label="+self.label,"--format",fmt).splitlines())
            self.owned[kind]={k for k in names if self.name(k) in found}

    def exec(self,key,*args,**kwargs):
        require(key in self.owned["container"],"目标容器不属于当前实例 "+key)
        return pm("exec",*(["-i"] if "data" in kwargs else []),self.name(key),*args,**kwargs)

    def start(self,k,image,*args,cmd=()):
        if k in self.owned["container"]:
            if pm("inspect","--format","{{.State.Running}}",self.name(k))!="true":
                pm("start",self.name(k))
            return
        aliases=dict(gateway="litellm",proxy="egress-proxy",db="postgres")
        net=[]
        for n in self.links[k]:
            net+=["--network",self.name(n)+":alias="+aliases.get(k,k)]
        print("创建",k)
        # First use of keep-id may remap several GiB of image layers on Linux.
        pm("run","-d","--http-proxy=false","--pull=never","--name",self.name(k),"--label",self.label,*net,
           *args,self.img[image],*cmd,timeout=600)
        self.owned["container"].add(k)

    def boot(self):
        self.scan()
        require(not (self.r/"restore.pending").exists(),"恢复未完成，请勿启动")
        require(inspect_images(self.mods)==self.img,"镜像版本已变化，禁止隐式升级")
        require(json.loads((self.r/"config.yaml").read_text())==self.gw,"路由变动，请检查版本")
        if (self.r/"provisioned").exists():
            require(set(self.vol)==self.owned["volume"],"实例卷缺失，拒绝用空卷覆盖")
        for path in (self.r/"secrets/db.env",self.r/"secrets/proxy.env"):
            require(path.is_file() and path.stat().st_mode & 0o777==0o600 and path.stat().st_uid==os.getuid(),
                    "上游凭据权限错误")
        require((self.code/"templates/squid.conf").read_bytes()==(BASE/"templates/squid.conf").read_bytes(),
                "代理策略与当前版本不一致")
        for n,internal in self.net.items():
            if n not in self.owned["network"]:
                pm("network","create","--label",self.label,*(["--internal"] if internal else []),self.name(n))
        for v in self.vol:
            if v not in self.owned["volume"]:
                pm("volume","create","--label",self.label,self.name(v))
        self.start("db","db","--user=70:70",*HARD,"--env-file",self.r/"secrets/db.env","-v",self.name("pgdata")+":/var/lib/postgresql:U")
        self.start("proxy","proxy",*service_mapping("proxy"),"--security-opt=no-new-privileges","-v",f"{self.code}/templates/squid.conf:/etc/squid/squid.conf:ro")
        if "fixture" in self.links:
            self.start("fixture","dsh",*PRIVATE,"--entrypoint=node","-v",f"{self.code}/tests:/fixture:ro",cmd=["/fixture/fixture.mjs"])
        self.exec("db","sh","-ec","for i in $(seq 1 50); do pg_isready -h 127.0.0.1 -U litellm -d litellm && exit 0; sleep 1; done; exit 1")
        self.start("gateway","gateway",*service_mapping("gateway"),"--env-file",self.r/"secrets/proxy.env","-v",f"{self.r}/config.yaml:/app/config.yaml:ro",
                   "-p",f"127.0.0.1:{self.c['gateway_port']}:4000",cmd=["--config","/app/config.yaml","--port","4000"])
        print("等待数据库迁移和 LiteLLM 就绪")
        self.exec("gateway","python","-c","""import time,urllib.request
for _ in range(120):
 try:
  if urllib.request.urlopen('http://127.0.0.1:4000/health/liveliness',timeout=2).status==200: break
 except OSError: pass
 time.sleep(1)
else: raise SystemExit(1)""",timeout=170)
        if not (self.r/"provisioned").exists():
            require(not self.cred.exists() and not self.profile.exists() and "dsh" not in self.owned["container"],"检测到既有 Cell，停止初始化")
            payload=dict(models=self.models,allowed_routes=["llm_api_routes"],key_alias=self.name("cell"))
            raw=self.exec("gateway","python","-c","""import os,sys,json,urllib.request as u
req=u.Request('http://127.0.0.1:4000/key/generate',data=sys.stdin.buffer.read(),headers={
 'Authorization':'Bearer '+os.environ['LITELLM_MASTER_KEY'],'Content-Type':'application/json'})
print(json.load(u.urlopen(req,timeout=20))['key'])""",data=json.dumps(payload))
            require(re.fullmatch(r"sk-[a-zA-Z0-9_-]+",raw),"生成 Virtual Key 失败")
            write(self.cred,dict(version=1,refs={REF:raw},records={}))
            write(self.profile,self.patch)
            if "go" in self.mods:
                write(self.profile.parent/"go-session.mjs",(self.code/"go-session.mjs").read_text())
            write(self.r/"provisioned","1")
        require(self.cred.is_file() and self.profile.is_file(),"Cell 配置丢失，拒绝重置")
        web=self.c["web_port"]
        proxy="http://egress-proxy:3128"
        no="litellm,localhost,127.0.0.1"
        settings=dict(DSH_PUBLIC_URL=f"http://127.0.0.1:{web}/",HTTP_PROXY=proxy,HTTPS_PROXY=proxy,
                      http_proxy=proxy,https_proxy=proxy,NO_PROXY=no,no_proxy=no,NODE_USE_ENV_PROXY="1")
        opts=[]
        for k,v in settings.items():
            opts+=["-e",k+"="+v]
        for src,dst in [("workspace","/workspace"),("state","/state/dsh"),("cache","/cache"),("home","/home/node")]:
            opts+=["-v",f"{self.r}/{src}:{dst}:rw"]
        self.start("dsh","dsh","--init",*USER,*HARD,*opts,"--tmpfs=/tmp","-p",f"127.0.0.1:{web}:3080",
                   "-v",self.name("sessions")+":/state/dsh/sessions:U")
        from operations import web
        web(self)
        print("启动完成",self.prefix,len(self.models),"条路由",self.c["mode"])

    def stop(self,remove=False,purge=False):
        self.scan()
        names=[self.name(k) for k in reversed(self.links) if k in self.owned["container"]]
        for group in (("dsh",),("gateway",),("fixture","proxy","db")):
            batch=[self.name(k) for k in group if self.name(k) in names]
            if batch:
                pm("stop","-t","8",*batch)
        if remove and names:
            pm("rm",*names)
        if remove:
            for n in self.owned["network"]:
                pm("network","rm",self.name(n))
        if purge:
            for v in self.owned["volume"]:
                pm("volume","rm",self.name(v))
            self.scan()
            require(not any(self.owned.values()),"资源未清空")
            print("本实例的容器、网络与卷已清理。私有目录仍保留。")


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["install","up","stop","down","purge","verify","report","open","backup","restore","upgrade","status"])
    parser.add_argument("instance")
    parser.add_argument("--config",type=Path,default=BASE/"config.example.json")
    parser.add_argument("--confirm")
    parser.add_argument("--source",type=Path)
    args=parser.parse_args()
    require(re.fullmatch("[a-z][a-z0-9-]{1,39}",args.instance),"请指定独立实例名")
    chosen=Path(os.environ.get("DSHKIT_HOME",Path.home()/".dshkit-community")).expanduser()
    require(chosen.is_absolute() and not chosen.is_symlink(),"需要独立的绝对路径")
    home=chosen.resolve()
    require(not home.exists() or (home.is_dir() and home.stat().st_uid==os.getuid()
            and not home.stat().st_mode & 0o077),"DSHKIT_HOME 必须归当前用户所有且权限为 0700")
    require(home.is_absolute() and not home.is_relative_to(BASE) and ":" not in str(home),"实例目录须在源码外")
    require(args.instance!="snapshots" and not (home/"snapshots").is_symlink(),"保留目录名或目录不安全")
    root=home/args.instance
    require(not root.is_symlink(),"实例目录不得为链接")
    require(pm("info","--format","{{.Host.Security.Rootless}}")=="true","需要运行中的 rootless Podman")
    action=args.action
    if action in ("install","up","restore","upgrade"):
        check_subids()
    if action in ("install","restore","upgrade"):
        home.mkdir(mode=0o700,parents=True,exist_ok=True)
    if action=="install":
        init(root,validate(json.loads(args.config.read_text())))
    if action in ("restore","upgrade"):
        from snapshot import restore
        return restore(root,args.source,action=="upgrade")
    s=Stack(root)
    if action in ("install","up"):
        s.boot()
    elif action in ("down","stop","purge"):
        if action=="purge":
            require(args.confirm==s.prefix.rstrip("-"),"永久删除本实例的卷需指定 --confirm "+s.prefix.rstrip("-"))
        s.stop(action!="stop",action=="purge")
    else:
        s.scan()
        if action=="backup":
            from snapshot import backup
            return backup(s)
        if action=="status":
            print(s.prefix,s.c["mode"],s.owned)
        else:
            from operations import operate
            operate(s,args)


if __name__=="__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError, sp.SubprocessError) as err:
        sys.exit("停止 · "+(str(err) if isinstance(err,(RuntimeError,OSError)) else type(err).__name__))
