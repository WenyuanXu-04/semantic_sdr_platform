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
- 验收条件 / TC-TST-04：缺陷修复有针对性回归证据；调制配置变更覆盖有效组合、非法类型与不支持值，并通过官方软件图像回环核对收发与结果快照；有效共享测试不因局部需求废弃被删除；未执行验证明确保留缺项。
- 错误语义：REGRESSION_UNVERIFIED 表示变更缺乏所需验证，不能报告为验收完成。
- 相关对外状态：NOT_RUN、PASSED、FAILED、ERROR、SKIPPED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-33 | ACTIVE | TC-TST-01（本文件） | [test_traceability.py](../../tests/test_traceability.py) | [test_traceability.py](../../tests/test_traceability.py) | 本次基础和官方软件集成回归通过；设备验收跳过，历史硬件证据范围不变 |
| REQ-34 | ACTIVE | TC-TST-02（本文件） | [test_traceability.py](../../tests/test_traceability.py) | [test_traceability.py](../../tests/test_traceability.py) | 本次基础和官方软件集成回归通过；设备验收跳过，历史硬件证据范围不变 |
| REQ-35 | ACTIVE | TC-TST-03（本文件） | [test_traceability.py](../../tests/test_traceability.py) | [test_traceability.py](../../tests/test_traceability.py) | 本次基础和官方软件集成回归通过；设备验收跳过，历史硬件证据范围不变 |
| REQ-36 | ACTIVE | TC-TST-04（本文件） | [test_traceability.py](../../tests/test_traceability.py) | [test_traceability.py](../../tests/test_traceability.py) | 本次基础和官方软件集成回归通过；设备验收跳过，历史硬件证据范围不变 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。
