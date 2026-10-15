# phy：模块说明

物理层收发适配模块。复用官方 OFDM 能力，在业务包 PDU 与 IQ 之间转换，并提供软件回环边界，不承担完整业务重组和校验。

## 与其他目录的联动

| 相邻模块 | 联动边界 |
| --- | --- |
| link | 双向交换业务包 PDU |
| hardware | 交付发射 IQ，接收采集 IQ |
| configs | 读取一致的物理层设置 |
| applications / metrics | 报告就绪、错误及运行事件 |
| tests | 验证回环、校验丢弃和间歇发包 |

## 文档与交付状态

- [L1 需求与验收](L1-requirements.md)
- [L2 架构](L2-architecture.md)
- [工程目录与范围](../../README.md)
- [开发规范](../../AGENT.md)

首期代码和测试代码已编写，用户已提供基础测试、软件回环、硬件接口模拟及一次 E310 完整图像验收结果。各模块实际覆盖范围见 L1 追溯矩阵与进度记录；尚未覆盖的异常分支和长期稳定性仍待验证。

测试实现统一归属 [tests](../../tests/docs/readme.md)，测试及实现代码引用 L1 的需求标签。L3 只在代码和代码注释中出现。


## 代码与验证入口

- 实现：[ofdm.py](../../phy/ofdm.py)
- 测试：[test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py)
- 运行及测试命令：[工程 README](../../README.md)

本次参考系统安装的官方 `ofdm_txrx.py`、官方 OFDM 回环示例及公开块模板，不迁移旧工程业务代码，也不读取接收器内部属性。

包头与载荷的星座选择从统一会话配置直接传入官方 TX/RX，不固定为默认组合；软件组合回归的实际状态见 L1 和进度记录。
