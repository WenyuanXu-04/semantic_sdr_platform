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

设备配置入口：[当前默认配置](../e310.yaml)、[速率调优前的显式回退配置](../e310_1p5msps.yaml)。回退资产保留原设置，当前默认的来源、对照条件和验收范围见 [速率优化报告](../../results/sample_rate_optimization_20261015_204820/report.md)。

## 分级配置入口

| 资产 | 作用 | 校验代码 |
| --- | --- | --- |
| [application.yaml](../application.yaml) | 应用预算、图像路径和日志级别 | [application.py](../application.py) |
| [qpsk_ofdm.yaml](../qpsk_ofdm.yaml) | PHY 配置 | [phy.py](../phy.py) |
| [link.yaml](../link.yaml) | 业务包与恢复策略 | [link.py](../link.py) |
| [e310.yaml](../e310.yaml) | 设备配置 | [hardware.py](../hardware.py) |

[runtime.py](../runtime.py) 保留统一加载及类型导入兼容，装配不可变快照；[common.py](../common.py) 提供共享解析及错误语义。原完整 YAML 的链路、会话和图像设置继续支持；显式应用/链路文件覆盖对应历史设置，命令行路径、设备地址和传输预算覆盖最终相应字段。配置文件相对路径及资产中的相对业务路径均按工程根解析。
