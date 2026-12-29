# DSH Deploy Kit Community v0.2.0-beta.2

[English](README.en.md) · [AI 安装指引](AGENTS.md) · [安全边界](SECURITY.md) · [运维](docs/operations.md) · [来源](NOTICE.md)

面向个人开发机的社区预览版。把 DSH 放进独立容器，通过 LiteLLM 访问用户选择的模型。默认 lab 使用本地模拟回答，无需上游账号。建议只在专用 ARM64 测试机评估，先核对发布方提供的 SHA-256 和来源。首次测试仅用合成数据，先阅读[安全与依赖复核](SECURITY.md)。

    本机 127.0.0.1:23080 → DSH Cell ─┬→ LiteLLM ← 127.0.0.1:24000
                                    │     ├→ PostgreSQL
                                    │     └→ lab 模拟服务 / live 选定 API
                                    └→ Squid → 仅 live 具备公网出口

每个实例单独分配网络、卷、Virtual Key 和随机资源标签。不会接管已有服务。共享调度器只作为可复用的独立代码和测试提供，三个 API 渠道均由网关直接调用。部署不需要自建调度服务。

## beta.2 兼容性

本版面向全新 Linux ARM64 实例。LiteLLM 更新至 1.115.1，PostgreSQL 18.7 使用 Alpine 基础镜像并以 UID 70 直接运行。DSH 使用 Debian 13 slim 运行层，保留 Node、pnpm、Python、venv、Git 和 curl。编译工具、OpenSSH 客户端、uv、mise 和内置腾讯会议命令行不随运行镜像提供。需要这些工具的工作流未纳入验收。构建脚本复核上游源码补丁和依赖锁定结果。

**请勿在 beta.1 或其他既有实例上原地替换镜像或数据卷。** 数据库系统库、用户和文件归属变化。使用新目录、新端口和新卷，原版本留作回滚。同版备份的 restore 和 upgrade 仍要求完全相同的本地镜像 ID。

## 开始前先选目录和确认权限

先按本节选择私有目录。然后按自己的平台完成准备，最后执行[镜像检查与下载](#镜像检查与下载)和[一次完整演练](#一次完整演练)。

首次 lab 演练按本页与 [AGENTS.md](AGENTS.md) 即可完成。进入解包后的 DSH-Deploy-Kit-Community 目录。后续命令在同一个终端执行。不要将密钥、登录链接或现有服务目录复制到演练环境。

**先选一个空白的实例目录。** 它必须在源码目录外、归当前用户所有，并且能被 Podman 挂载。下面的命令每次都会新建一个目录，只在首次准备时运行一次。记录输出的绝对路径。

```sh
umask 077
DSHKIT_HOME=$(mktemp -d "$HOME/dshkit-community.XXXXXXXX") &&
  export DSHKIT_HOME &&
  printf '实例目录 %s\n' "$DSHKIT_HOME"
```

若创建失败或没有打印实例目录，请停止。重开终端时用 `export DSHKIT_HOME="之前记录的绝对路径"` 恢复设置。未设置时，工具默认使用 `~/.dshkit-community`。不要在恢复原实例时再生成新目录。

**本地权限**　终端必须能连接 Podman，并允许 Node 和 Python 在 127.0.0.1 上临时监听。若遇到访问 Podman socket、虚拟机锁文件或 listen EPERM 被拒绝，请在获准访问本机 Podman 和回环端口的终端重试对应命令。不要使用 sudo 启动 Kit，不要改变原有网络隔离。若出现 Address already in use，检查 config.example.json 中的 web_port 和 gateway_port。只在本次解包副本内改为其他空闲端口，继续使用 lab。

## 基础环境

推荐 4 CPU、9 GiB 内存和至少 40 GiB 空闲磁盘。需要 Git、Python 3.10+、Node.js 24.2+ 和运行中的 rootless Podman。Python 只用标准库。先检查现有环境，缺失时再安装。

```sh
git --version
python3 --version
node --version
podman --version
```

### Apple Silicon Mac

在全新 Mac 上，如没有开发工具，可运行 xcode-select --install 并完成系统提示。按 [Homebrew 安装说明](https://brew.sh/) 安装和配置 brew，再用 `brew install podman python node` 补齐缺项。先运行 podman machine list。仅在没有 Podman 虚拟机且已确认资源分配时运行以下两条命令。若已有机器处于停止状态，先确认用途再启动。已有运行中的引擎无需重启。

```sh
podman machine init --cpus 5 --memory 12288 --disk-size 100
podman machine start
```

### Debian 13 ARM64

以下是 Debian 13 ARM64 上复现 lab 的准备步骤。Linux 直接运行 rootless Podman，跳过上面的 Homebrew 和 podman machine 步骤。Mac 专用的浏览器打开流程不在 Linux 验收范围。使用有正常登录会话的普通用户，先按开头设置实例目录。不要用 root 运行工具箱。

1. 仅在自己的测试机中安装依赖。先确认系统、机器架构及磁盘空间。下例使用 Debian 的包仓库和 Node 官方 ARM64 压缩包。先确认有联网和安装权限。

```sh
uname -m
df -h /
sudo apt-get update
sudo apt-get install -y --no-install-recommends podman catatonit uidmap slirp4netns passt netavark aardvark-dns dbus-user-session fuse-overlayfs git curl ca-certificates xz-utils python3
```

2. 确认 `command -v catatonit` 有输出。精简安装可能遗漏 DSH 的 `--init` 所需的这个程序。再确认普通用户的 rootless 映射。新装 dbus-user-session 后若提示 systemd 用户会话或 D-Bus 不可用，请重新登录。在新测试机上也可执行 `systemctl --user daemon-reload` 和 `systemctl --user start dbus.socket`。

Linux 下，Kit 会将当前用户映射到固定镜像内的非特权服务账号，让 LiteLLM 与 Squid 只读访问各自的 600 配置文件。不要把配置文件改成所有人可读。

本版固定的 Squid 镜像含 UID/GID 为 584792 的文件。仅有默认的 65536 个从属 ID 会导致解包失败。构建前运行以下只读检查，UID 和 GID 都应显示 OK。Mac 使用的 Podman Machine 可以在对应虚拟机内执行相同的只读检查。

```sh
for kind in uid gid; do
  podman unshare cat "/proc/self/${kind}_map" |
    awk -v kind="$kind" '$1 <= 584792 && 584792 < $1 + $3 {ok=1}
      END {print kind, ok ? "OK" : "STOP"}'
done
```

若有 STOP，先暂停下载。由管理员检查 /etc/subuid、/etc/subgid 及所有本地用户和组，给当前用户分配足量、互不重叠的从属 UID 与 GID。验证机分配了 1048576 个从属 ID。不要照搬别人的起始编号。仅在这台全新专用机确认没有其他容器后，由该普通用户执行 `podman system migrate` 使映射生效，重新检查后继续。该命令可能停止当前用户的容器。不要在已有服务的环境中直接执行，也不要改用特权模式。

3. 如果没有兼容版本的 Node，在全新的 ARM64 测试机上可按以下步骤安装到独立目录。先核对官方 SHA-256 清单，校验失败时停止。每次新开终端都需恢复 PATH 和 DSHKIT_HOME。

```sh
export NODE_DIR="$HOME/dshkit-node24"
(
  set -eu
  mkdir -m 700 "$NODE_DIR"
  cd "$NODE_DIR"
  url=https://nodejs.org/dist/latest-v24.x
  curl -fsSL --retry 2 "$url/SHASUMS256.txt" -o SHASUMS256.txt
  file=$(awk '/linux-arm64.tar.xz$/ {print $2}' SHASUMS256.txt)
  test -n "$file"
  curl -fsSL --retry 2 "$url/$file" -o "$file"
  grep -F " $file" SHASUMS256.txt | sha256sum -c -
  tar -xJf "$file" --strip-components=1
)
export PATH="$NODE_DIR/bin:$PATH"
node --version
```

4. 切回解包目录。空机上先用 podman images、podman ps -a 和 podman volume ls 记录初始状态。

## 镜像检查与下载

确认下面第一条命令输出 true。检查 [默认配置](config.example.json) 的 mode 为 lab，默认端口为 23080、24000，检查 [镜像清单](images.json)。第二条命令仅检查本机镜像。

```sh
podman info --format '{{.Host.Security.Rootless}}'
python3 -IB prepare.py
```

如果仅缺镜像，在获准联网并核对磁盘空间后再运行下一组命令。第一次从源码构建及拉取镜像需要网络、磁盘空间和数分钟以上的时间。下载源包括 GitHub、容器镜像仓库和软件包服务。构建过程会执行上游代码。已具备镜像时跳过。若校验失败，请检查来源和版本，不要绕过检查或删除其他服务的镜像。

```sh
python3 -IB prepare.py --fetch
python3 -IB prepare.py
```

在 Linux 上，准备程序会在下载前检查从属 ID 映射。构建 DSH 时，只有私有临时目录中的公开源码使用 022 掩码检出，避免镜像里的非特权用户读不到源码。实例的 077 掩码和私有文件权限保持不变。--fetch 完成后会用无网络、无宿主挂载的临时容器检查源码是否可读。

安装阶段按镜像 ID 启动，禁止自动拉取。LiteLLM 和 Squid 检查镜像摘要，两个本地构建检查配方指纹，DSH 还检查源码 revision，首次安装还会记录所有本地镜像 ID。基础构建依赖和标签仍可能变化，未保证跨平台或逐字节一致。

## 一次完整演练

以下命令按顺序执行，任何一步失败就停在该步排查。保持上面设置的 DSHKIT_HOME，端口空闲，切勿输入真实凭据。

```sh
python3 -IB tests/check-clean.py
python3 -IB tests/unit.py
node --test shared/test.mjs
python3 -IBu tests/rehearse.py
```

最后一条会创建随机名称的空白实例。用 DSH 自带 pi-ai 对配置中的所有路由逐条做流式测试，并在 PostgreSQL 核对调用记录。默认三个模块共 27 条路由，预期 54 次成功、0 次失败。请以实际输出判断。完成后保留实例和本地报表，打印对应清理命令。记录实例名，后续使用 ./kit status 实例名 复核。再次执行演练会新建另一个实例。

## 自选渠道与日常操作

| 模块 | 路由 | live 所需凭据 |
|---|---|---|
| openai | 2 条 Responses 路由 | OpenAI API Key |
| gemini | 1 条兼容 Chat Completions 的路由 | Gemini API Key |
| go | 24 条带 go- 前缀的路由 | 本人的 OpenCode Go Console Key |

先检查 [路由](routes.py) 和 [Go 清单](go_models.json)。模型可用性、能力、留存及收费可能变化。Go 需要稳定会话 ID，扩展仅向本地网关的 Go 渠道加入会话头。报表统计本实例记录，不查询供应商账户余额。默认不自动切换渠道。

只想验证一个模块时，在空闲端口 23081、24001 上执行以下命令。与全量演练使用不同的实例名。

```sh
./kit install sample --config tests/minimal.json
./kit verify sample
./kit report sample
./kit status sample
./kit down sample
```

用 ./kit up sample 重建容器。down 保留实例文件和卷。stop 仅停止容器。purge 会删除指定实例的卷，须额外确认。详细步骤见[维护说明](docs/operations.md)。在 Mac 上 ./kit open sample 会打开本机认证链接。无桌面的 Linux 可在本人私密终端从本实例 DSH 启动日志查看登录链接，使用本机浏览器或受信 SSH 回环转发，勿转发日志给他人或 AI。

live 是单独实例。完成镜像复核、取得明确授权后，复制示例配置到源码外的私有路径，将 mode 改为 live，modules 仅列本人所需渠道，指定两个空闲回环端口。用 ./kit install 新实例名 --config 私有配置路径 在个人终端输入密钥。不要把密钥填在配置、聊天或命令行中。live 的 verify 只做本地鉴权、模型清单与隔离检查。真实推理由本人另行发起，可能收费。

## 已知限制

本版本的验收目标是 Debian 13 ARM64 上的 lab。Mac 步骤供参考。未验证 x86、Windows、多人共享、真实计费或外网服务。无自动更新。模型目录和镜像升级需要重新测试。请勿使用其他版本的实例目录或备份。未签名的校验和只能核对文件一致性。
