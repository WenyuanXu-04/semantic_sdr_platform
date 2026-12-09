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
- 验收条件 / TC-APP-04：结果中的上下文与实际会话一致；无效配置及不支持模式不能进入有效传输。性能诊断可辨识初始化、预热、业务传输和停止的控制域阶段边界；日志接收顺序不被声明为设备异常发生的精确时间或丢样本数量。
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

### @req REQ-43 连续多图传输复用收发资源

- 需求状态：ACTIVE（需求方向已确认，延期实施；当前仅登记，不启动开发）。
- 功能描述：在收发配置保持一致的条件下，同一次运行可连续传输多张图像，仅在开始时初始化和配置设备，后续图像复用已就绪的收发资源，减少逐图重新启动产生的总耗时；每张图像具有独立身份、输出及结果。
- 验收条件 / TC-APP-07：连续图像仅在首次进入时执行完整设备初始化和配置；各图像均独立满足完整性、可读性和交付要求，不混用分片或结果；记录首次初始化耗时和各图像传输耗时，能够与逐图重新启动的总耗时比较；结束、取消或资源故障具有明确结论，退出后确认资源释放。
- 错误语义：沿用设备初始化、配置不一致、传输和资源释放的既有错误语义；失效或未确认可用的资源不能被声明可复用，单张图像失败不能记为成功。失败后是否继续后续图像等策略在实施前另行确认。
- 相关对外状态：NOT_READY、READY、RUNNING、SUCCEEDED、FAILED、CANCELLED；多图结果与资源可用状态的关系待后续架构评估，不改变当前单图状态接口。
- 实施安排：当前不修改程序、配置或测试；后续收到明确实施指令后，先评估生命周期、会话隔离、故障处理及计时边界，再实现并验证。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-01 | ACTIVE | TC-APP-01（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [入口](../../applications/image_transfer.py)、[运行层](../runtime.py)、[图像会话](../session.py) | 图像成功交付通过；历史输入错误测试通过 |
| REQ-02 | ACTIVE | TC-APP-02（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [入口](../../applications/image_transfer.py)、[运行层](../runtime.py)、[图像会话](../session.py) | 本次唯一成功结果通过；并发结束竞争仍待专项验证 |
| REQ-03 | ACTIVE | TC-APP-03（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [入口](../../applications/image_transfer.py)、[运行层](../runtime.py)、[图像会话](../session.py) | 正常释放、运行取消、统计失败清理及启动失败回滚测试通过；未覆盖所有真实设备故障 |
| REQ-04 | ACTIVE | TC-APP-04（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [入口](../../applications/image_transfer.py)、[运行层](../runtime.py)、[图像会话](../session.py) | 本次配置及反馈上下文关联通过 |
| REQ-37 | ACTIVE | TC-APP-05（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [入口](../../applications/image_transfer.py)、[运行层](../runtime.py)、[图像会话](../session.py) | 软件及本次设备正常图像收发通过；全部故障分支未覆盖 |
| REQ-39 | ACTIVE | TC-APP-06（本文件） | [test_sessions.py](../../tests/test_sessions.py)、[test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [入口](../../applications/image_transfer.py)、[运行层](../runtime.py)、[图像会话](../session.py) | 初始化/停止阻塞、阶段保留、真实信号停止及启动失败回滚通过；强制终止不声明释放 |
| REQ-43 | ACTIVE | TC-APP-07（本文件） | 待编写 | 待实现 | 延期实施，仅记录需求；未设计完成、未实现、未验证，现有独立重复会话测试不作为资源复用通过证据 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。

REQ-04 的控制阶段观测由 [命令行软件集成测试](../../tests/test_sessions.py) 联合验证阶段顺序、时基、完整交付和释放；本轮基础及软件回归通过，实际设备默认入口交付通过。有限控制阶段不表示连续性事件已精确计量，详见 [高速率及阶段观测报告](../../results/high_rate_optimization_20261015_205818/report.md)。

## 运行层重构验收补充

保持既有启动方式、输入输出、终态及错误码；业务编排、项目执行单元与停止协调具有唯一所有者，初始化部分失败可回滚。跨线程和跨进程消息的容量、关闭、故障与停止唤醒可验证。

本轮验证状态：基础与软件回归通过；实际设备同图交替对照通过，故障回滚等异常由受控替身验证，不能外推全部硬件故障和长期稳定性。历史证据独立保留。

框架重构的本轮证据：[验收报告](../../results/framework_refactor_20261015_234808/report.md)、[最终回归](../../results/framework_refactor_20261015_234808/final_tests_v2.log)。历史证据保留，不替代本轮验证。
