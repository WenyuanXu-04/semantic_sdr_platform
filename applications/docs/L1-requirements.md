# L1：applications 需求

定义应用对外的输入、结果与会话生命周期契约，首期面向图像传输。

关联范围：业务输入输出、会话生命周期与结果上下文。架构见 [L2](L2-architecture.md)。

## 模块对外状态

| 状态 | 对外含义 |
| --- | --- |
| NOT_READY | 必要输入或资源尚未就绪 |
| READY | 可以接受新会话 |
| RUNNING | 正在传输或恢复业务 |
| SUCCEEDED | 业务结果已完整交付 |
| FAILED | 会话失败，结果不成立 |
| CANCELLED | 会话被主动取消 |

状态转换规则属于 L2；需求状态和验证状态另行记录。

## 需求与验收测试定义

### @req REQ-01 输入与输出契约

- 需求状态：ACTIVE。
- 功能描述：接收有效业务输入及输出目标，交付可识别的业务结果；拒绝无效输入或不可用输出目标。
- 验收条件 / TC-APP-01：有效输入产生可读取且内容一致的结果；无效输入、不可写目标分别明确失败且不产生伪成功结果。
- 错误语义：INVALID_INPUT 表示业务输入不可接受；OUTPUT_UNAVAILABLE 表示结果无法交付。
- 相关对外状态：NOT_READY、READY、SUCCEEDED、FAILED。

### @req REQ-02 会话结果唯一

- 需求状态：ACTIVE。
- 功能描述：每次会话具有可区分的身份、明确状态和唯一最终结果。
- 验收条件 / TC-APP-02：完成、故障和取消竞争时只产生一个最终结论；连续会话的结果不混用。
- 错误语义：SESSION_CONFLICT 表示当前会话与新请求冲突；重复结束通知不生成第二个终态。
- 相关对外状态：READY、RUNNING、SUCCEEDED、FAILED、CANCELLED。

### @req REQ-03 停止与资源释放

- 需求状态：ACTIVE。
- 功能描述：正常结束、故障和主动停止后，报告退出结论并释放会话占用。
- 验收条件 / TC-APP-03：三类结束场景均可退出；后续会话能够重新确认并使用资源；释放失败可被辨识。
- 错误语义：RELEASE_FAILURE 表示资源未确认释放，不能将系统报告为已可复用。
- 相关对外状态：RUNNING、SUCCEEDED、FAILED、CANCELLED、NOT_READY。

### @req REQ-04 运行上下文可追溯

- 需求状态：ACTIVE。
- 功能描述：会话结果关联其业务类别、有效配置和反馈模式。
- 验收条件 / TC-APP-04：结果中的上下文与实际会话一致；无效配置及不支持模式不能进入有效传输。
- 错误语义：INVALID_CONFIGURATION 表示设置不满足运行契约；UNSUPPORTED_FEEDBACK 表示模式不可用。
- 相关对外状态：NOT_READY、READY、FAILED。

### @req REQ-37 无界面图像收发入口

- 需求状态：ACTIVE。
- 功能描述：提供无需可视化搭建工具的图像收发入口，明确区分软件验证和真实设备运行。
- 验收条件 / TC-APP-05：相同图像业务可分别选择软件及设备通路；成功时输出完整图像和结果，故障、超时及取消返回可辨识失败结论。
- 错误语义：UNSUPPORTED_MODE 表示运行模式不受支持；TRANSFER_TIMEOUT 表示业务未在允许运行窗口内完成。
- 相关对外状态：NOT_READY、READY、RUNNING、SUCCEEDED、FAILED、CANCELLED。

### @req REQ-39 初始化和停止具有有界结果

- 需求状态：ACTIVE。
- 功能描述：设备初始化和退出不能使整个入口无限等待；业务结果与资源释放结论分别报告。
- 验收条件 / TC-APP-06：注入初始化阻塞及退出阻塞时，入口最终结束并报告失败或资源未确认释放；初始化失败保留最后进行的阶段；监督器因超时发起的停止仍报告超时失败；正常运行退出后能够再次执行。
- 错误语义：INITIALIZATION_TIMEOUT 表示初始化未及时就绪；RELEASE_FAILURE 表示资源释放未确认；不得报告已可复用。
- 相关对外状态：NOT_READY、RUNNING、SUCCEEDED、FAILED、CANCELLED。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-01 | ACTIVE | TC-APP-01（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image_transfer.py](../../applications/image_transfer.py) | 图像成功交付通过；历史输入错误测试通过 |
| REQ-02 | ACTIVE | TC-APP-02（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image_transfer.py](../../applications/image_transfer.py) | 本次唯一成功结果通过；并发结束竞争仍待专项验证 |
| REQ-03 | ACTIVE | TC-APP-03（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image_transfer.py](../../applications/image_transfer.py) | 本次正常释放通过；当前版完整取消/故障回归待执行 |
| REQ-04 | ACTIVE | TC-APP-04（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image_transfer.py](../../applications/image_transfer.py) | 本次配置及反馈上下文关联通过 |
| REQ-37 | ACTIVE | TC-APP-05（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image_transfer.py](../../applications/image_transfer.py) | 软件及本次设备正常图像收发通过；全部故障分支未覆盖 |
| REQ-39 | ACTIVE | TC-APP-06（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [image_transfer.py](../../applications/image_transfer.py) | 当前版正常初始化/退出通过；新超时语义测试未提供结果 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。
