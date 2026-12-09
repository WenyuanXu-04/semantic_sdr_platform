# L1：hardware 需求

约束设备就绪、配置一致性、数据通路及资源释放，不指定具体硬件参数值或驱动库。

关联范围：设备资源可用性、信号收发及会话退出。架构见 [L2](L2-architecture.md)。

## 模块对外状态

| 状态 | 对外含义 |
| --- | --- |
| UNAVAILABLE | 设备无法使用或尚未确认可用 |
| INITIALIZING | 正在建立有效设备状态 |
| READY | 最终配置已确认且可运行 |
| RUNNING | 设备数据通路运行中 |
| STOPPED | 通路停止且资源已确认释放 |
| FAILED | 设备初始化或运行失败 |

状态转换规则属于 L2；需求状态和验证状态另行记录。

## 需求与验收测试定义

### @req REQ-18 设备就绪判定

- 需求状态：ACTIVE。
- 功能描述：明确报告设备可用、初始化成立或失败；不可用设备不能被报告为已就绪。
- 验收条件 / TC-HW-01：有效设备能够达到就绪；设备不可达或能力不足时报告明确失败及最后进行的初始化阶段，不启动伪运行。
- 错误语义：DEVICE_UNAVAILABLE 表示设备不可访问；DEVICE_UNSUPPORTED 表示设备能力不满足要求。
- 相关对外状态：UNAVAILABLE、INITIALIZING、READY、FAILED。

### @req REQ-19 最终配置一致

- 需求状态：ACTIVE。
- 功能描述：就绪状态应反映实际生效的收发设置，共享资源配置不得造成未报告的相互覆盖。
- 验收条件 / TC-HW-02：配置完成后实际读回的收发设置与声明一致；注入配置拒绝或共享设置覆盖时不会错误地报告 READY。速率配置调整后重新核对实际收发设置与图像交付，不以驱动接受设置代替通路验收。
- 错误语义：CONFIGURATION_REJECTED 表示设备未接受设置；CONFIGURATION_INCONSISTENT 表示最终状态与声明不一致。
- 相关对外状态：INITIALIZING、READY、FAILED。

### @req REQ-20 信号通路可观测

- 需求状态：ACTIVE。
- 功能描述：在支持条件下提供设备信号收发，明确报告影响连续性或可恢复性的异常。
- 验收条件 / TC-HW-03：正常输入可收发；间歇输入、欠载、过载或断连有可辨识结论，不以设备空闲推导业务成功。
- 错误语义：DATA_PATH_FAILURE 表示收发通路失效；CONTINUITY_LOSS 表示数据连续性不满足运行要求。
- 相关对外状态：READY、RUNNING、FAILED。

### @req REQ-21 释放与重新使用

- 需求状态：ACTIVE。
- 功能描述：停止或故障后给出资源释放结论，后续使用须重新确认设备状态。
- 验收条件 / TC-HW-04：正常停止和初始化中途失败都能清理已有占用；释放失败明确报告，不宣告已可复用。
- 错误语义：RELEASE_FAILURE 表示设备占用未确认解除；清理失败不能被正常停止结果掩盖。
- 相关对外状态：INITIALIZING、RUNNING、STOPPED、FAILED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-18 | ACTIVE | TC-HW-01（本文件） | [test_hardware_contract.py](../../tests/test_hardware_contract.py)、[test_sessions.py](../../tests/test_sessions.py) | [e310.py](../../hardware/e310.py) | 本次真实设备就绪及接口模拟通过 |
| REQ-19 | ACTIVE | TC-HW-02（本文件） | [test_hardware_contract.py](../../tests/test_hardware_contract.py)、[test_sessions.py](../../tests/test_sessions.py) | [e310.py](../../hardware/e310.py) | 本次实际读回及接口模拟通过；共享覆盖实测未覆盖 |
| REQ-20 | ACTIVE | TC-HW-03（本文件） | [test_hardware_contract.py](../../tests/test_hardware_contract.py)、[test_sessions.py](../../tests/test_sessions.py) | [e310.py](../../hardware/e310.py) | 本次完整图像收发通过；O/U 已观察，异常定位及断连契约待验证 |
| REQ-21 | ACTIVE | TC-HW-04（本文件） | [test_hardware_contract.py](../../tests/test_hardware_contract.py)、[test_sessions.py](../../tests/test_sessions.py) | [e310.py](../../hardware/e310.py) | 本次正常停止通过；故障释放实测未覆盖 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。

REQ-18/REQ-19/REQ-20/REQ-21 的速率调优实测证据见 [验收报告](../../results/sample_rate_optimization_20261015_204820/report.md)：候选交替对照及当前默认入口均完成设备读回、图像完整交付和正常释放。软件回归与实际设备结论分别记录；日志仍有连续性异常提示，完整事件统计、断连、故障释放和全部滤波器状态实测不在本次通过范围内。

后续 [高速率与容量测试](../../results/high_rate_optimization_20261015_205818/report.md) 同时保留正常交付和恢复耗尽；正常及失败的设备运行均确认释放，原始阶段观测不能代替精确连续性计量。网络初始化前提失败不作为设备性能结论，当前默认配置保留并通过独立交付验收。

## 设备资源边界重构验收补充

运行层显式持有设备，物理层停止后才释放资源；部分初始化失败及重复停止不能伪称可复用。

本轮验证状态：基础与软件回归通过；实际设备同图交替对照通过，故障回滚等异常由受控替身验证，不能外推全部硬件故障和长期稳定性。历史证据独立保留。

框架重构的本轮证据：[验收报告](../../results/framework_refactor_20261015_234808/report.md)、[最终回归](../../results/framework_refactor_20261015_234808/final_tests_v2.log)。历史证据保留，不替代本轮验证。
