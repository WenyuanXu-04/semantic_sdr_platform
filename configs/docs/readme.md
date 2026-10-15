# configs：模块说明

运行配置与配置契约目录。已有 PHY、链路、图像示例和 E310 配置草案；后续由统一有效配置边界向各模块提供一致设置。

## 与其他目录的联动

| 相邻模块 | 联动边界 |
| --- | --- |
| applications | 提供启动检查所需配置及反馈模式 |
| link / phy / hardware / adapters | 提供各自职责范围内的有效设置 |
| metrics | 提供可关联实验结果的配置上下文 |
| models | 后续模型需求确认后再扩展设置 |
| tests | 验证有效、缺失、冲突和不支持的配置 |

## 文档与交付状态

- [L1 需求与验收](L1-requirements.md)
- [L2 架构](L2-architecture.md)
- [工程目录与范围](../../README.md)
- [开发规范](../../AGENT.md)

配置已接入统一加载和校验，运行设置以配置文件为准。用户已提供有效运行及历史非法配置测试结果；矩阵按实际覆盖范围记录，运行期外部修改等未覆盖场景仍待验证。

测试实现统一归属 [tests](../../tests/docs/readme.md)，测试及实现代码引用 L1 的需求标签。L3 只在代码和代码注释中出现。


## 代码与验证入口

- 实现：[runtime.py](../../configs/runtime.py)
- 测试：[test_image_config_metrics.py](../../tests/test_image_config_metrics.py)
- 运行及测试命令：[工程 README](../../README.md)

包头和载荷调制已分别作为配置能力开放；取值说明与命令见根 README 的“选择包头与载荷调制”。配置加载与软件图像回环的本次证据见进度记录。
