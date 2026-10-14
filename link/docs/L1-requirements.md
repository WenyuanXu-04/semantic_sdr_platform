# L1：link 需求

定义完整字节业务的包传输与恢复契约；当前反馈只服务本地联测，无线回程不属于已支持能力。

关联范围：完整业务传输、会话隔离与反馈恢复。架构见 [L2](L2-architecture.md)。

## 模块对外状态

| 状态 | 对外含义 |
| --- | --- |
| READY | 可接受新的业务传输 |
| TRANSFERRING | 发送或接收业务尚未完整 |
| WAITING_FEEDBACK | 当前发送端等待有效反馈 |
| SUCCEEDED | 业务完整性已成立且交付完成 |
| FAILED | 业务无法完整交付 |
| CANCELLED | 传输被主动取消 |

状态转换规则属于 L2；需求状态和验证状态另行记录。

## 需求与验收测试定义

### @req REQ-09 分片与重组完整

- 需求状态：ACTIVE。
- 功能描述：将有效业务载荷承载为可恢复的业务包集合，并恢复完整载荷。
- 验收条件 / TC-LNK-01：有效载荷经包集合往返后保持一致；缺失片段不会提前交付为完整结果。
- 错误语义：INVALID_TRANSFER 表示业务传输描述无效；INCOMPLETE_TRANSFER 表示没有形成完整业务。
- 相关对外状态：READY、TRANSFERRING、SUCCEEDED、FAILED。

### @req REQ-10 去重乱序与会话隔离

- 需求状态：ACTIVE。
- 功能描述：在允许的乱序和重复到达下保持结果一致，不混用不同会话或冲突包。
- 验收条件 / TC-LNK-02：乱序及重复包不改变最终载荷；跨会话包不混入，即使不同会话传输同一份内容；相同位置的冲突内容得到明确处理而非静默覆盖。
- 错误语义：INVALID_PACKET 表示包不符合契约；PACKET_CONFLICT 表示同一业务位置存在矛盾内容。
- 相关对外状态：TRANSFERRING、SUCCEEDED、FAILED。

### @req REQ-11 完整业务校验

- 需求状态：ACTIVE。
- 功能描述：完整载荷满足端到端完整性要求后才报告业务成功。
- 验收条件 / TC-LNK-03：正确载荷通过；内容损坏、错误身份及不一致描述不能获得成功结果，即使单包已被下层接受。
- 错误语义：INTEGRITY_FAILURE 表示完整业务校验不成立；不得继续向上游交付成功载荷。
- 相关对外状态：TRANSFERRING、SUCCEEDED、FAILED。

### @req REQ-12 有界恢复及反馈声明

- 需求状态：ACTIVE。
- 功能描述：明确反馈适用范围，并使缺失反馈或丢包恢复具有可终止结论。
- 验收条件 / TC-LNK-04：可恢复丢包最终正确交付；持续丢失或反馈缺失最终失败；未支持反馈模式明确拒绝，结果记录真实模式。
- 错误语义：RECOVERY_EXHAUSTED 表示恢复已无法继续；UNSUPPORTED_FEEDBACK 表示模式不支持；无反馈不等于确认。
- 相关对外状态：TRANSFERRING、WAITING_FEEDBACK、SUCCEEDED、FAILED。

### @req REQ-13 传输状态资源有界

- 需求状态：ACTIVE。
- 功能描述：传输资源不足、业务超过允许容量或包描述超出接收边界时明确报告容量问题，取消后清理当前业务状态，不污染后续会话。
- 验收条件 / TC-LNK-05：持续输入或不完整业务不能无限积累资源；取消后旧包不使新会话成功，后续有效会话可独立完成。
- 错误语义：CAPACITY_EXCEEDED 表示当前不能接纳更多业务状态；主动取消单独报告。
- 相关对外状态：READY、TRANSFERRING、WAITING_FEEDBACK、FAILED、CANCELLED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-09 | ACTIVE | TC-LNK-01（本文件） | [test_protocol.py](../../tests/test_protocol.py)、[test_phy_boundary.py](../../tests/test_phy_boundary.py) | [protocol.py](../../link/protocol.py) | 本次全部分片重组通过；历史缺片场景测试通过 |
| REQ-10 | ACTIVE | TC-LNK-02（本文件） | [test_protocol.py](../../tests/test_protocol.py)、[test_phy_boundary.py](../../tests/test_phy_boundary.py) | [protocol.py](../../link/protocol.py) | 本次重复包去重通过；历史乱序及会话隔离测试通过 |
| REQ-11 | ACTIVE | TC-LNK-03（本文件） | [test_protocol.py](../../tests/test_protocol.py)、[test_phy_boundary.py](../../tests/test_phy_boundary.py) | [protocol.py](../../link/protocol.py) | 本次完整内容校验通过；历史损坏内容测试通过 |
| REQ-12 | ACTIVE | TC-LNK-04（本文件） | [test_protocol.py](../../tests/test_protocol.py)、[test_phy_boundary.py](../../tests/test_phy_boundary.py) | [protocol.py](../../link/protocol.py) | 本次本地反馈恢复通过；历史预算耗尽测试通过 |
| REQ-13 | ACTIVE | TC-LNK-05（本文件） | [test_protocol.py](../../tests/test_protocol.py)、[test_phy_boundary.py](../../tests/test_phy_boundary.py) | [protocol.py](../../link/protocol.py) | 历史容量及取消测试通过；当前版高负载资源实测未覆盖 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。
