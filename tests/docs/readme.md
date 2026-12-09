# tests：模块说明

验证与验收目录。后续承载协议、业务转换、软件回环、设备链路、会话退出及记录口径的测试代码与证据。

## 与其他目录的联动

| 相邻模块 | 联动边界 |
| --- | --- |
| 各模块 docs/L1 | 获取功能、验收、错误语义和对外状态契约 |
| 各模块 docs/L2 | 选择契约边界及可观测架构验证点 |
| applications / adapters / link / phy / hardware / metrics / configs / logger | 提供隔离验证并观测结果 |
| models | 模型需求确认后加入相应验收 |
| docs/progress_traceability.md | 阅读原有进度与历史参考，不能将旧结果作为当前验证 |

## 文档与交付状态

- [L1 需求与验收](L1-requirements.md)
- [L2 架构](L2-architecture.md)
- [工程目录与范围](../../README.md)
- [开发规范](../../AGENT.md)

首期代码和测试代码已编写，用户已提供基础测试、软件回环、硬件接口模拟及一次 E310 完整图像验收结果。各模块实际覆盖范围见 L1 追溯矩阵与进度记录；尚未覆盖的异常分支和长期稳定性仍待验证。

测试实现统一归属 [tests](../../tests/docs/readme.md)，测试及实现代码引用 L1 的需求标签。L3 只在代码和代码注释中出现。


## 代码与验证入口

- 实现：[test_traceability.py](../../tests/test_traceability.py)
- 测试：[test_traceability.py](../../tests/test_traceability.py)
- 运行及测试命令：[工程 README](../../README.md)
