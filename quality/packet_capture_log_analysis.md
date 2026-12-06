# 抓包与后端日志联合定位手册

## 目标

将浏览器请求、HTTP 响应和后端执行日志用同一个 `X-Request-ID` 串联，避免仅凭页面提示判断问题。

## 自动化证据

Playwright 用例 `tests/e2e/test_vehicle_console.py` 会：

1. 打开 `/console`；
2. 点击远程解锁并等待异步命令成功；
3. 点击远程上锁并验证最终车门状态；
4. 将全部浏览器网络流量保存为 `reports/playwright/vehicle-console.har`。

FastAPI 中间件同时记录：

```text
request_id=e2e-unlock-... event=http_request method=POST path=/vehicles/JMC-001/commands/unlock
request_id=e2e-unlock-... event=http_response method=POST path=/vehicles/JMC-001/commands/unlock status=202 duration_ms=...
```

CI 再执行 `scripts/assert_trace_correlation.py`，逐条验证 HAR 请求头、响应头和 `reports/api.log` 中的 Request ID 一致，输出 `trace-correlation.json`。

## 手工排障步骤

1. 在 Chrome DevTools、Fiddler Classic/Everywhere 或 Charles 中开始捕获 HTTP 流量。
2. 执行一次远程解锁，记录失败请求的 URL、状态码、耗时与 `X-Request-ID`。
3. 用 Request ID 搜索 `reports/api.log`，确认云端是否接收并发布 MQTT 命令。
4. 用 `command_id` 继续搜索 `reports/tbox.log` 与 `reports/mosquitto.log`，判断问题位于 HTTP、云端、MQTT 还是 T-BOX。
5. 缺陷单只附脱敏后的 HAR、日志片段、时间点与复现步骤，禁止记录控制密码、Token 或完整个人数据。

## 典型判断

| 现象 | 优先检查 |
| --- | --- |
| 浏览器没有发出请求 | 页面事件、前端校验、JavaScript 异常 |
| HTTP 202，但一直 pending | MQTT 发布、T-BOX 在线状态、结果订阅 |
| T-BOX 已执行，页面仍超时 | MQTT 结果回传、云端状态更新、前端轮询 |
| 同一操作执行两次 | 幂等键、重试策略、command_id 冲突处理 |
