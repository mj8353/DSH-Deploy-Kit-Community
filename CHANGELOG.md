# v0.2.0-beta.2

- 将 LiteLLM 更新到 1.115.1，切换到随上游提供的 MeteorJSON。数据库基于 PostgreSQL 18.7 Alpine，移除 gosu，直接以 UID 70 运行。
- DSH 使用 Debian 13 slim 运行层。锁定 Vite、esbuild、cross-spawn 和构建配方。取消内置腾讯会议命令、编译工具、OpenSSH、uv 及 mise。详见 README 的兼容性说明。
- 加入针对 beta.1 的 16 个公告和新增严重项的离线检查。要求全新安装，不支持旧卷原地迁移。默认 lab 安全边界不变。

# v0.2.0-beta.1

首次社区预览。提供 rootless Podman 隔离部署、LiteLLM Virtual Key、三个可选 API 渠道、模拟演练、静态用量报表和同版本离线恢复。独立实例格式、默认目录和资源标签。默认关闭代理访问日志。包含面向 AI 操作员的安装指引与独立调度器测试。

仅建议隔离 lab。未验证真实账户和收费，镜像风险须在开放使用前复核。运行前阅读 [安全说明](SECURITY.md)。
