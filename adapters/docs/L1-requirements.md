# L1：adapters 需求

约束有效业务的往返转换及不支持输入的错误语义；语义有损恢复须另行定义质量需求，不能套用普通文件一致性验收。

关联范围：业务往返转换、类型扩展及有效载荷。架构见 [L2](L2-architecture.md)。

## 模块对外状态

| 状态 | 对外含义 |
| --- | --- |
| READY | 业务适配能力可用 |
| PROCESSING | 正在执行某项业务转换 |
| SUCCEEDED | 当前转换产生有效结果 |
| FAILED | 当前转换未产生有效业务结果 |
| CANCELLED | 转换已被主动取消 |

状态转换规则属于 L2；需求状态和验证状态另行记录。

## 需求与验收测试定义

### @req REQ-05 普通业务往返一致

- 需求状态：ACTIVE。
- 功能描述：将首期有效图像转换为传输载荷，并从完整载荷恢复等价业务内容。
- 验收条件 / TC-ADP-01：有效图像往返后内容一致；空内容与非图像内容明确拒绝，不产生无定义结果。
- 错误语义：ENCODING_FAILURE 表示无法产生有效载荷；DECODING_FAILURE 表示载荷无法恢复为有效业务。
- 相关对外状态：READY、PROCESSING、SUCCEEDED、FAILED。

### @req REQ-06 业务类型隔离

- 需求状态：ACTIVE。
- 功能描述：声明可处理的业务类型，保留恢复所需的业务描述；不支持类型不能静默使用另一类型。
- 验收条件 / TC-ADP-02：支持类型可辨识并正确恢复；未知类别及缺失业务描述明确拒绝，不影响已支持类别。
- 错误语义：UNSUPPORTED_BUSINESS 表示类型不支持；INVALID_METADATA 表示业务描述不满足恢复契约。
- 相关对外状态：READY、FAILED。

### @req REQ-07 非法载荷拒绝

- 需求状态：ACTIVE。
- 功能描述：拒绝格式无效或不满足业务恢复契约的载荷，不交付伪有效结果。
- 验收条件 / TC-ADP-03：损坏内容、描述与内容不一致、缺失必要内容均得到可识别失败，不输出成功业务。
- 错误语义：INVALID_PAYLOAD 表示内容或描述不符合业务契约；不将错误内容当作有效空业务。
- 相关对外状态：PROCESSING、FAILED。

### @req REQ-08 处理隔离与取消

- 需求状态：ACTIVE。
- 功能描述：不同业务任务的结果分别关联所属会话，并支持明确取消结论。
- 验收条件 / TC-ADP-04：多次任务及取消任务不混用结果；取消后不交付该任务的成功业务结果。
- 错误语义：PROCESSING_ABORTED 表示处理无法完成；主动取消单独报告，不影响其他已成立结果。
- 相关对外状态：PROCESSING、SUCCEEDED、FAILED、CANCELLED。

### @req REQ-38 校验后交付图像且保护已有输出

- 需求状态：ACTIVE。
- 功能描述：只交付内容完整且能作为图像读取的接收结果；失败、取消及无效内容不得损坏已有输出。
- 验收条件 / TC-ADP-05：有效图像接收后原始内容一致且可读取；不完整、非图像、错误描述和写入故障不替换已有结果；取消不留下冒充成功的输出。
- 错误语义：INVALID_PAYLOAD 表示接收内容不是有效图像；OUTPUT_UNAVAILABLE 表示交付失败，已有输出应保持。
- 相关对外状态：PROCESSING、SUCCEEDED、FAILED、CANCELLED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-05 | ACTIVE | TC-ADP-01（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image.py](../../adapters/image.py) | 本次完整图像内容恢复通过 |
| REQ-06 | ACTIVE | TC-ADP-02（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image.py](../../adapters/image.py) | 本次图像类别恢复通过；历史不支持类别测试通过 |
| REQ-07 | ACTIVE | TC-ADP-03（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image.py](../../adapters/image.py) | 历史非法内容测试通过；当前版故障路径待完整回归 |
| REQ-08 | ACTIVE | TC-ADP-04（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image.py](../../adapters/image.py) | 历史取消测试通过；当前版任务取消待完整回归 |
| REQ-38 | ACTIVE | TC-ADP-05（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image.py](../../adapters/image.py) | 本次有效图像交付通过；历史保护输出测试通过 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。
