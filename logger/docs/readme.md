# logger：模块说明

提供全工程唯一诊断日志封装，运行层管理初始化与关闭，各模块使用公共接口；不接管第三方内部日志，不持有设备。

入口：[L1](L1-requirements.md)、[L2](L2-architecture.md)、[根规范](../../AGENT.md)。测试归属 tests，公共日志已实现；配置、级别、并发及命令行输出分离验证通过。实现见 [公共接口](../__init__.py)，测试见 [基础设施测试](../../tests/test_runtime_support.py)。
