# hardware：模块说明

设备与射频适配模块。集中管理 E310 IIO 接口、共享射频资源、初始化、缓冲收发及释放，向 phy 提供 IQ 边界。

## 与其他目录的联动

| 相邻模块 | 联动边界 |
| --- | --- |
| phy | 双向交换 IQ，不解释业务包 |
| configs | 接受有效设备与射频设置 |
| applications | 接受设备生命周期控制并报告资源可用性 |
| metrics | 报告设备就绪、故障及释放结论 |
| tests | 提供受控硬件验收，软件测试可替代设备边界 |

## 文档与交付状态

- [L1 需求与验收](L1-requirements.md)
- [L2 架构](L2-architecture.md)
- [工程目录与范围](../../README.md)
- [开发规范](../../AGENT.md)

首期代码和测试代码已编写，用户已提供基础测试、软件回环、硬件接口模拟及一次 E310 完整图像验收结果。各模块实际覆盖范围见 L1 追溯矩阵与进度记录；尚未覆盖的异常分支和长期稳定性仍待验证。

测试实现统一归属 [tests](../../tests/docs/readme.md)，测试及实现代码引用 L1 的需求标签。L3 只在代码和代码注释中出现。


## 代码与验证入口

- 实现：[e310.py](../../hardware/e310.py)
- 测试：[test_hardware_contract.py](../../tests/test_hardware_contract.py)、[test_sessions.py](../../tests/test_sessions.py)
- 运行及测试命令：[工程 README](../../README.md)


配置读回辅助的库版本固定为与本机 GNU Radio IIO 匹配的接口版本；不会使用通用库查找选择其他 ABI。初始化日志现在区分库加载与连接创建，相关模拟测试已由用户执行并通过，本次 E310 实际图像收发和配置读回也已成功。
