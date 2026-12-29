# 来源与授权范围

本仓库的原创部署代码、测试与文档采用 [MIT](LICENSE)。上游软件、服务、模型、商标与账号分别适用其自身条款。项目由社区维护，与上游及模型提供方没有官方隶属关系。

- [DeepSeek Harness Privacy Fork](https://github.com/masszhou/deepseek-harness-privacy/tree/6f66f4d63f4096dfde859912fdac3d9b39f4c60b) 提供 Runtime Cell 设计和 DSH 构建源。感谢 masszhou 和原项目贡献者。
- [Squid 配置来源](https://github.com/masszhou/deepseek-harness-privacy/blob/6f66f4d63f4096dfde859912fdac3d9b39f4c60b/container/services/egress-proxy/squid.conf) 的 MIT 声明完整保存在 [templates/LICENSE.upstream](templates/LICENSE.upstream)。本版关闭访问日志。版权声明仍归原作者。
- [Podman](https://podman.io/)、[LiteLLM](https://github.com/BerriAI/litellm)、[PostgreSQL](https://www.postgresql.org/)、[Squid](https://www.squid-cache.org/)、[Node.js](https://nodejs.org/) 及镜像依赖由部署者自行获取。包内没有这些镜像、源码树、二进制、密钥或账户授权。固定版本见 [images.json](images.json)。如再分发构建物，应另行核对镜像及随附依赖许可。
- API 模型清单是本版配置快照。使用者自行确认所选渠道、模型、区域、隐私和付费规则。[OpenCode Go 第三方工具](https://opencode.ai/docs/console/harnesses/) 和 [LiteLLM 会话头说明](https://opencode.ai/docs/console/gateways/) 用于核对接口兼容性。项目不授予任何服务的转售、账户共享或再分发权限。

- build/DSH.Containerfile 基于上述提交的 [Dockerfile](https://github.com/masszhou/deepseek-harness-privacy/blob/6f66f4d63f4096dfde859912fdac3d9b39f4c60b/Dockerfile) 修改，锁定构建镜像并缩减运行层。build/deps.patch 修改该提交的 pnpm 工作区、锁文件与桌面欢迎页编译目标。上游 MIT 声明保存在 templates/LICENSE.upstream。第三方依赖适用各自的许可。Trivy 需另行安装，包内不附带扫描器或漏洞库。
