# 配置、终端与能力测试

[设计索引](README.md) · [用户配置](../usage/configuration.md)

## 终端与停服

所有Windows shell入口使用PowerShell 7.3+。实例配置目录，用户通过 `mcai tm` 创建独立交互终端，在其中运行固定的start.bat。B通过本机WebSocket连接，进程所有权和共享资源详见[托管终端与辅助资源](terminal-and-resources.md)。

一次性停服状态保存在窗口：发出stop前落盘，监听之后的新输出；收到重启提示后保存阶段并发一次Ctrl+C，中英文批处理确认单次回复Y。退出、取消及超时撤销监听。文件修复必须确认BAT链和Java退出，PowerShell窗口保留。断线不取消已接受的控制，原编号返回原结果。

固定初始化脚本设置初始代码页和Ctrl+C状态，提示符回报当前目录，ConPTY输出保留Unicode。B与窗口退出分开处理，不再由B清理所有服务端进程。

`encoding=auto` 保留 BAT 编码检测；纯 ASCII 启动脚本优先采用唯一有效的显式 `chcp`，其次在明确识别 Java 17+ 时选 UTF-8。包装脚本、动态或冲突的代码页／Java 路径和旧 Java 沿用系统 ANSI。BAT 审核和配置校验仍按原有文件编码规则；托管窗口启动时采用推断结果。

## 配置生命周期

`host.json` 保存基础配置和密钥，`instances.json` 独立维护实例。加载边界校验目录、重复身份、Java、超时和编码；轮询比较内容哈希，校验成功才替换 desired 状态。活动实例保留窗口的目录、Java 和编码；说明、复制清单及留证告警设置直接生效。空闲且在线时 B 通过 WebSocket `update_config` 同步停服命令、超时及重启提示。重连握手以窗口报告为实际配置，与 B 的期望值比较后继续同步；待生效字段单独返回。operation 与 background_job 均纳入忙状态。目录变化由既有 expected_directory 检查拒绝旧任务的新操作。

`GET/PUT /configuration` 复用现有 HTTPS、令牌与指纹；只返回密钥是否配置，不回传原值。实例保存携带 revision，主机配置支持可选 `host_revision`，并在写盘前复核版本防止并发或校验期间的外部修改互相覆盖。`POST /configuration/reload` 立即重读实例文件；CurseForge 只读测试使用独立接口。PowerShell 路径与辅助操作内存额度重启 B 后生效，清空 PowerShell 路径可恢复自动查找；下载上限、备份目录、存档 Java、留证设置及全局试服地址和端口可在线保存生效。修改试服端口须先释放全局名额；存在未关闭且未进入清理的隔离试服（或正在准备／清理）时不可切换 B 工作区，关闭试服窗口后释放该限制并保留原工作区记录供清理。无额外端口和传输层。

A 通用设置的保存、生效与任务启动共用任务调度锁。保存期间新建、续接及归档等待生效后再使用运行对象；已有 worker 运行时拒绝保存。通用设置、监控设置、能力测试自动回写共用一把短时配置写锁，按提交顺序发布快照。监控页只提交 `monitor_group_extras`、`monitor_group_shares` 的补丁，不取任务调度锁。通用设置不能写入这两个字段。

空 `host_url` 是独立运行状态：A 跳过 B 故障轮询，外置服采样、趋势绘制及通知照常运行；保存 B 连接参数后可热切换。群共享和通知配置保存在 AstrBotConfig，趋势库独立保存在 A；B 的 `instances.json` 不存群路由。发件箱按发送目标及类别分道，`player_notice` 独立过期、清理，不作为 AI 或故障队列的试发候选。

`workspace_java_path` 随 A 设置热重载，执行 `mc_workspace javap` 时解析和检查，允许指向同一 JDK 的 `java.exe` 或 `javap.exe`；留空按 `JAVA_HOME`、PATH 中的 `javap`、PATH 中的 `java` 顺序查找。`web_search_mode` 随 A 设置生效并参与能力结果的新旧判断；能力测试也会在接口拒绝该参数时改用裸搜索工具复测。

## AstrBot 视图与模型测试

Web 管理视图的 GET 查询参数走桥接第二个参数；所有浏览器修改走 POST，涉及 B 时由 A 转发。运行数据和 Probe 实时采样按实例按需加载。A 代理环境只提供脱敏概况；实例热重载保留当前操作快照。告警状态及历史筛选见[故障留证](storage-and-recovery.md#故障留证)。单项模型重测只更新该项，`alpha_open` 和 `alpha_find` 先建立搜索会话。

`views/settings` 通过 AstrBot v4.30.0 原生 bridge 的 apiGet/apiPost 调用插件注册接口，复用 Dashboard 管理员登录。A 的配置继续以 AstrBotConfig 保存，B 的配置经现有 HostClient 写入。主审模型分别覆盖请求配置，不改共享提供商。

能力测试使用无生产工具的独立对话。四个排障槽位各测 14 项能力，结果独立持久化，按提供商、模型、配置、思考强度与对应槽位的 `web_search_mode` 判断过期。全量测试仅回写当前槽位，单项重测只更新结果。确认通过才自动启用搜索或压缩，明确不支持时关闭；未观察到与临时失败保留现有设置。进度转发只会在明确不支持时关闭。

图片能力项发送内置色块并核对实际颜色。只有接口明确拒绝图片输入时标为不支持，未识别和临时失败不作为禁用证据。单独的群截图识别请求沿用原生图片组件和提供商适配器，并计入该任务。

远程压缩默认关闭。Responses 全量测试分别验证流式 `compaction_trigger` 和独立 `/responses/compact`，仅在一次性暗号能由压缩检查点回放时判定通过；两种均可用时优先流式。Chat 将两种托管搜索、两种远程压缩及执行进度汇报标为不支持，可继续测试独立搜索。Chat 网关明确拒绝探测上限 `max_completion_tokens` 时，本次测试改用 `max_tokens`。

原生搜索以 [OpenAI 文档](https://developers.openai.com/api/docs/guides/tools-web-search) 为准。独立搜索固定参考 [Codex 553c764 的 SearchRequest](https://github.com/openai/codex/blob/553c764e8b99fa519e9c6eb9b657875ef0f5e1c1/codex-rs/codex-api/src/search.rs)，调用 provider-relative `alpha/search`，只实现排障使用的 search/open/find。保留任务搜索会话、可读 output 和结构化来源；不把 encrypted_output 放进主模型上下文。
