# Semantic SDR Platform

用于图像、音频、视频、文本及数字语义通信实验的可复用 SDR 平台。业务编码、分包和重组由本工程负责，SDR PHY 尽量直接复用官方库。

## 当前状态

当前已建立工程骨架、分层文档、配置草案与开发交接记录，首期无界面图像收发代码和测试代码已编写，支持官方 OFDM 软件回环及单台 E310 同时发收。实现参考 GNU Radio 官方源码与官方示例，没有迁移旧工程业务代码。用户已验证基础测试、官方 OFDM 软件集成测试及实际图片软件回环。修复配置读回库兼容性后，首次 E310 完整图像验收已通过：内容校验一致、正常退出并确认资源释放。当前仍观察到 O/U 连续性提示，重复验收和所有异常分支尚未完成。

当前默认：**BPSK PHY 包头 + QPSK 载荷 + OFDM + ANTSDR E310**；包头与载荷调制可分别通过配置选择，暂不加入 FEC。ACK 采用进程内本地联测反馈，无线反向 ACK 尚未实现。配置由统一配置边界加载和校验。

## 工程目录结构

```text
semantic_sdr_platform/
├── README.md                  工程导览、现状和环境
├── AGENT.md                   用户明确指定的开发规范
├── applications/              应用入口与传输会话协调
│   └── docs/                  本模块 readme、L1、L2
├── adapters/                  业务编解码、量化和序列化
│   └── docs/
├── link/                      业务包、分片、重组、反馈与重传
│   └── docs/
├── phy/                       官方物理层收发与软件回环
│   └── docs/
├── hardware/                  E310 设备生命周期与射频适配
│   └── docs/
├── metrics/                   实验记录、结果与测量
│   └── docs/
├── models/                    后续语义模型接入，当前预留
│   └── docs/
├── configs/                   运行配置草案
│   ├── qpsk_ofdm.yaml         PHY、链路与图像示例配置
│   ├── e310.yaml              硬件配置
│   └── docs/
├── tests/                     后续自动化测试与验收证据
│   └── docs/
└── docs/                      原有工程架构与进度记录
    ├── ARCHITECTURE.md        原有整体架构说明
    └── progress_traceability.md  原交接文档，仅更改文件名
```

除根目录原有 docs 外，每个功能目录的 docs 均包含 `readme.md`、`L1-requirements.md` 和 `L2-architecture.md`；文档容器不再递归创建子文档容器。隐藏的版本控制、工具与凭据目录不属于功能模块。

| 目录 | 功能及联动 | 文档入口 |
| --- | --- | --- |
| applications | 协调配置、业务输入输出、会话启动停止及结果汇总 | [说明](applications/docs/readme.md) |
| adapters | 业务对象与传输字节相互转换；后续通过 models 处理语义特征 | [说明](adapters/docs/readme.md) |
| link | 包格式、分片、去重、重组、完整性、反馈与重传；连接 adapters 与 phy | [说明](link/docs/readme.md) |
| phy | 使用官方 OFDM 实现 PDU 与 IQ 相互转换；对接 link 与 hardware | [说明](phy/docs/readme.md) |
| hardware | 管理 E310 IIO 接口、射频配置、初始化及设备收发 | [说明](hardware/docs/readme.md) |
| metrics | 汇总运行事件、配置关联、阶段耗时与有效测量结果 | [说明](metrics/docs/readme.md) |
| models | 预留语义模型能力，通过 adapters 接入业务 | [说明](models/docs/readme.md) |
| configs | 保存运行配置，向应用和各模块提供一致设置 | [说明](configs/docs/readme.md) |
| tests | 模块契约、软件回环和硬件验收的测试与证据 | [说明](tests/docs/readme.md) |
| docs | 原有工程架构与进度记录，本次只更改进度文档文件名 | [架构](docs/ARCHITECTURE.md)、[进度](docs/progress_traceability.md) |

## 分层与开发入口

开发前阅读 [AGENT.md](AGENT.md)，再读涉及模块的 L1/L2。L1 写功能、验收、错误语义、对外状态及追溯矩阵；L2 写并发、通信、状态转换、重试策略、数据关系与设计理由；L3 只写在代码与代码注释中，不另设文档。

需求使用全工程唯一的 `@req REQ-01` 标签，矩阵关联需求、测试和实现。功能变更遵循文档先行；增删改和 debug 的具体顺序见 AGENT.md。首期实现与可执行测试已链接到追溯矩阵；历史用户测试记录见进度文件，当前修订仍待回归。模型模块继续保持预留草案。

业务层与 PHY 之间以 PDU（元数据、字节数组）连接。官方转换模块将 PDU 转成 Tagged Stream，交给官方 OFDM TX；接收端按相反方向返回 PDU。PHY 构造和连接官方 `digital.ofdm_tx / digital.ofdm_rx`，不复制修改官方 DSP 实现。各模块契约与架构分别见其 docs 中的 L1/L2；原有整体说明见 [架构](docs/ARCHITECTURE.md)。

## 开发环境与历史参考

参考环境为 Jetson 的 `/usr/bin/python3` 与系统 GNU Radio **3.10.1.1**、gr-iio/libiio。GNU Radio 通过系统软件包管理，不通过普通 pip 安装。切换解释器或虚拟环境前应确认能够通过 `from gnuradio import gr, digital, pdu, iio` 导入系统模块。

[进度与交接记录](docs/progress_traceability.md) 保留旧工程验收事实与参考位置，不代表当前平台已经通过测试。运行参数见 [PHY 配置](configs/qpsk_ofdm.yaml) 和 [硬件配置](configs/e310.yaml)。单一 Python 实现和配置作为后续运行入口，GRC 可用于可视化和调试。

## 程序入口与主链路

程序入口：[applications/image_transfer.py](applications/image_transfer.py)。无需打开 GNU Radio Companion，运行时由 Python 连接官方收发块。

| 阶段 | 模块与边界 |
| --- | --- |
| 会话控制 | applications 监督工作进程、取消及初始化/传输/停止预算 |
| 业务输入 | adapters 检查图像可读性，保留原始编码字节 |
| 发送链路 | link 分片并关联独立会话和完整内容身份，形成 PDU |
| 物理发送 | 官方 PDU 转换、OFDM TX，再做数字幅度控制 |
| 信号通路 | 软件模式使用官方信道模型与限速，阻断发射标签；设备模式使用 E310 IIO TX/RX |
| 物理接收 | 官方 OFDM RX 完成物理包校验，再由官方转换返回 PDU |
| 业务接收 | link 去重、重组并校验完整内容；adapters 确认图像可读后原子交付 |
| 反馈与记录 | 本地接收进度用于选择重传；metrics 记录源码身份、配置、结果与资源释放结论 |

接收图像完全来自接收包。输入路径只供发送端使用。空闲包维持等待期间的信号通路，不算图像内容。本地反馈只是同一进程内的联测消息，不能证明两个独立节点具有无线 ACK。

## 用户执行的测试与运行命令

测试由用户执行；已完成的验证及其源码身份见 [进度记录](docs/progress_traceability.md)。请使用系统解释器。默认输入是配置中的图片，可用 `--input` 替换；输出和结果分别保存，失败不替换已有接收图像。

```bash
cd /home/nvidia/semantic_sdr_platform

# 业务、配置、边界、监督控制和硬件接口替身测试；不启用真实 RF
/usr/bin/python3 -m unittest discover -s tests -t . -v

# 官方 OFDM 软件集成测试，包括有效图像、重复会话与损坏 IQ 的丢弃
SEMANTIC_SDR_RUN_LOOPBACK_TESTS=1 /usr/bin/python3 -m unittest tests.test_sessions.OfficialLoopbackTests -v

# 用默认图像执行软件回环
/usr/bin/python3 -m applications.image_transfer --mode loopback --output results/loopback/cat_out.jpg --result results/loopback/results.json

# E310 射频通路准备好后，执行单台设备同时发收
/usr/bin/python3 -m applications.image_transfer --mode e310 --output results/e310/cat_out.jpg --result results/e310/results.json
```

设备地址等设置在 `configs/e310.yaml`，也可用 `--uri` 覆盖地址；`--timeout` 覆盖传输预算。设备模式不插入软件限速块。设备不通、接收失败或超时都会返回失败结论，不会伪造成功吞吐量。

成功验收需同时满足 `state=SUCCEEDED`、`sha256_verified=true`、`resource_release_confirmed=true`，输入与输出内容一致。结果中 `total_seconds` 包含初始化与停止，`transfer_seconds` 统计业务传输阶段。退出码：成功为零，失败为非零，正常取消有独立结果；初始化前的配置错误只输出拒绝原因，不生成伪实验记录。

真实设备自动验收也可单独选择：`SEMANTIC_SDR_RUN_E310_TESTS=1 /usr/bin/python3 -m unittest tests.test_sessions.E310ImageTests -v`。其前提是设备和射频收发路径已准备；默认测试发现会跳过软件集成和真实设备验收。


## E310 初始化诊断

当前连接约定为以太网 `enP8p1s0`、设备地址 `192.168.1.10`、物理端口 TX1 发射/RX1 接收。第一路复通道对应配置中的通道索引零；通道启用列表显式关闭第二路。程序通过系统路由访问设备 URI，不在程序内修改网卡设置。

初始化输出 `[INIT +耗时] 阶段`；超时结果保留 `initialization_stage` 与 `initialization_stage_status`。没有 `[READY]` 且 `transfer_seconds` 为空时，图像传输尚未开始，无法生成成功接收文件。

先由用户读取设备 IIO 信息，确认服务访问路径（不启动射频收发）：

```bash
ip -4 addr show dev enP8p1s0
ip route get 192.168.1.10
timeout 8s iio_info -u ip:192.168.1.10 -T 2000
```

路由应经由所连接网口，IIO 输出应包含所需设备。单纯以太网连接或地址配置不能代替这项服务检查。若设备信息可读取，再执行前述 E310 图像命令，保留全部初始化日志。当前没有修改射频参数或增加初始化超时数值。


配置读回辅助使用与当前 GNU Radio IIO 相同的 `libiio.so.0` 接口版本，避免在多个库版本并存时混用 C 接口。官方 OFDM 处理数字调制/解调，官方 IIO 块处理 E310 的设备收发，直接 C 接口仅用于最终配置读回。读回辅助会单独显示库加载及连接创建阶段；该修订已通过用户提供的九项接口测试及一次完整 E310 图像收发；其余回归仍按实际覆盖范围记录。

## 选择包头与载荷调制

修改 `configs/qpsk_ofdm.yaml` 的 `phy.bps_header` 与 `phy.bps_payload`，两者分别支持整数 `1`（BPSK）、`2`（QPSK）、`3`（8PSK）。例如 `bps_header: 2`、`bps_payload: 3` 表示 QPSK 包头与 8PSK 载荷。每次启动统一校验并将同一设置传给官方 TX/RX；结果 JSON 的 `configuration.phy` 记录实际选择。不支持的值（例如 `4`，并不表示已支持 16QAM）及字符串、浮点数和布尔值会被明确拒绝。

默认配置标识改为 `official_ofdm_v1`，继续接受历史 `qpsk_ofdm_v1` 标识以兼容已有配置；后者只是历史名称，不再锁定调制。现有 YAML 文件名保留以兼容已有命令。调制切换后需重启会话，不进行运行期自动协商。既有 E310 验收只覆盖默认组合，新组合的软件回环证据与硬件验收分别记录。

仅运行调制组合的软件集成回归（不使用设备）：

```bash
SEMANTIC_SDR_RUN_LOOPBACK_TESTS=1 /usr/bin/python3 -m unittest tests.test_sessions.OfficialLoopbackTests.test_modulation_matrix_image_roundtrip -v
```
