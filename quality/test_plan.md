# 智能网联车辆远程控制测试计划

## 1. 测试目标

验证移动端请求经云端 HTTP API、MQTT Broker 到 T-BOX 的远程上锁/解锁链路，重点关注异步状态一致性、重复消息幂等、错误语义和可观测性。

## 2. 测试范围

- 控制密码等价类、边界值和连续错误锁定
- 登录、绑定、在线和门锁状态组合
- 同步与异步 HTTP API 的状态码、响应结构和请求追踪
- MQTT Topic、QoS 1、发布确认、订阅、非法消息与断连
- `pending → success/failed` 指令状态机
- `request_id`、`command_id` 日志关联和敏感数据保护
- Web 车控台的用户操作、异步状态展示与浏览器兼容性基线
- HAR 网络抓包与后端日志的跨层关联
- Docker Compose 本地环境及 GitHub Actions 回归
- 轻量并发下的请求量、P95 延迟和失败率基线
- 缺陷从发现、定位、修复、验证到关闭的追踪

不在范围：真实车辆、CAN/UDS、蜂窝网络、硬件功耗和量产安全认证。

## 3. 分层策略

| 层级 | 工具 | 目标 |
| --- | --- | --- |
| 业务单元 | pytest | 密码、车辆状态、状态机、幂等 |
| HTTP 组件 | FastAPI TestClient | 参数校验、状态码、日志、错误结构 |
| MQTT 组件 | pytest Fake Client | Topic、QoS、发布/订阅异常 |
| 接口回归 | Postman CLI | 真实运行服务的黑盒 API 断言 |
| Web 端到端 | Python + pytest + Playwright | 点击控制、等待异步结果、验证页面状态 |
| 系统链路 | Mosquitto + T-BOX simulator | HTTP→MQTT→T-BOX→结果查询 |
| 故障定位 | Playwright HAR + 后端日志 | 用 X-Request-ID 关联请求、响应与日志 |
| 性能基线 | Locust | 轻量并发、P95、失败率和 HTML/CSV 报告 |
| 管理闭环 | 禅道数据源 | 需求、用例、执行、缺陷、回归追踪 |

## 4. 测试环境

- Windows 11 本地开发；Ubuntu GitHub Actions
- Python 3.13、FastAPI、pytest、Playwright Chromium/Edge
- Eclipse Mosquitto 2.1、Paho MQTT、Docker Compose
- Postman v12/CLI 本地集合文件
- Locust 2.47 轻量并发基线

## 5. 准入标准

- 需求和错误码已评审
- 测试环境可通过 `/health` 检查
- Mosquitto、T-BOX 和 API 均能启动
- 测试数据与真实车辆完全隔离

## 6. 准出标准

- P0/P1 自动化与 Postman 回归全部通过
- 核心模块覆盖率不低于 90%
- P0 缺陷为 0，P1 缺陷均有处置结论
- 每条需求至少关联一条测试用例
- CI 生成 pytest、覆盖率、Postman、HAR、关联报告和运行日志制品
- 性能基线达到最少请求数、P95 和失败率门禁
- 所有 P0/P1 缺陷均有需求、发现用例和回归用例关联

## 7. 风险与应对

- **异步测试偶发失败**：使用 command_id 查询最终状态，不用固定“接口成功=车辆成功”假设。
- **QoS 1 重复投递**：T-BOX 基于 command_id 返回缓存结果。
- **超时状态不确定**：区分指令未执行与响应丢失，并提供状态补查。
- **测试资产失真**：CI 校验需求追踪、用例唯一性和 Postman 结构。
- **跨层难定位**：响应回传 X-Request-ID，CI 自动核对 HAR 与后端日志。
- **性能数字被误读**：明确硬件、用户数、时长和阈值，仅作为回归基线。
- **缺陷关闭不完整**：关闭前必须执行原失败用例和关联回归。

