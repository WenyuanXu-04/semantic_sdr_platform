# L1：phy 需求

定义物理层的包收发、校验边界、软件回环及运行契约，不规定库选择或调制参数值。

关联范围：业务包交付、公共传输边界与流式生命周期。架构见 [L2](L2-architecture.md)。

## 模块对外状态

| 状态 | 对外含义 |
| --- | --- |
| NOT_READY | 收发能力尚未就绪 |
| READY | 可以启动数据通路 |
| RUNNING | 包与信号通路工作中 |
| STOPPED | 通路已停止 |
| FAILED | 通路不可用 |

状态转换规则属于 L2；需求状态和验证状态另行记录。

## 需求与验收测试定义

### @req REQ-14 业务包收发边界

- 需求状态：ACTIVE。
- 功能描述：在支持的运行条件下接受有效业务包，并在接收侧交付对应有效包；包边界不混合。
- 验收条件 / TC-PHY-01：连续不同业务包收发后保持内容与边界一致；无效包输入明确拒绝，不污染其他包。
- 错误语义：INVALID_PDU 表示输入不满足包边界契约；TRANSMIT_FAILURE 表示不能接受或发出有效包。
- 相关对外状态：READY、RUNNING、FAILED。

### @req REQ-15 接收校验边界

- 需求状态：ACTIVE。
- 功能描述：只向上层交付物理校验通过的包，不将物理包通过等同于完整业务成功。
- 验收条件 / TC-PHY-02：有效包交付；校验失败包不作为有效载荷交付；完整业务结论仍由上层判定。
- 错误语义：PACKET_REJECTED 表示单包未通过接收要求，不等于整个通路故障或有效空包。
- 相关对外状态：RUNNING、FAILED。

### @req REQ-16 软件回环可验证

- 需求状态：ACTIVE。
- 功能描述：提供无需设备即可验证包往返的受控测试条件，并明确能力及限制。
- 验收条件 / TC-PHY-03：分别选择受支持的包头和载荷调制，逐组合在受控软件条件下完成图像往返，核对完整性、资源释放及记录中的实际选择；不支持设置明确拒绝；回环测试结论不被当作设备验收。
- 错误语义：UNSUPPORTED_PROFILE 表示设置超出支持范围；LOOPBACK_FAILURE 表示回环未满足契约。
- 相关对外状态：NOT_READY、READY、RUNNING、FAILED。

### @req REQ-17 间歇数据及停止可控

- 需求状态：ACTIVE。
- 功能描述：业务间歇输入、运行停止和恢复均具有明确结果，不依赖永久连续业务输入才能退出。
- 验收条件 / TC-PHY-04：间歇输入后后续有效包仍可恢复；停止可结束通路；不兼容的运行条件明确报告，未收到包不自动报告成功。
- 错误语义：STREAM_FAILURE 表示数据通路不能维持收发契约；单纯业务空闲不是传输成功。
- 相关对外状态：RUNNING、STOPPED、FAILED。

### @req REQ-40 发送进度与有界排队

- 需求状态：ACTIVE。
- 功能描述：发送入口、IQ 生成和软件发送边界应可区分；排队有界，空闲包不能无限占据恢复通路。
- 验收条件 / TC-PHY-05：发送进度与已提交包一一对应；包尚未完整经过软件发送边界时不释放对应容量，完成通知不重复；持续输入时积压保持有界，关联错误明确失败；软件进度不冒充射频确认。
- 错误语义：TX_PROGRESS_FAILURE 表示观测或恢复契约无法成立，不得补造发送完成。
- 相关对外状态：READY、RUNNING、FAILED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-14 | ACTIVE | TC-PHY-01（本文件） | [test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py) | [ofdm.py](../../phy/ofdm.py) | 本次官方收发链路交付通过；历史非法 PDU 测试通过 |
| REQ-15 | ACTIVE | TC-PHY-02（本文件） | [test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py) | [ofdm.py](../../phy/ofdm.py) | 历史软件 IQ 损坏测试通过；硬件校验失败统计未验证 |
| REQ-16 | ACTIVE | TC-PHY-03（本文件） | [test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py) | [ofdm.py](../../phy/ofdm.py) | 调制配置版与发送优化版均有全部组合的小图软件回环证据；优化前另有全组合硬件实测，含成功和失败；优化后默认组合通过，其他组合仅有局部实测，未完成全组合硬件复验；分版本证据见下表 |
| REQ-17 | ACTIVE | TC-PHY-04（本文件） | [test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py) | [ofdm.py](../../phy/ofdm.py) | 本次正常停止通过；当前版专项间歇输入验收未覆盖 |
| REQ-40 | ACTIVE | TC-PHY-05（本文件） | [test_tx_progress.py](../../tests/test_tx_progress.py)、[test_sessions.py](../../tests/test_sessions.py) | [tx_progress.py](../../phy/tx_progress.py)、[ofdm.py](../../phy/ofdm.py) | 半帧、顺序关联、有界完成及软件图像回归通过；默认设备原图对照与正式复验通过；证据见下表及进度记录 |

## 分版本验证证据

本表仅索引既有测试事实，不规定实现或配置参数；完整版本身份、测试条件及逐次结果保存在证据中。历史成功、历史失败及当前未验证分别记录，不能相互替代。

| 被测阶段 | 实际覆盖与限制 | 证据 |
| --- | --- | --- |
| 调制配置版 | 全部组合的小图软件回环通过；硬件全组合重复实测部分成功、部分恢复失败，不能记为全组合通过 | [软件回归](../../results/modulation_20261015_regression.json)、[硬件实测报告](../../results/e310_modulation_benchmark_20261015_183600/report.md)、[逐组结果](../../results/e310_modulation_benchmark_20261015_183600/summary.json) |
| 优化前耗时排查 | 受控对照复现了软件长图缺片与部分包长的通路错误；诊断不是修复或通过证据 | [排查报告](../../results/e310_timing_diagnosis_20261015_184746/report.md)、[执行范围核验](../../results/e310_timing_diagnosis_20261015_184746/verification.json) |
| 隔离发送优化版 | 默认组合的硬件对照通过；其他组合仅有局部实测，仍存在大图恢复失败，未完成全组合硬件复验 | [优化验收报告](../../results/tx_progress_optimization_20261015/report.md) |
| 正式工程发送优化版 | 全部组合的小图软件回环及默认组合硬件原图复验通过；不能外推其他组合或长时间稳定性 | [最终回归](../../results/tx_progress_optimization_20261015/final_tests.log)、[源码身份及范围](../../results/tx_progress_optimization_20261015/summary.json) |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。

## 运行边界重构验收补充

重构后仍验证包边界、物理校验、有界进度及停止语义；设备和等待执行单元的所有者变化不能改变业务交付结论。

本轮验证状态：基础与软件回归通过；实际设备同图交替对照通过，故障回滚等异常由受控替身验证，不能外推全部硬件故障和长期稳定性。历史证据独立保留。

框架重构的本轮证据：[验收报告](../../results/framework_refactor_20261015_234808/report.md)、[最终回归](../../results/framework_refactor_20261015_234808/final_tests_v2.log)。历史证据保留，不替代本轮验证。
