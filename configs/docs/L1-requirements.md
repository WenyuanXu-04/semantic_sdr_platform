# L1：configs 需求

定义配置有效性、能力边界和会话一致性，不规定存储格式、解析库或任何运行参数值。

关联范围：运行前提检查、模块协作及实验可复现性。架构见 [L2](L2-architecture.md)。

## 模块对外状态

| 状态 | 对外含义 |
| --- | --- |
| UNVALIDATED | 配置尚未建立有效性结论 |
| VALID | 配置满足当前支持能力及一致性契约 |
| INVALID | 配置缺失、冲突或不受支持 |

状态转换规则属于 L2；需求状态和验证状态另行记录。

## 需求与验收测试定义

### @req REQ-29 配置有效性检查

- 需求状态：ACTIVE。
- 功能描述：运行前辨识必要设置的缺失、无效值及相互冲突，不能以错误配置启动有效会话。
- 验收条件 / TC-CFG-01：有效设置获得有效结论；缺失、格式错误、非有限数值、非法运行预算、未知字段及相互冲突的设置明确拒绝，并指明错误类别。
- 错误语义：MISSING_CONFIGURATION 表示必要信息缺失；INVALID_CONFIGURATION 表示内容无效；CONFLICTING_CONFIGURATION 表示相互约束不成立。
- 相关对外状态：UNVALIDATED、VALID、INVALID。

### @req REQ-30 支持能力约束

- 需求状态：ACTIVE。
- 功能描述：配置只能声明当前可用能力；包头与载荷的调制分别可选，不应被固定基线组合覆盖或拒绝。不支持的物理层、业务或反馈模式应被拒绝。
- 验收条件 / TC-CFG-02：逐一加载受支持的包头与载荷调制组合，保留各自选择并形成一致的会话快照；非整数、布尔值及未支持调制明确拒绝。未支持能力及无线反馈请求得到明确拒绝，不被静默替代。
- 错误语义：UNSUPPORTED_CONFIGURATION 表示配置超出当前能力，不能回退后继续冒用原声明。
- 相关对外状态：UNVALIDATED、VALID、INVALID。

### @req REQ-31 会话配置一致

- 需求状态：ACTIVE。
- 功能描述：同一会话的各模块和结果记录关联同一份有效设置，不因外部配置变化形成未声明混用。
- 验收条件 / TC-CFG-03：会话期间外部配置变化不会悄然改变该会话的有效上下文；新会话可明确采用新的有效设置。调整默认传输配置后，默认入口应完成图像完整交付并记录实际配置；显式指定的兼容历史配置仍按自身设置生效。速率配置调整须在相同业务与恢复条件下对照验证，设备实际收发设置符合声明，性能结论同时保留完整性、释放及异常观测范围。
- 错误语义：CONFIGURATION_MISMATCH 表示模块所用设置与会话上下文不一致，不能继续报告有效运行。
- 相关对外状态：VALID、INVALID。

### @req REQ-32 配置可追溯且保留错误

- 需求状态：ACTIVE。
- 功能描述：有效配置和配置错误能够关联实际会话；无效设置不得伪装成已接受设置。
- 验收条件 / TC-CFG-04：实验可识别实际生效配置；拒绝配置可识别原因；记录中不将缺失信息填为已验证设置。
- 错误语义：CONFIGURATION_CONTEXT_UNAVAILABLE 表示有效配置关联无法成立，应标记不可用而非猜测。
- 相关对外状态：UNVALIDATED、VALID、INVALID。

## 需求—测试—实现追溯矩阵

| 需求 | 需求状态 | 验收测试定义 | 可执行测试位置 | 实现位置 | 验证状态 |
| --- | --- | --- | --- | --- | --- |
| REQ-29 | ACTIVE | TC-CFG-01（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [runtime.py](../../configs/runtime.py) | 本次基础与软件回归通过；非法类型、未知字段与冲突设置检查通过 |
| REQ-30 | ACTIVE | TC-CFG-02（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [runtime.py](../../configs/runtime.py) | 本次全部调制组合加载及官方软件图像回环通过；不支持调制和反馈拒绝通过 |
| REQ-31 | ACTIVE | TC-CFG-03（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py)、[test_sessions.py](../../tests/test_sessions.py) | [runtime.py](../../configs/runtime.py)、[业务默认配置](../qpsk_ofdm.yaml)、[设备默认配置](../e310.yaml) | 包长阶段原图软硬件及显式历史配置通过；本轮速率阶段软件回归及默认入口三图设备交付通过；组合采用显式兼容配置；跨包长限制、运行期外部修改场景未覆盖 |
| REQ-32 | ACTIVE | TC-CFG-04（本文件） | [test_image_config_metrics.py](../../tests/test_image_config_metrics.py) | [runtime.py](../../configs/runtime.py) | 本次组合配置记录与拒绝语义回归通过；证据见进度记录 |

验收测试定义覆盖各条需求的正常行为与错误语义。实际实现和测试建立后，用真实文件定位与验证证据回填；尚未执行的场景不得标记通过。废弃需求保留原编号、原因与历史追溯。


本次及历史用户验证见 [进度记录](../../docs/progress_traceability.md)。历史测试不替代当前版本全部回归，单次正常图像成功不表示所有错误分支或长期稳定性已验收。

默认配置调整及已知兼容限制见 [本次验收报告](../../results/default_packet512_20261015_2036/report.md)；默认包长不保证适用于全部受支持调制，配置有效性检查尚未覆盖官方后端的全部调度缓冲组合限制。

速率配置调整的 REQ-31/REQ-32 证据见 [速率验收报告](../../results/sample_rate_optimization_20261015_204820/report.md)：候选对照及默认入口完整交付通过，当前快照与实际设备读回一致，历史配置显式保留；完整连续性、其他射频条件与长期稳定性尚未验收。实现资产：[设备默认配置](../e310.yaml)、[历史设备配置](../e310_1p5msps.yaml)；验收入口：[会话测试](../../tests/test_sessions.py)、报告中的实际设备运行记录。

后续 [更高速率与容量对照](../../results/high_rate_optimization_20261015_205818/report.md) 未取得可重复的进一步收益，默认资产保持本轮开始时内容；筛查、复验、初始化前提失败与当前默认交付分别记录，不以失败耗时计算优化收益。

## 配置职责分级验收补充

已有完整配置及显式覆盖仍按声明生效；分层配置装配成同一不可变快照，缺失、冲突和不支持设置保持明确错误语义。

本轮验证状态：基础与软件回归通过；实际设备同图交替对照通过，故障回滚等异常由受控替身验证，不能外推全部硬件故障和长期稳定性。历史证据独立保留。

框架重构的本轮证据：[验收报告](../../results/framework_refactor_20261015_234808/report.md)、[最终回归](../../results/framework_refactor_20261015_234808/final_tests_v2.log)。历史证据保留，不替代本轮验证。
