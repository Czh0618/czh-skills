# 本机私有配置说明（`~/.config/api-self-test/profiles.json`）

该文件仅保存在开发者本机，**严禁提交到任何代码仓库**。通过将环境域名、K8s 命名空间、数据库连接名、本地仓库路径和鉴权方式集中到此处，保持 `api-self-test` Skill 本身完全通用且零敏感信息。

## Schema 模板

```json
{
  "default_env": "dev1",
  "profiles": {
    "dev1": {
      "allowed": true,
      "gateway_base_url": "https://api-dev1.example.com",
      "default_headers": {
        "clienttype": "DESKTOP"
      },
      "auth": {
        "mode": "browser_or_env",
        "env_var": "API_SELF_TEST_DEV1_TOKEN",
        "token_header": "Authorization",
        "token_prefix": "Bearer ",
        "browser_origin_hint": "dev1.example.com"
      },
      "user_mock": {
        "enabled": true,
        "mock_url": "/api/admin/user-mock/mock",
        "current_url": "/api/admin/user-mock/get",
        "restore_url": "/api/admin/user-mock/exit"
      },
      "repos": {
        "bff": "/abs/path/to/bff-repo",
        "services": [
          "/abs/path/to/domain-service-repo"
        ]
      },
      "dbx_connection": "dev1",
      "k8s": {
        "namespace": "app-dev1",
        "default_deployments": ["bff-service", "domain-service"]
      },
      "write_guard": {
        "require_target_ids": true,
        "confirm_on_global_or_notify": true
      }
    }
  }
}
```

## 字段说明

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `allowed` | 是 | 安全白名单开关。必须显式为 `true` 才允许调用；`uat`/`prod` 永远禁止设为 `true` |
| `gateway_base_url` | 是 | dev 环境网关基址，所有 BFF 相对路径均拼接于此 |
| `auth.mode` | 是 | `env`（读环境变量）、`browser`（从已登录浏览器页签提取会话凭证）、`browser_or_env`（优先环境变量，缺失则从浏览器提取） |
| `auth.token_header` | 是 | 鉴权 Header 名（如 `Authorization`、`token`） |
| `auth.browser_client` | 否 | 记录已验证的页面与现有请求客户端位置；浏览器会话或前端版本变化后重新发现 |
| `user_mock` | 否 | 若系统支持管理员模拟切换用户，配置 mock/查询/还原路径，切角后由 Skill 自动还原 |
| `default_headers` | 否 | 依目标网关源码或实际请求填写客户端类型等 Header，值与大小写以该系统契约为准 |
| `repos.bff` | 是 | 本地 BFF 仓库绝对路径，用于反查对外 URI 与出入参 DTO |
| `repos.services` | 否 | 本地业务微服务仓库路径列表（默认优先包含当前工作目录） |
| `dbx_connection` | 否 | DBX MCP 中配置的只读校验连接名 |
| `k8s.namespace` | 否 | 本地 `kubectl` 查询 dev 日志使用的命名空间（严禁填线上命名空间） |
