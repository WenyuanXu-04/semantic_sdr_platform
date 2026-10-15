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
- 验收条件 / TC-PHY-03：分别选择受支持的包头和载荷调制，逐组合经真实配置加载、官方收发和图像重组完成软件回环，核对完整性、资源释放及结果中的实际调制设置；不支持设置明确拒绝；回环测试结论不被当作设备验收。
- 错误语义：UNSUPPORTED_PROFILE 表示设置超出支持范围；LOOPBACK_FAILURE 表示回环未满足契约。
- 相关对外状态：NOT_READY、READY、RUNNING、FAILED。

### @req REQ-17 间歇数据及停止可控

- 需求状态：ACTIVE。
- 功能描述：业务间歇输入、运行停止和恢复均具有明确结果，不依赖永久连续业务输入才能退出。
- 验收条件 / TC-PHY-04：间歇输入后后续有效包仍可恢复；停止可结束通路；不兼容的运行条件明确报告，未收到包不自动报告成功。
- 错误语义：STREAM_FAILURE 表示数据通路不能维持收发契约；单纯业务空闲不是传输成功。
- 相关对外状态：RUNNING、STOPPED、FAILED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-14 | ACTIVE | TC-PHY-01（本文件） | [test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py) | [ofdm.py](../../phy/ofdm.py) | 本次官方收发链路交付通过；历史非法 PDU 测试通过 |
| REQ-15 | ACTIVE | TC-PHY-02（本文件） | [test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py) | [ofdm.py](../../phy/ofdm.py) | 历史软件 IQ 损坏测试通过；硬件校验失败统计未验证 |
| REQ-16 | ACTIVE | TC-PHY-03（本文件） | [test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py) | [ofdm.py](../../phy/ofdm.py) | 本次默认集成及全部调制组合软件图像回环通过；其他调制的硬件验收未执行 |
| REQ-17 | ACTIVE | TC-PHY-04（本文件） | [test_phy_boundary.py](../../tests/test_phy_boundary.py)、[test_sessions.py](../../tests/test_sessions.py) | [ofdm.py](../../phy/ofdm.py) | 本次正常停止通过；当前版专项间歇输入验收未覆盖 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。
