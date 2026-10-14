# adapters：模块说明

业务编解码、量化及序列化的适配边界。将业务对象转换为传输字节并恢复业务对象，屏蔽业务格式及后续模型差异。

## 与其他目录的联动

| 相邻模块 | 联动边界 |
| --- | --- |
| applications | 接受业务输入并交付恢复结果 |
| link | 提交编码字节与业务元数据，接收完整重组结果 |
| models | 可选语义处理，不是首期普通图像路径的必需依赖 |
| configs / metrics | 读取业务设置，报告处理结论 |
| tests | 验证编解码契约、非法载荷和业务隔离 |

## 文档与交付状态

- [L1 需求与验收](L1-requirements.md)
- [L2 架构](L2-architecture.md)
- [工程目录与范围](../../README.md)
- [开发规范](../../AGENT.md)

首期代码和测试代码已编写，用户已提供基础测试、软件回环、硬件接口模拟及一次 E310 完整图像验收结果。各模块实际覆盖范围见 L1 追溯矩阵与进度记录；尚未覆盖的异常分支和长期稳定性仍待验证。

测试实现统一归属 [tests](../../tests/docs/readme.md)，测试及实现代码引用 L1 的需求标签。L3 只在代码和代码注释中出现。


## 代码与验证入口

- 实现：[image.py](../../adapters/image.py)
- 测试：[test_image_config_metrics.py](../../tests/test_image_config_metrics.py)
- 运行及测试命令：[工程 README](../../README.md)
