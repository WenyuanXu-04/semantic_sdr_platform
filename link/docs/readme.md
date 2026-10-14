# link：模块说明

业务传输协议模块。管理包格式、分片、去重、重组、完整性、发送队列及反馈重传，隔离业务格式与物理层调制。

## 与其他目录的联动

| 相邻模块 | 联动边界 |
| --- | --- |
| adapters | 接收业务字节及元数据，交付完整重组字节 |
| phy | 双向交换业务包 PDU，不依赖 PHY 内部对象 |
| applications | 接受会话控制并报告完成、失败或取消 |
| configs / metrics | 读取链路策略，提交反馈模式与结果事件 |
| tests | 验证乱序、重复、丢失、损坏及会话隔离 |

## 文档与交付状态

- [L1 需求与验收](L1-requirements.md)
- [L2 架构](L2-architecture.md)
- [工程目录与范围](../../README.md)
- [开发规范](../../AGENT.md)

首期代码和测试代码已编写，用户已提供基础测试、软件回环、硬件接口模拟及一次 E310 完整图像验收结果。各模块实际覆盖范围见 L1 追溯矩阵与进度记录；尚未覆盖的异常分支和长期稳定性仍待验证。

测试实现统一归属 [tests](../../tests/docs/readme.md)，测试及实现代码引用 L1 的需求标签。L3 只在代码和代码注释中出现。


## 代码与验证入口

- 实现：[protocol.py](../../link/protocol.py)
- 测试：[test_protocol.py](../../tests/test_protocol.py)、[test_phy_boundary.py](../../tests/test_phy_boundary.py)
- 运行及测试命令：[工程 README](../../README.md)
