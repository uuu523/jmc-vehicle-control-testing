"""Generate reviewable quality assets from one version-controlled catalog."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ZENTAO_DIR = ROOT / "zentao"

REQUIREMENTS = [
    ("REQ-PWD-001", "控制密码必须为 6 位纯数字，格式错误不得进入业务处理。"),
    ("REQ-PWD-002", "连续 5 次密码错误后锁定控制能力，成功验证后清零失败次数。"),
    ("REQ-VEH-001", "仅已登录、已绑定且在线的车辆允许执行远程控制。"),
    ("REQ-VEH-002", "系统支持远程解锁、上锁和车辆状态查询。"),
    ("REQ-API-001", "同步 API 应使用稳定、可区分的 HTTP 状态码和错误结构。"),
    ("REQ-CMD-001", "异步控制请求返回 202，并提供可查询的 command_id。"),
    ("REQ-CMD-002", "指令状态只能从 pending 进入 success 或 failed，终态不可被覆盖。"),
    ("REQ-IDEM-001", "重复请求和 MQTT QoS 1 重投不得导致车辆重复执行。"),
    ("REQ-MQTT-001", "MQTT 发布、订阅、Topic、QoS 和异常处理必须可验证。"),
    ("REQ-OBS-001", "HTTP 与异步消息链路应通过 request_id、command_id 和结构化日志关联。"),
    ("REQ-SEC-001", "日志和测试报告不得记录控制密码或密钥等敏感数据。"),
    ("REQ-REL-001", "系统应区分请求超时、响应丢失、车辆离线和 Broker 故障。"),
]


CASES: list[dict[str, str]] = []


def add(
    case_id: str,
    requirement_id: str,
    module: str,
    case_type: str,
    priority: str,
    title: str,
    precondition: str,
    action: str,
    expected: str,
    automated: str,
) -> None:
    CASES.append(
        {
            "用例编号": case_id,
            "相关需求": requirement_id,
            "所属模块": module,
            "用例标题": title,
            "前置条件": precondition,
            "步骤": (
                f"1. 准备前置条件：{precondition}\n"
                f"2. {action}\n"
                "3. 检查接口响应、车辆状态及关联日志"
            ),
            "预期": (
                "1. 测试数据准备成功且彼此隔离\n"
                f"2. {expected}\n"
                "3. 不发生未声明的状态变化，日志可按标识追踪"
            ),
            "优先级": priority,
            "用例类型": case_type,
            "适用阶段": "功能测试\n系统测试\n回归测试",
            "自动化状态": automated,
        }
    )


password_scenarios = [
    ("TC-PWD-001", "P0", "正确的 6 位数字密码", "输入 123456 并提交解锁", "返回成功，车门进入解锁状态", "pytest"),
    ("TC-PWD-002", "P1", "含前导零的合法密码", "配置正确密码为 000001 后提交", "密码按字符串处理且验证成功", "pytest"),
    ("TC-PWD-003", "P0", "5 位密码下边界", "提交 12345", "返回 422，业务函数不被调用", "pytest+Postman"),
    ("TC-PWD-004", "P0", "7 位密码上边界", "提交 1234567", "返回 422，车辆状态不变", "pytest+Postman"),
    ("TC-PWD-005", "P1", "空密码", "提交空字符串", "返回 422", "pytest+Postman"),
    ("TC-PWD-006", "P1", "缺少密码字段", "提交空 JSON 对象", "返回 422 并指出字段缺失", "pytest+Postman"),
    ("TC-PWD-007", "P1", "密码包含英文字母", "提交 12345q", "返回 422", "pytest+Postman"),
    ("TC-PWD-008", "P1", "密码包含空格", "提交字符串 12 456", "返回 422", "pytest"),
    ("TC-PWD-009", "P2", "密码包含中文字符", "提交 12345六", "返回 422", "manual"),
    ("TC-PWD-010", "P1", "格式正确但密码错误", "提交 654321", "返回 400 且失败次数加一", "pytest+Postman"),
    ("TC-PWD-011", "P0", "第 4 次错误不锁定", "连续提交 4 次错误密码", "仍允许下一次尝试", "pytest"),
    ("TC-PWD-012", "P0", "第 5 次错误触发锁定", "连续提交 5 次错误密码", "返回 control locked，正确密码也不能继续控制", "pytest"),
]

for spec in password_scenarios:
    add(
        spec[0], "REQ-PWD-001" if spec[0] <= "TC-PWD-010" else "REQ-PWD-002",
        "控制密码", "功能测试", spec[1], spec[2],
        "用户已登录并绑定在线车辆，车门上锁", spec[3], spec[4], spec[5],
    )

vehicle_scenarios = [
    ("TC-VEH-001", "REQ-VEH-001", "P0", "用户未登录时拒绝解锁", "将 logged_in 设为 false 后提交正确密码", "返回 user not logged in，车门保持上锁", "pytest"),
    ("TC-VEH-002", "REQ-VEH-001", "P0", "车辆未绑定时拒绝解锁", "将 bound 设为 false 后提交正确密码", "返回 vehicle not bound", "pytest"),
    ("TC-VEH-003", "REQ-VEH-001", "P0", "车辆离线时拒绝解锁", "将 online 设为 false 后提交正确密码", "返回 409/vehicle offline", "pytest+Postman"),
    ("TC-VEH-004", "REQ-PWD-002", "P0", "控制已锁定时拒绝操作", "将 control_locked 设为 true 后提交正确密码", "返回 control locked", "pytest"),
    ("TC-VEH-005", "REQ-VEH-002", "P0", "正常远程解锁", "提交正确密码并等待 T-BOX 结果", "最终 door_locked=false", "pytest+Postman+Playwright"),
    ("TC-VEH-006", "REQ-VEH-002", "P0", "正常远程上锁", "车辆已解锁时发送 lock 指令", "最终 door_locked=true", "pytest+Postman+Playwright"),
    ("TC-VEH-007", "REQ-VEH-002", "P1", "解锁后查询车辆状态", "完成解锁后查询 status", "返回 online=true、door_locked=false", "pytest"),
    ("TC-VEH-008", "REQ-VEH-002", "P1", "重复解锁已解锁车辆", "连续两次发送不同 ID 的 unlock", "两次结果可追踪且最终仍为解锁", "manual"),
    ("TC-VEH-009", "REQ-API-001", "P0", "不存在的车辆编号", "对 UNKNOWN 车辆发送指令", "返回 404 且不产生 MQTT 消息", "pytest+Postman"),
    ("TC-VEH-010", "REQ-REL-001", "P0", "指令执行前 T-BOX 超时", "模拟发送阶段超时", "返回 504，车门状态不变", "pytest"),
    ("TC-VEH-011", "REQ-REL-001", "P0", "车辆已执行但响应丢失", "先执行解锁再模拟响应超时", "接口返回 504，但状态查询显示已解锁", "pytest"),
    ("TC-VEH-012", "REQ-VEH-002", "P1", "车辆历史指令按数量限制", "创建多条指令并使用 limit=1 查询", "仅返回该车辆最新 1 条记录", "pytest+Postman"),
]

for spec in vehicle_scenarios:
    add(spec[0], spec[1], "车辆控制", "功能测试", spec[2], spec[3],
        "使用独立车辆夹具，默认车辆在线且车门上锁", spec[4], spec[5], spec[6])

api_scenarios = [
    ("TC-API-001", "REQ-API-001", "P0", "健康检查", "GET /health", "返回 200、status=ok", "pytest+Postman"),
    ("TC-API-002", "REQ-CMD-001", "P0", "异步解锁返回 202", "POST 已知车辆 unlock", "返回 202、UUID command_id、status=pending", "pytest+Postman"),
    ("TC-API-003", "REQ-CMD-001", "P0", "异步上锁返回 202", "POST 已知车辆 lock", "返回 202 且 action=lock", "pytest+Postman"),
    ("TC-API-004", "REQ-CMD-001", "P0", "查询已存在指令", "GET /commands/{command_id}", "返回当前状态和车辆标识", "pytest+Postman"),
    ("TC-API-005", "REQ-API-001", "P1", "查询不存在指令", "GET /commands/unknown", "返回 404/command not found", "pytest+Postman"),
    ("TC-API-006", "REQ-API-001", "P1", "查询不存在车辆历史", "GET /vehicles/UNKNOWN/commands", "返回 404", "pytest+Postman"),
    ("TC-API-007", "REQ-API-001", "P1", "历史查询 limit 下边界非法", "使用 limit=0 查询", "返回 422", "pytest+Postman"),
    ("TC-API-008", "REQ-API-001", "P1", "历史查询 limit 上边界非法", "使用 limit=101 查询", "返回 422", "pytest+Postman"),
    ("TC-API-009", "REQ-API-001", "P2", "不支持的 HTTP 方法", "对查询接口发送 DELETE", "返回 405", "Postman"),
    ("TC-API-010", "REQ-API-001", "P1", "错误 Content-Type", "向同步接口发送 text/plain", "返回 422/415 类客户端错误且服务不崩溃", "Postman"),
    ("TC-API-011", "REQ-OBS-001", "P1", "调用方传入 Request ID", "携带 X-Request-ID 请求", "响应头和日志沿用同一标识", "pytest+Postman"),
    ("TC-API-012", "REQ-OBS-001", "P1", "服务自动生成 Request ID", "不携带 X-Request-ID 请求", "响应生成合法 UUID", "pytest+Postman"),
]

for spec in api_scenarios:
    add(spec[0], spec[1], "HTTP API", "接口测试", spec[2], spec[3],
        "API 服务已启动且测试数据已重置", spec[4], spec[5], spec[6])

idempotency_scenarios = [
    ("TC-IDEM-001", "P0", "相同幂等键重试解锁", "使用同一 X-Idempotency-Key 连续提交两次 unlock", "返回相同 command_id，只发布一次 MQTT", "pytest+Postman"),
    ("TC-IDEM-002", "P0", "同一幂等键用于不同动作", "先 unlock 后以同一键请求 lock", "返回 409，不发布第二条消息", "pytest+Postman"),
    ("TC-IDEM-003", "P1", "空幂等键", "携带空 X-Idempotency-Key", "返回 422", "pytest+Postman"),
    ("TC-IDEM-004", "P1", "幂等键超过 64 字符", "携带 65 字符幂等键", "返回 422", "pytest+Postman"),
    ("TC-IDEM-005", "P0", "QoS 1 重复投递同一指令", "向 T-BOX 重复投递相同 command_id/action", "第二次 duplicate=true 且不重复执行", "pytest"),
    ("TC-IDEM-006", "P0", "相同 command_id 对应不同 action", "先 unlock 再以同 ID 发送 lock", "返回 command_id_conflict", "pytest"),
    ("TC-IDEM-007", "P0", "重复结果不得改写终态", "成功结果后再次应用失败结果", "状态保持 success", "pytest"),
    ("TC-IDEM-008", "P0", "超时终态不得被迟到结果覆盖", "先将 pending 标记超时，再应用迟到 success", "状态保持 failed/command_timeout", "pytest"),
]

for spec in idempotency_scenarios:
    add(spec[0], "REQ-IDEM-001", "幂等与状态机", "功能测试", spec[1], spec[2],
        "CommandStore 与 T-BOX 使用全新实例", spec[3], spec[4], spec[5])

mqtt_scenarios = [
    ("TC-MQTT-001", "P0", "指令 Topic 路由", "发布 JMC-001 解锁指令", "Topic 为 vehicle/JMC-001/command", "pytest"),
    ("TC-MQTT-002", "P0", "指令使用 QoS 1", "检查 publish 调用参数", "qos=1", "pytest"),
    ("TC-MQTT-003", "P0", "发布返回错误码", "模拟 MQTT client publish rc 非零", "抛出 ConnectionError 并记录 failed", "pytest"),
    ("TC-MQTT-004", "P0", "发布确认超时", "模拟 wait_for_publish 后仍未发布", "抛出 TimeoutError", "pytest"),
    ("TC-MQTT-005", "P0", "Broker 连接失败", "模拟 on_connect failure reason", "启动失败并停止网络循环", "pytest"),
    ("TC-MQTT-006", "P0", "结果 Topic 订阅失败", "模拟 subscribe 返回错误码", "启动失败并释放连接", "pytest"),
    ("TC-MQTT-007", "P1", "Broker 连接等待超时", "不触发 connected event", "抛出 TimeoutError", "pytest"),
    ("TC-MQTT-008", "P1", "结果为非法 JSON", "消费非 JSON payload", "拒绝消息且不修改状态", "pytest"),
    ("TC-MQTT-009", "P1", "结果 JSON 不是对象", "消费 JSON 数组", "返回 MQTT result must be object", "pytest"),
    ("TC-MQTT-010", "P1", "未知 command_id 结果", "消费未知指令结果", "拒绝并记录 warning", "pytest"),
    ("TC-MQTT-011", "P0", "结果 vehicle_id 不匹配", "结果使用另一车辆编号", "拒绝结果，原指令保持 pending", "pytest"),
    ("TC-MQTT-012", "P0", "结果 action 不匹配", "unlock 指令收到 lock 结果", "拒绝结果，原指令保持 pending", "pytest"),
]

for spec in mqtt_scenarios:
    add(spec[0], "REQ-MQTT-001", "MQTT 链路", "接口测试", spec[1], spec[2],
        "使用隔离 MQTT Fake Client 或本地 Mosquitto", spec[3], spec[4], spec[5])

quality_scenarios = [
    ("TC-QLT-001", "REQ-OBS-001", "P1", "HTTP 日志可按 request_id 关联", "执行一次成功和一次失败请求并检索日志", "请求与响应日志包含相同 request_id", "pytest+Playwright"),
    ("TC-QLT-002", "REQ-OBS-001", "P1", "异步日志可按 command_id 关联", "执行完整 MQTT 控制链", "发布、执行和结果日志包含同一 command_id", "manual"),
    ("TC-QLT-003", "REQ-SEC-001", "P0", "日志不记录明文密码", "使用唯一测试密码调用接口并搜索日志", "日志及报告中不存在明文密码", "pytest"),
    ("TC-QLT-004", "REQ-SEC-001", "P1", "仓库不包含真实密钥", "扫描 token/password/secret 文件模式", "仅存在示例配置，无真实凭据", "CI"),
    ("TC-QLT-005", "REQ-CMD-002", "P0", "pending 指令超时收敛", "对未完成指令调用 expire_pending", "进入 failed/command_timeout 并记录 completed_at", "pytest"),
    ("TC-QLT-006", "REQ-CMD-002", "P0", "终态不可二次迁移", "对 success 指令再次执行 expire/apply_result", "原终态和完成时间保持不变", "pytest"),
]

for spec in quality_scenarios:
    add(spec[0], spec[1], "质量保障", "安全相关" if spec[1] == "REQ-SEC-001" else "功能测试",
        spec[2], spec[3], "服务开启结构化日志并清空旧测试数据", spec[4], spec[5], spec[6])


extended_functional_scenarios = [
    ("TC-FUN-001", "REQ-PWD-001", "控制密码", "P1", "全角数字不得作为控制密码", "提交全角字符串 １２３４５６", "返回格式错误，不进入远程控制", "pytest"),
    ("TC-FUN-002", "REQ-PWD-001", "控制密码", "P1", "null 密码不得通过校验", "提交 password=null", "返回 422，失败次数不增加", "pytest+Postman"),
    ("TC-FUN-003", "REQ-PWD-001", "控制密码", "P1", "数值类型密码不得隐式通过", "提交数值 123456", "返回 422，要求字符串类型", "pytest"),
    ("TC-FUN-004", "REQ-PWD-002", "控制密码", "P0", "正确密码清零历史错误次数", "先输错 3 次再输入正确密码", "解锁成功且 failed_attempts=0", "pytest"),
    ("TC-FUN-005", "REQ-PWD-002", "控制密码", "P1", "离线拒绝不消耗密码次数", "车辆离线时输入错误密码", "先返回 vehicle offline，失败次数不变", "pytest"),
    ("TC-FUN-006", "REQ-VEH-001", "车辆控制", "P0", "未登录且车辆离线的校验顺序", "同时设置未登录和车辆离线后解锁", "优先返回 user not logged in，车辆状态不变", "pytest"),
    ("TC-FUN-007", "REQ-VEH-001", "车辆控制", "P1", "未绑定且密码错误的校验顺序", "车辆未绑定时输入错误密码", "优先返回 vehicle not bound，不累计密码错误", "pytest"),
    ("TC-FUN-008", "REQ-VEH-002", "车辆控制", "P1", "已上锁车辆重复上锁", "对已上锁车辆发送 lock", "返回 success，最终仍为已上锁且仅有一条结果", "pytest"),
    ("TC-FUN-009", "REQ-VEH-002", "车辆控制", "P1", "解锁与上锁连续操作", "先解锁成功再立即发送上锁", "两个 command_id 均可查询，最终已上锁", "Playwright"),
    ("TC-FUN-010", "REQ-CMD-001", "异步指令", "P1", "历史指令按创建时间倒序", "连续创建三条指令并查询历史", "最新指令排在第一位", "pytest"),
    ("TC-FUN-011", "REQ-CMD-002", "异步指令", "P0", "失败指令保留失败原因", "模拟 MQTT 发布失败后查询指令", "状态 failed、reason=mqtt_publish_failed", "pytest"),
    ("TC-FUN-012", "REQ-IDEM-001", "幂等与状态机", "P0", "终态指令使用同一幂等键重试", "指令成功后以相同幂等键重试", "返回原 command_id，不再次下发", "pytest"),
    ("TC-FUN-013", "REQ-MQTT-001", "MQTT 链路", "P0", "T-BOX 离线时拒绝指令", "将 T-BOX online=false 后投递解锁", "返回 vehicle_offline，车门保持上锁", "pytest"),
    ("TC-FUN-014", "REQ-API-001", "Web 车控台", "P1", "车控台初始状态展示", "打开 /console", "显示车辆编号、未执行、车门未知及可用按钮", "Playwright"),
    ("TC-FUN-015", "REQ-REL-001", "Web 车控台", "P0", "云端 503 时页面不得提示成功", "拦截解锁接口并返回 503", "页面显示操作失败且车门仍为未知", "Playwright"),
    ("TC-FUN-016", "REQ-OBS-001", "Web 车控台", "P1", "页面展示当前 Request ID", "执行一次解锁并读取页面标识", "Request ID 以 e2e-unlock 开头且可在 HAR 查询", "Playwright"),
    ("TC-FUN-017", "REQ-API-001", "HTTP API", "P2", "未知路由返回标准 404", "GET /not-exists", "返回 404 且服务继续健康", "Postman"),
    ("TC-FUN-018", "REQ-OBS-001", "HTTP API", "P1", "自动生成的 Request ID 彼此唯一", "连续发送两次不带标识的健康检查", "两次响应均有 UUID 且不相同", "pytest"),
]

for spec in extended_functional_scenarios:
    add(
        spec[0], spec[1], spec[2], "功能测试", spec[3], spec[4],
        "使用隔离测试数据并确保服务处于可用状态", spec[5], spec[6], spec[7],
    )


DEFECTS = [
    ("DEF-001", "P0", "严重", "App 提示解锁成功但车辆仍保持上锁", "已修复", "补充车端状态确认与回归用例"),
    ("DEF-002", "P0", "严重", "QoS 1 重复消息导致解锁指令执行两次", "已修复", "基于 command_id 增加 T-BOX 幂等缓存"),
    ("DEF-003", "P0", "严重", "同一 command_id 可对应 unlock 和 lock", "已修复", "增加 command_id_conflict 校验"),
    ("DEF-004", "P1", "一般", "车辆离线接口错误返回 400 而非 409", "已修复", "统一业务状态码映射"),
    ("DEF-005", "P1", "一般", "第 5 次密码错误未锁定控制能力", "已修复", "修正边界并增加锁定回归"),
    ("DEF-006", "P1", "一般", "响应超时后无法判断车辆实际门锁状态", "已修复", "增加状态查询与异步 command 状态"),
    ("DEF-007", "P1", "一般", "请求日志缺少关联 ID 导致无法串联请求响应", "已修复", "增加 X-Request-ID 中间件"),
    ("DEF-008", "P0", "严重", "调试日志可能记录控制密码", "已修复", "移除敏感字段并增加日志泄露检查"),
    ("DEF-009", "P1", "一般", "业务密码校验错误接受全角数字", "已修复", "增加 ASCII 限制并补充参数化回归"),
    ("DEF-010", "P1", "一般", "Uvicorn 运行时应用追踪日志被过滤", "已修复", "接入 Uvicorn 日志通道并增加 HAR 关联检查"),
    ("DEF-011", "P1", "一般", "Windows 日志编码导致关联脚本解码失败", "已修复", "兼容 UTF-8、GB18030 和带 BOM 的 UTF-16"),
]


DEFECT_TRACE = [
    ("DEF-001", "REQ-VEH-002", "TC-VEH-005", "接口成功被错误等同于车端成功", "车端最终状态确认与异步查询", "TC-VEH-005", "已关闭"),
    ("DEF-002", "REQ-IDEM-001", "TC-IDEM-005", "未处理 QoS 1 至少一次投递语义", "按 command_id 缓存执行结果", "TC-IDEM-005", "已关闭"),
    ("DEF-003", "REQ-IDEM-001", "TC-IDEM-006", "只按 ID 去重但未校验动作", "重复 ID 同动作重放、不同动作拒绝", "TC-IDEM-006", "已关闭"),
    ("DEF-004", "REQ-VEH-001", "TC-VEH-003", "业务异常到 HTTP 状态码映射错误", "离线场景统一返回 409", "TC-VEH-003", "已关闭"),
    ("DEF-005", "REQ-PWD-002", "TC-PWD-012", "锁定边界条件实现错误", "修正第五次失败边界", "TC-PWD-011,TC-PWD-012", "已关闭"),
    ("DEF-006", "REQ-REL-001", "TC-VEH-011", "超时后缺少最终状态补查", "引入 command 状态查询", "TC-VEH-010,TC-VEH-011", "已关闭"),
    ("DEF-007", "REQ-OBS-001", "TC-QLT-001", "请求与响应日志缺少统一标识", "透传或生成 X-Request-ID", "TC-QLT-001", "已关闭"),
    ("DEF-008", "REQ-SEC-001", "TC-QLT-003", "调试日志记录敏感字段", "移除明文并加入泄露检查", "TC-QLT-003", "已关闭"),
    ("DEF-009", "REQ-PWD-001", "TC-FUN-001", "str.isdigit 接受非 ASCII 数字", "增加 isascii 校验", "TC-FUN-001", "已关闭"),
    ("DEF-010", "REQ-OBS-001", "TC-QLT-001", "应用 logger 未接入 Uvicorn handler", "统一日志通道并自动核对 HAR", "TC-QLT-001,TC-FUN-016", "已关闭"),
    ("DEF-011", "REQ-OBS-001", "TC-QLT-001", "脚本固定按 UTF-8 读取 Windows 重定向日志", "按 BOM 与常见编码安全解码", "TC-QLT-001", "已关闭"),
]


def write_requirements() -> None:
    lines = ["# 需求基线", "", "| ID | 验收要求 |", "| --- | --- |"]
    lines.extend(f"| {req_id} | {text} |" for req_id, text in REQUIREMENTS)
    (ROOT / "requirements.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_cases() -> None:
    ZENTAO_DIR.mkdir(parents=True, exist_ok=True)
    headers = list(CASES[0])
    with (ZENTAO_DIR / "vehicle_control_testcases.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(CASES)


def write_traceability() -> None:
    by_requirement: dict[str, list[str]] = defaultdict(list)
    for case in CASES:
        by_requirement[case["相关需求"]].append(case["用例编号"])

    lines = [
        "# 需求—测试追踪矩阵",
        "",
        "| 需求 | 用例数量 | 关联用例 |",
        "| --- | ---: | --- |",
    ]
    for req_id, _ in REQUIREMENTS:
        case_ids = by_requirement[req_id]
        lines.append(f"| {req_id} | {len(case_ids)} | {', '.join(case_ids)} |")
    (ROOT / "traceability_matrix.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


def write_defects() -> None:
    headers = ["缺陷编号", "优先级", "严重程度", "缺陷标题", "状态", "解决方案"]
    with (ZENTAO_DIR / "defect_practice_records.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.writer(file)
        writer.writerow(headers)
        writer.writerows(DEFECTS)

    defect_dir = ROOT / "defects"
    defect_dir.mkdir(parents=True, exist_ok=True)
    trace_headers = [
        "缺陷编号",
        "关联需求",
        "发现用例",
        "根因",
        "修复方案",
        "回归用例",
        "当前状态",
    ]
    with (defect_dir / "defect_traceability.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.writer(file)
        writer.writerow(trace_headers)
        writer.writerows(DEFECT_TRACE)


def write_summary() -> None:
    summary = {
        "requirements": len(REQUIREMENTS),
        "manual_test_cases": len(CASES),
        "case_types": Counter(case["用例类型"] for case in CASES),
        "automated_or_ci_cases": sum(
            case["自动化状态"] != "manual" for case in CASES
        ),
        "defect_practice_records": len(DEFECTS),
    }
    (ROOT / "quality_metrics.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=dict) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    write_requirements()
    write_cases()
    write_traceability()
    write_defects()
    write_summary()
    print(f"Generated {len(CASES)} cases for {len(REQUIREMENTS)} requirements")


if __name__ == "__main__":
    main()
