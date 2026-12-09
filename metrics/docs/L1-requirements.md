# L1：metrics 需求

定义记录完整性、测量口径与记录故障，不规定输出格式、计时库或具体测量参数。

关联范围：实验可复现性、完整性结论及成功统计口径。架构见 [L2](L2-architecture.md)。

## 模块对外状态

| 状态 | 对外含义 |
| --- | --- |
| READY | 可接受新实验记录 |
| RECORDING | 正在汇集当前实验证据 |
| FINALIZED | 记录已形成确定结果，业务结果可以是成功或失败 |
| FAILED | 记录本身未完整生成 |

状态转换规则属于 L2；需求状态和验证状态另行记录。

## 需求与验收测试定义

### @req REQ-22 实验上下文关联

- 需求状态：ACTIVE。
- 功能描述：记录关联会话、业务类别、有效配置及反馈模式，并保留结束原因与完整性结论。
- 验收条件 / TC-MET-01：不同会话记录不混用；每份最终记录能确认实际运行上下文、业务结果与模式。
- 错误语义：MISSING_CONTEXT 表示必要上下文缺失，不得生成完整有效记录。
- 相关对外状态：READY、RECORDING、FINALIZED、FAILED。

### @req REQ-23 耗时口径区分

- 需求状态：ACTIVE。
- 功能描述：区分传输阶段耗时和包含初始化的总耗时，缺失或无效阶段明确标记不可用。
- 验收条件 / TC-MET-02：可辨识阶段耗时及总耗时；缺失、逆序或不完整的时间证据不产生有效耗时结论。
- 错误语义：INVALID_MEASUREMENT 表示计时证据不成立；无测量证据不能写成有效零耗时。
- 相关对外状态：RECORDING、FINALIZED。

### @req REQ-24 成功统计受结果约束

- 需求状态：ACTIVE。
- 功能描述：只有完整业务成功且测量有效时才能报告成功吞吐量。
- 验收条件 / TC-MET-03：成功且证据有效的会话可报告成功测量；校验失败、超时、取消及证据不足均不报告成功吞吐量。
- 错误语义：BUSINESS_NOT_SUCCESSFUL 表示业务结果不满足成功统计前提；MEASUREMENT_UNAVAILABLE 表示无法形成有效统计。
- 相关对外状态：RECORDING、FINALIZED。

### @req REQ-25 记录故障可辨识

- 需求状态：ACTIVE。
- 功能描述：记录无法持久保存或必要事件缺失时明确报告，记录失败不改变既有业务事实。
- 验收条件 / TC-MET-04：不可写目标及关键证据缺失均得到记录失败结论；业务成功与记录失败可同时被明确区分。
- 错误语义：RECORD_UNAVAILABLE 表示结果记录无法完整生成或保存，不等同于业务传输失败。
- 相关对外状态：RECORDING、FINALIZED、FAILED。

### @req REQ-42 发送阶段观测口径

- 需求状态：ACTIVE。
- 功能描述：记录发送提交、软件发送边界及待处理包峰值，保留其不能证明射频发完的限制。
- 验收条件 / TC-MET-05：实际会话记录已消费帧计数、队列峰值和提交至软件边界的延迟；源文件与配置身份可核验，未知硬件时间不补造。
- 错误语义：MEASUREMENT_UNAVAILABLE 表示无法形成有效的发送阶段观测，不得把未知进度补写为发送完成或射频确认。
- 相关对外状态：RECORDING、FINALIZED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-22 | ACTIVE | TC-MET-01（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [results.py](../../metrics/results.py) | 本次会话、配置、反馈及源码关联通过 |
| REQ-23 | ACTIVE | TC-MET-02（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [results.py](../../metrics/results.py) | 本次阶段及总耗时分别记录；历史无效计时测试通过 |
| REQ-24 | ACTIVE | TC-MET-03（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [results.py](../../metrics/results.py) | 本次成功吞吐量记录及此前超时无效记录符合契约 |
| REQ-25 | ACTIVE | TC-MET-04（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [results.py](../../metrics/results.py) | 本次记录完成；历史写入失败测试通过 |
| REQ-42 | ACTIVE | TC-MET-05（本文件） | [test_tx_progress.py](../../tests/test_tx_progress.py)、[test_sessions.py](../../tests/test_sessions.py) | [运行层](../../applications/runtime.py)、[图像会话](../../applications/session.py)、[tx_progress.py](../../phy/tx_progress.py) | 正式结果的进度口径、峰值、源码及完整性检查通过；射频发完时刻不在观测范围；证据见进度记录 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。

## 重构版本身份验收补充

拆分后的运行、通信和日志源码均纳入版本身份；成功统计、结果字段与原子保存语义保持，日志不能混入结构化业务结果。

本轮验证状态：基础与软件回归通过；实际设备同图交替对照通过，故障回滚等异常由受控替身验证，不能外推全部硬件故障和长期稳定性。历史证据独立保留。

框架重构的本轮证据：[验收报告](../../results/framework_refactor_20261015_234808/report.md)、[最终回归](../../results/framework_refactor_20261015_234808/final_tests_v2.log)。历史证据保留，不替代本轮验证。
