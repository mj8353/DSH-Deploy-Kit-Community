# 安全边界 · Community v0.2.0-beta.2

本版供单用户隔离实验。请在自有测试环境使用合成数据，先审阅依赖扫描结果。发现问题时暂停上线，私下向维护者提供版本、平台、失败步骤和脱敏错误。请勿在公开渠道发送利用细节、实例文件、令牌、日志、聊天或备份。当前没有公开漏洞收件地址。

## 权限与数据

- 可信端包括操作系统管理员、当前用户、容器引擎、部署脚本、镜像及网关。能控制 Podman 的人可读网关环境。API 密钥存放在实例 secrets 目录内的明文文件中。使用加密磁盘并限制文件访问。实例目录 0700，凭据文件 0600。
- Cell 中的进程可以使用其 Virtual Key 和读写项目、会话及用户状态。仅挂载独立目录及会话卷。不要复制个人目录、引擎接口、其他服务状态或真实机密进去。保护带 token 的本机 Web 链接。回环绑定仍允许本机其他进程连接。
- 网关直接访问选定服务。lab 的四张网络均为 internal。live 允许 Squid 访问公网，允许模型请求传输输入，无法防止可联网的 Agent 外传数据或自行联系其他服务。禁止私网目标的规则不等同于域名白名单。模板关闭常规访问日志，错误日志、网关数据库和工具输出仍应按敏感数据处理。
- 禁止将 lab 原地切换成 live。只在另行授权且风险接受后新建实例。API Key 按最小额度分配，定期轮换。疑似泄露时停止实例，撤销上游密钥，重建实例并复核调用记录。
- 仅接受本人在可信设备创建且始终受控的社区版离线备份。清单不提供身份认证，备份含明文秘密。不要导入他人归档。工作区可包含不可信脚本与链接，勿在宿主运行。

## 供应链与验证

首次构建运行上游程序。LiteLLM、Squid 以及构建所用的 Node 和 PostgreSQL 基础镜像固定 ARM64 摘要。DSH 按源提交检出，应用受控补丁，并在构建前验证三个文件的 SHA-256。DSH 和数据库校验本地构建配方标签，信任本地镜像存储。标签无法证明镜像来源。上游 APT 仓库、包管理工具和其他构建输入仍可能变化。在专用空白机器复核下载、镜像扫描和安装。只在可信终端执行校验过的包。

使用 python3 -IB tests/check-clean.py 检查发布文件范围与敏感信息模式，再依 README 运行单元测试和 lab 实测。静态检测存在漏报。容器检查以当前配置为准，不能替代长期监控、独立安全评估或对上游依赖的复核。

[Podman 网络说明](https://docs.podman.io/en/latest/markdown/podman-network-create.1.html) · [项目来源](NOTICE.md)

## beta.2 发行检查

请在专用 ARM64 Linux 环境使用同一发行包构建并扫描。预先验证 [Trivy](https://github.com/aquasecurity/trivy/releases/tag/v0.77.0) 的发行摘要。以下示例使用 0.77.0，假设 trivy 已装入 PATH。执行前预留至少一个完整运行镜像大小的额外磁盘空间。首条命令需要网络。先完成镜像准备，等扫描结束后再启动部署验收。

```sh
trivy image --disable-telemetry --download-db-only
trivy --version
python3 -IBu tests/audit.py --output "$DSHKIT_HOME/audit-beta2"
```

审计目录必须为源码外的新路径。扫描器只在准备漏洞库时需要联网。审计工具以镜像 ID 导出并核对扫描对象，禁用更新、外部依赖查询和遥测。源码做文件清单、敏感模式和密钥扫描。运行镜像按软件包进行漏洞匹配，不使用豁免清单。原始 JSON 留在私有报告目录，含本机路径或疑似密钥时严禁外发。summary.json 的记录依次为等级、公告、包名、版本、修复版本和类型。

代理镜像没有常规 dpkg 数据库，附加检查从锁定镜像的 /usr/share/rocks/dpkg.query 提取 75 个已安装包，按 Ubuntu 26.04 ARM64 生成仅含二进制包名、版本和架构的清单再扫。缺少完整源包信息，可能有误报和漏报。工具拒绝包数不符、部分清单缺失、beta.1 的 16 个公告再次出现或出现其他 CRITICAL 项。HIGH 等其余记录必须单独评估。此脚本不代替完整软件成分分析、人工评估或内核更新。

[Debian 内核公告一](https://security-tracker.debian.org/tracker/CVE-2026-143060) 和 [公告二](https://security-tracker.debian.org/tracker/CVE-2026-157469) 的旧镜像命中来自 linux-libc-dev 头文件。运行层移除头文件无法更新宿主内核。请单独核对实际运行 Podman 的 Linux 内核与发行商公告，Mac 需核对虚拟机内核。安装脚本不会修改内核、系统映射或其他实例。构建阶段使用的工具链和基础镜像属于独立信任范围，运行层扫描不覆盖这些临时层。

[LiteLLM 1.115.1 依赖](https://github.com/BerriAI/litellm/blob/v1.115.1/pyproject.toml) · [MeteorJSON 变更记录](https://github.com/trailofbits/meteorjson/blob/main/CHANGELOG.md) · [Vite 公告](https://github.com/advisories/GHSA-p4f5-76q4-ffq7) · [cross-spawn 公告](https://github.com/advisories/GHSA-ghv9-86vm-4v8m)
