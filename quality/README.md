# 测试资产目录

该目录把项目从“只有 pytest 代码”升级为可审查的测试过程资产。

| 资产 | 用途 |
| --- | --- |
| `requirements.md` | 需求基线和验收口径 |
| `test_plan.md` | 范围、策略、环境、准入准出标准 |
| `traceability_matrix.md` | 需求与测试用例双向追踪 |
| `quality_metrics.json` | 可由 CI 校验的质量统计 |
| `zentao/vehicle_control_testcases.csv` | 禅道用例数据源 |
| `zentao/defect_practice_records.csv` | 缺陷生命周期练习记录 |
| `postman/*.json` | Postman 集合与本地环境 |
| `packet_capture_log_analysis.md` | Playwright HAR、抓包工具与后端日志联合定位 |
| `defects/defect_traceability.csv` | 缺陷—需求—用例—修复—回归追踪 |
| `defects/README.md` | 缺陷状态流转、定级和关闭准则 |

`generate_assets.py` 是用例目录的单一数据源。修改用例后执行：

```powershell
.\.venv\Scripts\python.exe quality\generate_assets.py
```

随后运行 `pytest`。资产测试会检查用例编号、需求覆盖、步骤/预期对应关系及 Postman 集合结构，避免文档与代码长期脱节。

