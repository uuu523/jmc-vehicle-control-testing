# 性能测试基线

该目录使用 Locust 对本地模拟链路做可重复的轻量性能基线，不代表真实车辆云平台的容量结论。

## 场景

- 高频健康检查；
- 车辆指令历史查询；
- 带唯一 Request ID 和幂等键的异步解锁提交。

## 本地执行

先启动 Mosquitto、T-BOX 和云端 API，再运行：

```powershell
.\.venv\Scripts\python.exe -m locust `
    -f performance\locustfile.py `
    --headless -u 10 -r 2 -t 30s `
    --host http://127.0.0.1:8000 `
    --csv reports\performance\locust `
    --html reports\performance\locust.html `
    --only-summary
```

执行质量门禁：

```powershell
.\.venv\Scripts\python.exe scripts\check_performance.py `
    reports\performance\locust_stats.csv `
    --min-requests 20 `
    --max-p95-ms 1000 `
    --max-failure-rate 0.01
```

默认指标是学习环境的回归阈值：请求数不少于 20、P95 不高于 1000 ms、失败率不高于 1%。不同电脑和场景应先测基线，再基于历史数据调整，不能把单机结果包装成生产性能。
