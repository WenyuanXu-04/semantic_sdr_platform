# L1：tests 需求

定义测试覆盖、证据归属与结果语义；用户已执行基础测试、官方软件回环及硬件接口测试，并提供实际图像收发结果；场景和代码存在不代表全部版本及分支已验收。

关联范围：各模块验收、回归验证及需求—测试—实现追溯。架构见 [L2](L2-architecture.md)。

## 模块对外状态

| 状态 | 对外含义 |
| --- | --- |
| NOT_RUN | 测试尚未执行 |
| RUNNING | 测试执行中 |
| PASSED | 验收条件有有效证据支持 |
| FAILED | 实际行为不满足验收契约 |
| ERROR | 测试条件或执行异常，未形成有效契约判定 |
| SKIPPED | 前提条件不具备，已明确跳过 |

状态转换规则属于 L2；需求状态和验证状态另行记录。

## 需求与验收测试定义

### @req REQ-33 需求及错误语义覆盖

- 需求状态：ACTIVE。
- 功能描述：有效需求关联可识别验收场景，覆盖正常行为、错误语义和相关对外状态。
- 验收条件 / TC-TST-01：各有效模块需求能定位测试定义；实现后能定位实际测试及证据；缺项明确记录，草案与废弃需求单独辨识。
- 错误语义：TRACEABILITY_GAP 表示需求、测试或实现关联缺失，不能将缺项认定为已验证。
- 相关对外状态：NOT_RUN、PASSED、FAILED、ERROR。

### @req REQ-34 分层验证及设备前提

- 需求状态：ACTIVE。
- 功能描述：业务契约、跨模块集成与设备验收具有可辨识范围，设备不可用不能产生设备通过结论。
- 验收条件 / TC-TST-02：独立业务测试无需设备；软件回环与硬件结论分别记录；无设备时明确跳过或条件错误，不能标为通过。
- 错误语义：TEST_PREREQUISITE_UNAVAILABLE 表示验收条件不具备；软件通过不代替硬件通过。
- 相关对外状态：NOT_RUN、RUNNING、PASSED、FAILED、ERROR、SKIPPED。

### @req REQ-35 证据身份与结果可信

- 需求状态：ACTIVE。
- 功能描述：每次测试关联被测需求、当前实现版本、实际上下文及结果，区分失败、执行错误和未运行。
- 验收条件 / TC-TST-03：成功、断言失败、执行异常和跳过均有明确结论；证据属于当前被测实现，不复用旧工程记录作为通过。
- 错误语义：INVALID_TEST_EVIDENCE 表示证据身份或上下文不足，不能报告有效通过。
- 相关对外状态：NOT_RUN、RUNNING、PASSED、FAILED、ERROR、SKIPPED。

### @req REQ-36 回归与缺陷验证

- 需求状态：ACTIVE。
- 功能描述：功能变更与缺陷修复的验证能够关联受影响需求，废弃后保留必要历史追溯。
- 验收条件 / TC-TST-04：缺陷修复有针对性回归证据；调制配置变更覆盖有效组合、非法类型与不支持值，并通过软件图像回环核对收发与实际设置记录；默认配置验收与采用已知兼容配置的调制组合验收分别记录，不将组合通过外推为所有包长通过；速率调优保留相同业务条件下的交替对照、设备读回和完整交付证据，区分业务耗时与总耗时，不以最佳单次代替重复结果；发现的兼容失败保留原始证据；有效共享测试不因局部需求废弃被删除；未执行验证明确保留缺项。
- 错误语义：REGRESSION_UNVERIFIED 表示变更缺乏所需验证，不能报告为验收完成。
- 相关对外状态：NOT_RUN、PASSED、FAILED、ERROR、SKIPPED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-33 | ACTIVE | TC-TST-01（本文件） | [test_traceability.py](../../tests/test_traceability.py) | [test_traceability.py](../../tests/test_traceability.py) | 发送优化版基础和软件集成回归通过；硬件自动测试跳过，另有显式硬件实验；证据见下文 |
| REQ-34 | ACTIVE | TC-TST-02（本文件） | [test_traceability.py](../../tests/test_traceability.py) | [test_traceability.py](../../tests/test_traceability.py) | 软件、硬件自动跳过及显式设备实验分别记录，不相互替代；证据见下文 |
| REQ-35 | ACTIVE | TC-TST-03（本文件） | [test_traceability.py](../../tests/test_traceability.py) | [test_traceability.py](../../tests/test_traceability.py) | 不同源码和配置身份分别关联；历史归档不算重跑测试；当前速率软件回归与设备运行另存实际证据；见下文 |
| REQ-36 | ACTIVE | TC-TST-04（本文件） | [test_traceability.py](../../tests/test_traceability.py)、[test_tx_progress.py](../../tests/test_tx_progress.py)、[test_sessions.py](../../tests/test_sessions.py) | [test_traceability.py](../../tests/test_traceability.py)、[test_tx_progress.py](../../tests/test_tx_progress.py)、[test_sessions.py](../../tests/test_sessions.py) | 发送进度、选择恢复、取消及软件组合回归通过；大图缺片和部分包长错误仍未解决；证据见下文 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。

## 分版本证据入口

- 调制配置版：[软件回归范围](../../results/modulation_20261015_regression.json)、[硬件组合实测](../../results/e310_modulation_benchmark_20261015_183600/report.md)。硬件结果同时包含成功和失败，不能替代发送优化版的复验。
- 优化前诊断：[耗时排查](../../results/e310_timing_diagnosis_20261015_184746/report.md)、[次数与源码未变核验](../../results/e310_timing_diagnosis_20261015_184746/verification.json)。诊断结果不等于缺陷已修复。
- 发送优化版：[最终回归日志](../../results/tx_progress_optimization_20261015/final_tests.log)、[版本与执行范围](../../results/tx_progress_optimization_20261015/summary.json)、[显式设备对照](../../results/tx_progress_optimization_20261015/report.md)。硬件自动测试的跳过结论保留。
- 本次证据归档：[原文件与归档校验清单](../../results/compliance_followup_20261015/archive_manifest.json)。归档及文档修订未重新运行上述测试。
- 默认配置调优：[验收报告](../../results/default_packet512_20261015_2036/report.md)、[首次失败回归](../../results/default_packet512_20261015_2036/regression.log)、[显式兼容配置回归](../../results/default_packet512_20261015_2036/regression_compatible_profiles.log)。默认入口、显式历史配置及设备原图分别验证；组合回归限定包长范围，不表示首次发现的官方缓冲问题已修复。
- 速率配置调优：[本轮报告](../../results/sample_rate_optimization_20261015_204820/report.md)、[软件回归](../../results/sample_rate_optimization_20261015_204820/regression.log)、[交替设备对照](../../results/sample_rate_optimization_20261015_204820/summary.json)、[当前默认入口](../../results/sample_rate_optimization_20261015_204820/default_acceptance.json)。软件回归通过且硬件自动测试跳过；另行设备运行均完整交付，不宣称 IQ 全程连续。
- 高速率与容量复验：[报告](../../results/high_rate_optimization_20261015_205818/report.md)、[软件回归](../../results/high_rate_optimization_20261015_205818/followup_20261015_2308/regression.log)。新增真实命令行控制阶段观测测试，软件回归通过；设备测试分别保留成功、恢复耗尽与网络前提失败，未将小样本筛查收益当作可重复提速。

## 框架重构验证验收补充

既有回归作为基线；另覆盖通信关闭唤醒、容量故障、部分启动回滚、信号停止、日志与结构化结果分离及分层配置兼容，设备与软件证据分别记录。

本轮验证状态：基础与软件回归通过；实际设备同图交替对照通过，故障回滚等异常由受控替身验证，不能外推全部硬件故障和长期稳定性。历史证据独立保留。

框架重构的本轮证据：[验收报告](../../results/framework_refactor_20261015_234808/report.md)、[最终回归](../../results/framework_refactor_20261015_234808/final_tests_v2.log)。历史证据保留，不替代本轮验证。
