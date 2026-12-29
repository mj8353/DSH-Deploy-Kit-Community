# 运维与安全说明

## 隔离范围

每个实例由一个随机标识和独立 Podman 标签标记。工具只按本实例标记和预期名称操作资源。保管好实例目录的 instance.json。控制 Podman 的宿主账户和本地管理员属于信任边界。所有实例仍共享同一 Podman 虚拟机和硬件资源。

| 网络 | 成员 | lab | live |
|---|---|---|---|
| cell | DSH、Squid、LiteLLM | internal | internal |
| sql | LiteLLM、PostgreSQL | internal | internal |
| upstream | LiteLLM、可选演练服务 | internal | bridge，不装演练服务 |
| internet | Squid | internal | bridge |

宿主机只发布两个回环端口。DSH 非特权运行，删除 capabilities、禁止提权，仅挂载 workspace、home、state、cache 和专用 sessions 卷。访问模型只使用网关签发的 Virtual Key，明确限定模型并只允许 llm_api_routes。LiteLLM 保存 API 密钥。

live 允许 Cell 经 Squid 访问公网。Agent 可读取项目和 Virtual Key，能通过允许的渠道发送内容。请勿将不允许外发的文件、宿主凭据、敏感备份或 Podman 控制接口交给 Cell。lab 关闭了四张网络的外部路由，仍会通过本机回环提供 Web 和网关。运行实例前应审查来源和模板。端口检查只能用于发现本机冲突。

## 停机备份、升级与回滚

1. 结束任务，确保项目文档、会话和数据库没有其他写入者。运行 ./kit down sample，再运行 ./kit backup sample。保持足够磁盘空间。
2. 记录命令打印的目录，将其设为 SNAPSHOT。备份包含工作区、API 密钥、主密钥、数据库和会话。它是未加密的私有副本。不要分享，也不要加入版本控制。校验清单能检测损坏，不能认证来源。只恢复自己在受信主机创建并且没有被替换过的备份。
3. 恢复时运行 ./kit restore recovered --source "$SNAPSHOT"。使用新工具箱的兼容代码时可改用 ./kit upgrade next --source "$SNAPSHOT"。首次启动前检查资源标识。原实例保持关闭，两个副本不能同时使用同一组账号与端口。
4. 按实际目标名运行 ./kit up next 和 ./kit verify next，检查会话、工作区和用量。如需回滚，先 down 新实例，再使用原版本工具箱 up 原实例。上游密钥轮换不会随备份回滚。只还原同一授权范围内的备份。
5. 当前升级只适用于同一运行时镜像、相同模型路由和受支持的实例格式。工具不会隐式替换数据库主版本、重发 Virtual Key、迁移历史部署或覆盖已有实例。备份不包含镜像本身。跨机器恢复还需相同的镜像 ID。

## 故障排查

- 首次创建容器时 Linux 可能需要重映射数 GiB 的镜像层。单次创建最多等待 600 秒。请把磁盘密集型镜像导出或扫描与安装分开进行。

- 启动前使用 python3 -IB prepare.py 核对镜像。只认正在使用的 rootless Podman 连接，切换连接可能看不到原实例。先检查连接，切勿直接重置虚拟机。
- 目录冲突时运行 ./kit status 实例名，检查本实例资源。不要对同一目录重新 install。普通重启或容器中断可用 up。检测到已有配置、卷缺失或迁移中断时，先保留现场，使用完好备份恢复到新名称。
- Web 未登录返回 401 属正常。仅 macOS 桌面可用 ./kit open 实例名打开含本机登录参数的地址。不要发出日志或带参数的地址。虚拟密钥访问网关管理接口预期 403。
- 报表存在入库延迟。生成静态 HTML 不会发送模型请求。演练使用固定的合成用量，不能估算真实的费用、缓存效果和订阅余额。
- 彻底移除前先撤销不再使用的 API Key。purge 需精确输入 status 显示的实例前缀去掉末尾短横线。purge 不会删除工作区、主机凭据和备份。确认无需恢复后由本人处理该实例私有目录。不要使用全局 prune。
