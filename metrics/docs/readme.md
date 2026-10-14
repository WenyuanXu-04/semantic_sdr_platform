# metrics：模块说明

实验记录与测量模块。关联配置、会话、阶段时间、完整性及退出原因，输出可解释且可追溯的结果。

## 与其他目录的联动

| 相邻模块 | 联动边界 |
| --- | --- |
| applications | 接受会话身份与最终业务结论 |
| link / phy / hardware / adapters | 接受各阶段事件和错误语义 |
| configs | 关联实际有效配置 |
| tests | 验证记录一致性、无效测量及缺失证据 |

## 文档与交付状态

- [L1 需求与验收](L1-requirements.md)
- [L2 架构](L2-architecture.md)
- [工程目录与范围](../../README.md)
- [开发规范](../../AGENT.md)

首期代码和测试代码已编写，用户已提供基础测试、软件回环、硬件接口模拟及一次 E310 完整图像验收结果。各模块实际覆盖范围见 L1 追溯矩阵与进度记录；尚未覆盖的异常分支和长期稳定性仍待验证。

测试实现统一归属 [tests](../../tests/docs/readme.md)，测试及实现代码引用 L1 的需求标签。L3 只在代码和代码注释中出现。


## 代码与验证入口

- 实现：[results.py](../../metrics/results.py)
- 测试：[test_image_config_metrics.py](../../tests/test_image_config_metrics.py)
- 运行及测试命令：[工程 README](../../README.md)
