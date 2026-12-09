# applications：模块说明

应用入口与会话协调模块。负责业务输入输出、配置关联、运行资源协调和唯一会话结果，不承担业务分包、物理调制或设备射频细节。

## 与其他目录的联动

| 相邻模块 | 联动边界 |
| --- | --- |
| configs | 接受有效配置快照及反馈模式 |
| adapters | 提交业务输入，接收恢复后的业务结果 |
| link / phy / hardware | 协调运行生命周期，接收模块状态与故障 |
| metrics | 提交会话关联、阶段边界和最终结果 |
| tests | 验证端到端行为和退出后资源状态 |

## 文档与交付状态

- [L1 需求与验收](L1-requirements.md)
- [L2 架构](L2-architecture.md)
- [工程目录与范围](../../README.md)
- [开发规范](../../AGENT.md)

首期代码和测试代码已编写，用户已提供基础测试、软件回环、硬件接口模拟及一次 E310 完整图像验收结果。各模块实际覆盖范围见 L1 追溯矩阵与进度记录；尚未覆盖的异常分支和长期稳定性仍待验证。

测试实现统一归属 [tests](../../tests/docs/readme.md)，测试及实现代码引用 L1 的需求标签。L3 只在代码和代码注释中出现。


## 代码与验证入口

- 实现：[image_transfer.py](../../applications/image_transfer.py)
- 测试：[test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py)
- 运行及测试命令：[工程 README](../../README.md)

## 重构后的代码职责

- [image_transfer.py](../image_transfer.py)：原启动命令的薄入口，兼容导出原监督接口。
- [cli.py](../cli.py)：参数解析、配置选择及输出目标检查。
- [runtime.py](../runtime.py)：执行单元入口、进程监督、流图结束观测及统一停止协调。
- [session.py](../session.py)：单图会话的初始化、接收交付、反馈、供数和工作进程资源释放。
- [公共通信](../../runtime_comm.py)：有界接收、线程安全完成状态、进程通信资源与信号通知；本模块负责其需求及生命周期。
- [公共错误](../../errors.py)：跨模块故障契约，保留链路原导入兼容。

通信基础接口不依赖应用编排；生产运行由运行层装配注入，独立组件验证可使用相同基础接口的默认资源。
