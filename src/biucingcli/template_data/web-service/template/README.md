# {{PROJECT_NAME}}

End-user backend API: OpenAPI, OIDC, PostgreSQL browser sessions and mobile JWT access tokens.
No business models or browser frontend are generated. Production deployment/HA is a later stage.

## Local login

Run `./scripts/task bootstrap` then `./scripts/task dev`. It initializes local PostgreSQL, runs the
migration, and starts a development-only Dex IdP. `worktree-info` shows the application endpoint.
Web/IdP ports are distinct deterministic loopback ports derived from the worktree; override HOST_PORT
and IDP_PORT if occupied. Each worktree has its own Dex/PG. `WEB_ORIGIN` and `OIDC_CALLBACK` are
computed for this local endpoint; the callback is always the exact origin plus `/auth/callback`.
Open `http://localhost:<app-port>/auth/login`; local Dex credentials:
`developer@example.test` / `local-development-only`. These fixtures never belong in production.
Use localhost consistently, not 127.0.0.1, for browser cookie/origin matching.

Dex is absent from runtime Compose. Production supplies external OIDC configuration with HTTPS,
a confidential client secret via OIDC_CLIENT_SECRET_FILE, secure cookies and an exact origin/callback.
Overrides also include OIDC_ISSUER, OIDC_JWKS, OIDC_AUTHORIZE_URL, OIDC_TOKEN_URL, WEB_ORIGIN,
OIDC_CALLBACK. Configure client ID, access-token audience and secure mode in YAML.
JWKS/token endpoints may use explicitly configured internal DNS for local Dex; never accept them from
request input. The configured issuer is checked exactly. Production endpoints must use HTTPS.

## Identity and sessions

Authorization-code login uses S256 PKCE, random state/nonce and a separate browser-binding cookie;
login attempts are short-lived and atomically consumed, so callbacks cannot be replayed.
Only a fixed configured callback is accepted; there is no arbitrary return_to redirect.
Successful login rotates a 256-bit opaque session, stores only its hash in PostgreSQL and discards
all provider tokens. **No refresh token is requested or stored; there is no refresh endpoint.**
Sessions have an absolute deadline of at most one hour and no later than the ID token expiry.
Extending a session requires a new complete login. This avoids provider refresh-token races and
secret-at-rest rotation until an actual downstream token-use requirement is introduced.

`__Host-session` is Secure/HttpOnly/SameSite=Lax/Path=/ with no Domain in production.
Local HTTP uses a separately named dev cookie. GET /auth/session returns verified issuer/subject
and a CSRF token with no-store caching. Cookie-authenticated writes require both exact Origin and
X-CSRF-Token; POST /auth/logout deletes the shared record. There is no implicit cookie/bearer mixing.
Exact CORS is limited to the configured origin. A forged X-User-* header is stripped at the boundary.
Shared sessions work across replicas; logout and absolute expiry are effective on subsequent reads.
Schedule `/app/session-cleanup` as one external maintenance job, not a loop inside every API replica.
Session/login expiry indexes support this cleanup; validity never depends on cleanup having run.

Mobile clients obtain access tokens from the external provider with their own authorization-code/PKCE
flow. This API accepts only RS256 RFC 9068 JWTs with typ=at+jwt, correct issuer/API audience, expiry,
not-before, subject and client_id. The API audience must differ from the browser OIDC client ID.
ID tokens and opaque access tokens are rejected. Dex is a local **browser-login** fixture; mobile JWT
purpose/key/failure tests use a separate signed test issuer. Do not reinterpret Dex ID tokens as API tokens.
Cached valid keys allow local verification during temporary IdP failure; unknown keys never bypass validation.
Existing unexpired sessions continue until their fixed deadline; new login may fail. Restart during an
IdP outage cannot rely on an in-memory JWKS cache from the previous process.

## HTTP contract

`api/openapi.json` is the public contract, with a committed released baseline under api/baseline.
`./scripts/contract` uses pinned oasdiff to reject breaking changes; Go tests validate real responses.
Update the baseline only as a reviewed API release, never automatically in generation/check commands.
Public: GET /api/v1/ping, GET /auth/login, GET /auth/callback. Protected: GET /auth/session,
POST /auth/logout. Everything else is denied by default. The old in-memory user CRUD is removed.
Add application authorization per resource; a valid login is not permission to access arbitrary data.

Compatibility: additive optional fields within /api/v1; breaking semantics require a new API version.
Use strict DecodeJSON for new JSON inputs (one document, reject unknown fields, optional Validate).
For list resources adopt opaque stable cursors only where needed. Creation may opt into scoped
Idempotency-Key plus request hash/retention; mutation may opt into ETag/If-Match and explicit conflict.
These are extension contracts, not pretend persistence implementations for every endpoint.

## Docker and configuration

Use `./scripts/task bootstrap`, `dev`, `logs`, `verify`, `integration`, `image`, `down`.
Docker + Compose + Git + Bash are sufficient; Make is an optional wrapper.
`dev/up` starts in the background. `verify` runs lint, race tests, contract checks and build;
`integration` starts isolated PostgreSQL and runs real database tests when enabled.
`./scripts/verify-container` uses a new project and removes only its own containers/volumes on exit.

Worktree path determines project, volume, cache and image names. The named developer user uses your non-root UID/GID.
Air sends SIGINT and waits before rebuilding. `down` retains data. Only
`CONFIRM_DELETE_DATA=yes ./scripts/task clean-worktree` removes this project's data/cache.
Never use that command against a production project. No database/admin ports are published.

`compose.dev.yaml` and `compose.yaml` are standalone, never implicit overlays.
`image` builds server and separate migration executables. `docker-run` runs local runtime fixtures,
executes migration once before starting the application, and uses a separate runtime Compose project.
It is not the production deployment pipeline. B20 provides production proxy, hardening and delivery.

Configuration order: CONFIG_FILE YAML → defaults → documented environment overrides.
Unknown YAML fields and invalid budgets fail startup. Common overrides: APP_ENV, SERVICE_NAME,
HTTP_PORT, ADMIN_ADDR, LOG_LEVEL, DATABASE_DSN, CACHE_DSN. Secret `_FILE` forms are supported;
setting both direct and file forms fails even when empty. Files are read once, limited to 64 KiB,
and errors/diagnostics never print their values. Rotate secrets by replacing mounts and restarting.
Do not commit `.secrets/`, `.env*` or private keys; they are excluded from the image context.
Production requires explicitly supplied database/cache secrets, PostgreSQL verify-full and Redis TLS;
local starter passwords are rejected. `/app/server check-config` performs safe validation only.

## PostgreSQL and migrations

Database `{{DATABASE}}`, cache `{{CACHE}}`. Redis remains a later adapter; it is not used for sessions.
Micro with database=none does not initialize a pool. PostgreSQL uses pgx; default max pool size 10,
query/transaction budget 3 seconds. Every repository operation must use Store.Context or Store.Within;
a parent deadline remains effective. Transaction failure/cancellation rolls back with a separate finite cleanup budget.
Pool lifetime/idle expiry and connection replacement permit reconnection after transient failures.

Budget all replicas together: `peak replicas (including rollout surge) × max_connections + migration/
maintenance/other clients < database max_connections - reserved connections`. Measure memory, queueing
and latency under load before raising the limit. Do not multiply pools inside one process.

Each generated service owns its database and roles. PostgreSQL service names are limited to 54
characters so role names fit the PostgreSQL identifier limit. Local init SQL creates `{{SERVICE_NAME}}_app`
(DML only) and `{{SERVICE_NAME}}_migrator` (schema owner), revokes PUBLIC database/schema access,
and sets default grants. The role names differ between services. Production provisioning must also
revoke PUBLIC CONNECT on every service database and grant only its owner/service roles; a shared
physical PostgreSQL cluster does not grant permission to read another service's tables.
Provision roles before migration; never use the local superuser or local passwords in production.
Runtime cannot CREATE tables or change schema_migrations. Backup/restore delivery is a later stage.

`./scripts/task migrate` is a development helper. Production runs `/app/migrate` from the same image
once in the release pipeline, with `MIGRATION_DSN_FILE`, `APP_ENV=production`, and
`DATABASE_RUNTIME_ROLE` if the provisioned runtime role differs from `{{SERVICE_NAME}}_app`.
Migration credentials are never injected into the API container. No API replica runs migrations.
SQL files are embedded in the migration binary. Advisory locking serializes concurrent runners;
a failed version stays dirty and blocks retry/startup. Inspect the failure, restore/repair under a
maintenance procedure, then explicitly set the reviewed version with the pinned migrate operator CLI.
No automatic force/down is provided. Take a backup before manual repair.

Application startup and readiness require a clean supported schema (currently version 1).
Upgrade with expand → data migration → rollout → contract; widen the supported version interval in
both old/new applications before a compatible rollout. Do not combine destructive SQL with a rolling
release that still serves old binaries. Application rollback never assumes database rollback.
Existing P1 development volumes lack the new roles: migrate their grants deliberately or explicitly
recreate disposable local data; startup does not silently delete or rebuild volumes.

## Runtime and operations

Default body/message limit 1 MiB, concurrency 64, request deadline 5 seconds. HTTP errors use
`{"error":"stable_code"}`: 400 invalid input, 401 missing/invalid identity, 403 denied, 413 too large,
429 overload, 500 internal, 503 timeout/unavailable. Request IDs accept only bounded safe characters.
Internal errors, panic text, query strings, request bodies and credentials are not exposed in logs.
Handlers must honor context; a timed-out uncooperative handler retains its admission slot until exit.
Buffered HTTP timeout handling does not support streaming (E07).

Private admin defaults to container loopback 127.0.0.1:9000: /livez, /readyz, /version.
Liveness does not query PostgreSQL; readiness checks required pool/schema and startup/drain state.
Reflection/pprof are not public. SIGTERM marks unready, closes admission, drains with finite budgets,
and closes remaining connections. Pool cleanup has a separate five-second cap; optional telemetry
cleanup has its own configured deadline. Container/Air grace defaults to 30 seconds; if increasing
shutdown budgets, increase the enclosing process grace period accordingly. Telemetry does not decide readiness.

Structured slog access/audit events share a bounded process budget and redact sensitive keys.
They are not a lossless compliance ledger. Storage/retention and full metrics/tracing remain B18/platform work.

## P3：出站调用与观测

生成项目不依赖其他服务启动。`dependencies: {}` 表示无下游；在配置中显式声明命名客户端，
`app.Run` 统一创建/关闭并传入 `router.Options.Dependencies`。增加应用服务时注入所需客户端，
不能每次请求新建连接。两种模板都提供相同的 `internal/outbound` API。

```yaml
dependencies:
  catalog:
    protocol: grpc
    address: dns:///catalog:9090
    server_name: catalog
    identity: spiffe://example.org/services/catalog
    certificate: /run/secrets/caller.crt
    key: /run/secrets/caller.key
    roots: /run/secrets/ca.crt
    concurrent: 16
    timeout_ms: 2000
    attempt_ms: 600
    operations:
      lookup: {idempotent: true, attempts: 3, forward_user: true}
      submit: {idempotent: false, attempts: 1, forward_user: false}
```

- gRPC 消费者导入对方发布的 versioned API 模块，使用 `NewXServiceClient(client.Bound("lookup"))`。
  不导入对方 `internal` 包；模板不绑定某个业务 API。操作名称是静态配置，调用方必须正确声明幂等语义。
- HTTP 使用 `client.HTTP(ctx, "lookup", "GET", "/v1/items", nil)`，地址必须是固定 HTTPS origin。
  使用复用的 Transport；不跟随重定向；响应及请求体最多 1 MiB。HTTP 可使用系统根验证外部 HTTPS，
  内部 mTLS 配置证书、根与精确 URI 身份。无凭据透传接口；有需要时单独实现受限 provider 适配。
- 对端必须通过 CA 链、serverAuth EKU、DNS 名称和配置的精确 SPIFFE URI 校验。
  新 TLS 握手重新读证书和根，使用原子目录/符号链接替换；旧连接不会因文件轮换立即重新认证。
  紧急撤销需要排空并重建客户端/重启实例。gRPC 使用 `dns:///` + `round_robin`，关闭 DNS service-config 覆盖；
  重连会重新解析地址，DNS 更新不是即时通知。HTTP 在新连接时解析 DNS；已有连接按空闲策略复用。
- `forward_user` 只提取当前已验证 Principal 的 issuer/subject；不复制入站 metadata、Cookie、Authorization 或 baggage。
  下游每跳仍须配置方法权限与单独的委托权限。纯服务操作设置 `forward_user: false`。

每个依赖有独立的进程内并发上限，超出立即 `ErrOverloaded`，不积累等待队列。
总 deadline 包含所有尝试和退避；每次调用预算不会延长上游 deadline。只有显式幂等操作允许最多三次尝试，
gRPC 只重试 Unavailable，HTTP 只重试 502/503/504，指数 full jitter 为 0–50/100 ms。
不对超时、取消、权限拒绝自动重试；超时不代表服务端未执行，写操作需要业务自己的幂等协议。
网关/mesh/调用方不能同时叠加策略重试。gRPC 库仍可能透明重发尚未写出或被远端标记未处理的请求，
这与应用层语义重试不同。HTTP 禁用请求体自动回放；Go Transport 的安全连接恢复不等同 exactly-once。

熔断通过 `outbound.Breaker` 接口接入，默认不启用，拒绝为 `ErrCircuitOpen`；实现方必须限制半开探测量，
不能自动返回伪成功。不同依赖隔离；这些配额是单进程限额，不是跨副本全局限流。流式客户端明确拒绝，
业务 streaming 按 E07 定义认证续期、连接预算和背压之后再开启。

两模板均输出 OTel HTTP/gRPC/PG spans、操作次数/耗时/在途量、拒绝/重试和 PG 连接池指标；结构化访问日志
带 `trace_id`/`span_id`。标签只包含固定路由、命名操作、依赖和结果，不包含用户、查询参数、SQL 或错误原文。
资源包含 service.name、service.version、deployment.environment.name。TraceContext 传播不包含 baggage；
默认本地 trace-ID 采样 10%，远端 sampled 位不能突破本地采样策略。`telemetry.sample_ratio` 可设 0–1。

`OTEL_EXPORTER_OTLP_ENDPOINT` 覆盖 YAML；空 endpoint 不导出。trace 队列 512、批次 128、每秒发送，
metrics 每 10 秒发送，单次导出超时 1 秒且不重试；指标基数限制 256/仪表，停机清理总预算 2 秒。
导出故障累计 `backend.telemetry.export_errors`，不记录可能含敏感 endpoint 的 SDK 错误原文；恢复后可观察累计值。
Collector 不参与 readiness，不是长期存储。生产部署者负责 TLS/网络、存储、留存、查询及告警接收端。
`deploy/otel-collector.yaml` 提供带内存/批次限制的本地接收与 debug 查看，
`deploy/alerts.example.yaml` 提供接入 Prometheus 后的告警例子，阈值须用真实流量校准。

Web 的可选本地观测启动方式：

```sh
./scripts/task telemetry
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 ./scripts/task dev
./scripts/task logs
```

Micro 开发 Compose 已提供 Collector。Collector/指标端口不映射公网。需要可视化与历史查询时，
将 Collector exporter 配到团队现有 OTel 后端；本模板不预置另一套持久化监控基础设施。

## 单机生产交付（P4）

使用独立 `compose.prod.yaml` 与 `scripts/release`，完整步骤见 [生产运行手册](deploy/RUNBOOK.md)。默认非 root/只读镜像、固定 digest、扫描/SBOM/签名、迁移前置、失败发布停止、应用回退与隔离备份恢复。生产外部 PG/身份/证书/遥测由平台提供；开发 Compose 不用于生产叠加。单机部署存在中断窗口，Kubernetes/多机 HA 属于后续阶段。

## Kubernetes 参考部署（P5）

[集群部署契约](deploy/kubernetes/README.md)提供 Kustomize、三副本/可选 HPA、独立迁移、发布回退与容量模型；[演练清单](deploy/kubernetes/DRILLS.md)用于实际节点/AZ/数据库切换验收。复用 P4 镜像，Docker 开发流程不变。清单校验不代表高可用已经实测。

## Development environment

Docker Engine, Compose 2.24.4+ (for `!override`), Git and Bash are the host prerequisites.
Make is an optional wrapper for `scripts/task`. Go, Air, golangci-lint, oasdiff,
gopls and Delve are pinned in `Dockerfile.dev`; no host Go or tool-version manager is required.

### Command line

Run `make bootstrap` once to build the image, initialize named-volume ownership,
start the persistent `app-dev` container and download modules into its actual
mounted cache. Then `make dev` prepares PostgreSQL, runs migrations, starts Dex
(and Redis when selected), and starts Air in the same container.

`make test`, `make verify`, `make build` and `make dev-shell` reuse that
container. `make logs` follows Air output; `make dev-stop` stops Air and its
server without stopping the container. `make dev` is idempotent while Air is running.
After changing application environment overrides, use `make dev-stop` then
`make dev`. After changing the Dockerfile, use `make bootstrap` and reopen the
editor connection; rebuilding may recreate the container. `make down` stops the stack.

### Editor

Install VS Code Dev Containers and choose **Reopen in Container**.
The host initialize command resolves the same project name, UID/GID and ports as
the CLI, writes ignored `.devcontainer/compose.local.yaml`, initializes caches,
downloads modules and prepares PostgreSQL, migrations and Dex. Air is started
explicitly with `make dev` in the terminal. Go language services and debugging
run inside the container as `developer`.

Inside the editor, Make calls Go directly. Database/migration/image/Compose tasks
remain host commands: for example, run `make migrate` or `make integration` in
a host terminal. Closing the editor leaves the shared container running.
Use consistent COMPOSE_PROJECT_NAME, LOCAL_UID/LOCAL_GID, HOST_PORT/IDP_PORT
overrides in the host shell that launches the editor and CLI.
UID/GID must be nonzero. Each generated project path has its own default identity.

### Debugging

In the container editor, select **Debug API (stop Air first)** and press F5.
The pre-launch task stops Air and waits for its server to exit, freeing the API
port for Delve. Set a breakpoint in Go source normally. Stop debugging before
running `make dev` to resume Air.

Alternatively, run `make debug` in either terminal, then select
**Attach to CLI Delve (container only)** in the container editor.
Delve listens only at container loopback port 2345; it is not published to the host.
PostgreSQL/Dex must already be prepared when starting debug from inside the container
(the editor initialization does this). This launches a debug child process;
it does not grant ptrace access to arbitrary existing processes.

### Permissions and caches

The source tree is bind-mounted. The non-root `developer` user matches host UID/GID;
its writable home, Go module/build caches and lint cache are project-scoped named
volumes shared by the editor, CLI and migration jobs. Initialization uses root only
to assign ownership of those volumes and generated top-level cache/output directories;
it never recursively changes source ownership.
Dependency downloads happen after volumes are mounted. Image-layer caches are not
treated as initialized project caches.
