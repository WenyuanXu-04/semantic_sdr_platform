# Semantic SDR Platform

用于图像、音频、视频、文本及数字语义通信实验的可复用 SDR 平台。业务编码、分包和重组由本工程负责，SDR PHY 尽量直接复用官方库。

## 当前状态

当前支持无界面图像传输、官方 OFDM 软件回环及单台 E310 同时发收，实现参考官方源码与示例。首期用户验收后，在用户明确授权的硬件测试和发送优化阶段，已分别保存调制组合实测、耗时排查、软件回归及硬件对照证据。当前发送优化版的默认组合完整传图和资源释放通过；其他组合的硬件覆盖不完整，8PSK 大图仍有恢复失败，部分包长的缓冲兼容、O/U 阶段观测及长期稳定性尚未解决。分版本范围见下方验收证据入口。

当前默认：**BPSK PHY 包头 + QPSK 载荷 + OFDM + ANTSDR E310**；包头与载荷调制可分别通过配置选择，暂不加入 FEC。ACK 采用进程内本地联测反馈，无线反向 ACK 尚未实现。配置由统一配置边界加载和校验。

## 工程目录结构

```text
semantic_sdr_platform/
├── README.md                  工程导览、现状和环境
├── AGENT.md                   用户明确指定的开发规范
├── setup_e310_ethernet.sh      用户执行的本机以太网地址设置脚本
├── runtime_comm.py            有界通信、共享状态保护与信号通知
├── errors.py                  公共错误契约
├── logger/                    全工程唯一诊断日志接口
│   ├── AGENT.md
│   └── docs/
├── applications/              应用入口与传输会话协调
│   ├── image_transfer.py       原命令的薄入口
│   ├── runtime.py              统一执行单元、监督与退出
│   ├── session.py              单图会话编排和资源所有权
│   ├── cli.py                  命令行适配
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
├── configs/                   运行配置与统一校验
│   ├── application.yaml       应用预算、图像路径与日志级别
│   ├── qpsk_ofdm.yaml         PHY 配置
│   ├── link.yaml              封包与恢复设置
│   ├── e310.yaml              硬件配置
│   └── docs/
├── tests/                     自动化契约测试与集成验收
│   └── docs/
├── results/                   本机测试结果和原始证据，Git 默认忽略
└── docs/                      工程架构与进度记录
    ├── ARCHITECTURE.md        第一版历史及当前架构框图
    └── progress_traceability.md  带时间、结果与后续建议的进度记录
```

除根目录原有 docs 外，每个功能目录的 docs 均包含 `readme.md`、`L1-requirements.md` 和 `L2-architecture.md`；文档容器不再递归创建子文档容器。隐藏的版本控制、工具与凭据目录不属于功能模块。

| 目录 | 功能及联动 | 文档入口 |
| --- | --- | --- |
| applications | 协调配置、业务输入输出、会话启动停止及结果汇总 | [说明](applications/docs/readme.md) |
| adapters | 业务对象与传输字节相互转换；后续通过 models 处理语义特征 | [说明](adapters/docs/readme.md) |
| link | 包格式、分片、去重、重组、完整性、反馈与重传；连接 adapters 与 phy | [说明](link/docs/readme.md) |
| phy | 使用官方 OFDM 实现 PDU 与 IQ 相互转换；对接 link 与 hardware | [说明](phy/docs/readme.md) |
| hardware | 管理 E310 IIO 接口、射频配置、初始化及设备收发 | [说明](hardware/docs/readme.md) |
| logger | 提供统一诊断等级、格式、并发输出与关闭 | [说明](logger/docs/readme.md) |
| metrics | 汇总运行事件、配置关联、阶段耗时与有效测量结果 | [说明](metrics/docs/readme.md) |
| models | 预留语义模型能力，通过 adapters 接入业务 | [说明](models/docs/readme.md) |
| configs | 保存运行配置，向应用和各模块提供一致设置 | [说明](configs/docs/readme.md) |
| tests | 模块契约、软件回环和硬件验收的测试与证据 | [说明](tests/docs/readme.md) |
| docs | 保留架构历史、展示当前链路并维护实际进度和证据索引 | [架构](docs/ARCHITECTURE.md)、[进度](docs/progress_traceability.md) |

## 分层与开发入口

开发前阅读 [AGENT.md](AGENT.md)，再读涉及模块的 L1/L2。L1 写功能、验收、错误语义、对外状态及追溯矩阵；L2 写并发、通信、状态转换、重试策略、数据关系与设计理由；L3 只写在代码与代码注释中，不另设文档。

需求使用全工程唯一的 `@req REQ-01` 标签，矩阵关联需求、测试和实现。功能变更遵循文档先行；增删改和 debug 的具体顺序见 AGENT.md。当前需求及其版本化证据已链接到追溯矩阵；本次规范整改只同步文档和归档既有结果，不改变此前源码的验收范围。模型模块继续保持预留草案。

业务层与 PHY 之间以 PDU（元数据、字节数组）连接。官方转换模块将 PDU 转成 Tagged Stream，交给官方 OFDM TX；接收端按相反方向返回 PDU。PHY 构造和连接官方 `digital.ofdm_tx / digital.ofdm_rx`，不复制修改官方 DSP 实现。各模块契约与架构分别见其 docs 中的 L1/L2；原有整体说明见 [架构](docs/ARCHITECTURE.md)。

## 开发环境与历史参考

参考环境为 Jetson 的 `/usr/bin/python3` 与系统 GNU Radio **3.10.1.1**、gr-iio/libiio。GNU Radio 通过系统软件包管理，不通过普通 pip 安装。切换解释器或虚拟环境前应确认能够通过 `from gnuradio import gr, digital, pdu, iio` 导入系统模块。

[进度与交接记录](docs/progress_traceability.md) 保留旧工程验收事实与参考位置，不代表当前平台已经通过测试。运行参数分别见 [应用配置](configs/application.yaml)、[PHY 配置](configs/qpsk_ofdm.yaml)、[链路配置](configs/link.yaml) 和 [硬件配置](configs/e310.yaml)。单一 Python 实现和配置作为后续运行入口，GRC 可用于可视化和调试。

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

测试入口和已获授权执行的验证及其源码身份见 [进度记录](docs/progress_traceability.md)。请使用系统解释器。默认输入是配置中的图片，可用 `--input` 替换；输出和结果分别保存，失败不替换已有接收图像。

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

历史 [setup_e310_ethernet.sh](setup_e310_ethernet.sh) 添加 `192.168.1.100/24`，可能引入整个网段的有线路由。当前 Wi-Fi 地址为 `192.168.1.6/24`，SSH 电脑为 `192.168.1.3`，与 E310 同属该网段；此拓扑下不要直接运行旧脚本，否则 SSH 回包可能走错接口。脚本保留为历史资产，当前采用下方仅针对 E310 的主机路由方式，不修改 Wi-Fi 或默认路由。

在有线口尚无地址及设备主机路由时，由用户在 NVIDIA 本机输入 sudo 密码执行：

```bash
sudo ip link set enP8p1s0 up
sudo ip addr add 192.168.1.100/32 dev enP8p1s0
sudo ip route add 192.168.1.10/32 dev enP8p1s0 src 192.168.1.100
ip route get 192.168.1.3
ip route get 192.168.1.10
```

电脑地址应仍经 `wlP1p1s0`，只有 E310 经 `enP8p1s0`。这是当前拓扑的临时设置，不是可重复执行的初始化脚本；如提示地址或路由已存在，先检查现有设置，不通过清空路由或覆盖默认路由处理。电脑地址变化后应核对实际 SSH 对端。主机路由的目的地址范围见 [ip-route 手册](https://man7.org/linux/man-pages/man8/ip-route.8.html)。

初始化输出 `[INIT +耗时] 阶段`；超时结果保留 `initialization_stage` 与 `initialization_stage_status`。没有 `[READY]` 且 `transfer_seconds` 为空时，图像传输尚未开始，无法生成成功接收文件。

控制域还输出带单调时间的 `[PHASE]` 标记，区分初始化、预热、业务传输、停止和工作控制域结束；没有进入的阶段不补造。诊断驱动输出时需明确缓冲模式，默认日志中 O/U 可能延迟至退出才出现；即使使用无缓冲输出，官方周期轮询也不能提供精确的硬件异常发生时刻或丢样本数量。

先由用户读取设备 IIO 信息，确认服务访问路径（不启动射频收发）：

```bash
ip -4 addr show dev enP8p1s0
ip route get 192.168.1.10
timeout 8s iio_info -u ip:192.168.1.10 -T 2000
```

路由应经由所连接网口，IIO 输出应包含所需设备。单纯以太网连接或地址配置不能代替这项服务检查。若设备信息可读取，再执行前述 E310 图像命令，保留全部初始化日志。初始化超时不通过盲目延长预算处理；当前速率配置见下方说明。


配置读回辅助使用与当前 GNU Radio IIO 相同的 `libiio.so.0` 接口版本，避免在多个库版本并存时混用 C 接口。官方 OFDM 处理数字调制/解调，官方 IIO 块处理 E310 的设备收发，直接 C 接口仅用于最终配置读回。读回辅助会单独显示库加载及连接创建阶段；该修订已通过用户提供的九项接口测试及一次完整 E310 图像收发；其余回归仍按实际覆盖范围记录。

## 选择包头与载荷调制

修改 `configs/qpsk_ofdm.yaml` 的 `phy.bps_header` 与 `phy.bps_payload`，两者分别支持整数 `1`（BPSK）、`2`（QPSK）、`3`（8PSK）。例如 `bps_header: 2`、`bps_payload: 3` 表示 QPSK 包头与 8PSK 载荷。每次启动统一校验并将同一设置传给官方 TX/RX；结果 JSON 的 `configuration.phy` 记录实际选择。不支持的值（例如 `4`，并不表示已支持 16QAM）及字符串、浮点数和布尔值会被明确拒绝。

默认配置标识改为 `official_ofdm_v1`，继续接受历史 `qpsk_ofdm_v1` 标识以兼容已有配置；后者只是历史名称，不再锁定调制。现有 YAML 文件名保留以兼容已有命令。调制切换后需重启会话，不进行运行期自动协商。优化前已有九组合硬件实测，包含失败；优化后尚未完成全部组合的硬件复验。配置允许选择不等于该组合在所有图片和射频条件下稳定通过。

当前 512 字节默认包长针对 QPSK 载荷验收；切换到 BPSK 载荷时，应在 `configs/link.yaml` 显式将 `link.reference_packet_bytes` 设为已验证的 `256`。本机官方版本在 512 字节 BPSK 载荷下出现拼接块缓冲不足，配置校验目前不能提前拒绝这一组合。软件组合回归使用 BPSK 载荷 256 字节、其余载荷 512 字节，不能据此宣称所有调制均支持默认包长；8PSK 长图可靠性仍有单独限制。

仅运行调制组合的软件集成回归（不使用设备）：

```bash
SEMANTIC_SDR_RUN_LOOPBACK_TESTS=1 /usr/bin/python3 -m unittest tests.test_sessions.OfficialLoopbackTests.test_modulation_matrix_image_roundtrip -v
```

## 发送进度与恢复

发送额度覆盖提交后尚未经过软件输出边界的业务包；完成事件被控制域读取后才回收额度。官方 OFDM 的公开 IQ 帧长度标签与提交顺序关联，设备模式读取 IIO Sink 的累计消费样本，软件模式读取限速块的累计输出样本。它们均不表示天线发完或无线 ACK。

分片排队中不重复提交；经过软件输出边界后，结合设备单批缓冲时长估计与配置中的重传等待建立期限。到期缺片优先恢复。空闲包只在业务待处理量不足时补齐到由设备工作批量推导的有界窗口，不再无限提前排队。结果新增 `tx_progress_scope`、提交/完成计数、待处理峰值与提交至软件边界的聚合延迟。`retry_packets` 仍为调度数，不等于空口丢包数。

默认业务包长已从 256 调整为 512 字节，包长调优阶段保留了 BPSK 包头、QPSK 载荷及当时射频、反馈和重传设置。调整前同批原图硬件对照各三次，传输耗时中位数由 1.594 秒降至 1.294 秒（约减少 18.8%）；该数值属于对照样本，不保证任意图片和链路同样提速。更大包的缓冲兼容及 8PSK 长图可靠性尚未解决；连续多图资源复用仍按 REQ-43 延期。

后续速率调优将 [默认设备配置](configs/e310.yaml) 的采样率与射频带宽调整为 3 MS/s、3 MHz，并同比调整设计滤波频带，包长、调制、缓冲样本数及恢复参数保持不变。同批 1.5 MS/s 与 3 MS/s 各六次原图对照均通过，传输中位耗时约 1.224 秒 → 0.912 秒，减少约 25.5%。重传与耗时仍有波动，日志中存在 O/U 提示；这不是全程 IQ 连续性的验收。

如需原速率配置，可显式加上 `--hardware-config configs/e310_1p5msps.yaml`；[回退配置](configs/e310_1p5msps.yaml) 与本轮调整前默认文件一致。具体运行值以配置资产和逐次快照为准，原图结果不代替全部调制、长期运行或其他链路条件验收。

进一步对照 4.5/6 MS/s 和较大设备缓冲后，未得到可重复的进一步收益，因此继续保留 3 MS/s、32768 样本缓冲。缓冲复验各三次，原缓冲传输中位数约 0.839 秒，较大缓冲约 0.917 秒；筛查阶段的表面收益未重现。当前默认入口另一次原图验收约 0.790 秒，只表示该次结果。完整成功、失败及观测限制见 [后续验收报告](results/high_rate_optimization_20261015_205818/report.md)。

## 分版本验收证据

| 阶段 | 已保存的结果与限制 | 入口 |
| --- | --- | --- |
| 调制配置版，发送优化前 | 软件回归 45 项中 44 通过、1 跳过；九组合硬件共 27 次，18 成功、9 次 8PSK 载荷恢复失败 | [软件范围](results/modulation_20261015_regression.json)、[硬件报告](results/e310_modulation_benchmark_20261015_183600/report.md) |
| 优化前耗时排查 | 39 次普通实验、3 次时序观测；复现软件长图缺片和包长兼容问题，诊断不等于修复 | [排查报告](results/e310_timing_diagnosis_20261015_184746/report.md)、[执行范围](results/e310_timing_diagnosis_20261015_184746/verification.json) |
| 发送优化版 | 最终回归 55 项中 54 通过、1 跳过；默认组合另有同批旧/新各三次硬件对照及正式工程复验；未完成全部组合硬件复验 | [验收报告](results/tx_progress_optimization_20261015/report.md)、[源码身份与范围](results/tx_progress_optimization_20261015/summary.json) |
| 本次规范整改 | 原始测速和排查文件复制到工程并逐文件校验；只更新分层文档、进度和追溯，没有重新执行实验 | [进度](docs/progress_traceability.md)、[归档清单](results/compliance_followup_20261015/archive_manifest.json) |
| 默认包长调优 | 默认 QPSK 原图软件回环及三次 E310 验收通过；兼容配置回归 55 项中 54 通过、1 跳过；保留首次 BPSK 包长兼容失败 | [本次报告](results/default_packet512_20261015_2036/report.md)、[结果目录与清理说明](results/README.md) |
| 速率配置调优 | 原图速率对照 15 次和当前默认三种图片 3 次均完整交付；软件回归 54 通过、1 跳过；O/U 和耗时波动仍存在 | [速率报告](results/sample_rate_optimization_20261015_204820/report.md)、[对照汇总](results/sample_rate_optimization_20261015_204820/summary.json) |
| 更高速率与容量复验 | 实际收发 26 次：19 成功、7 恢复耗尽；默认参数保留；新增阶段观测后软件回归 55 通过、1 跳过；网络前提失败另记 | [复验报告](results/high_rate_optimization_20261015_205818/report.md)、[身份核验](results/high_rate_optimization_20261015_205818/verification.json) |

`results/` 按现有 `.gitignore` 排除，上述原始证据属于本机归档；只克隆源码不会自动获得这些文件。进度正文保留关键结论与版本身份，完整实验复现还需保存对应证据目录。

## 框架重构后的开发导航

原命令 `/usr/bin/python3 -m applications.image_transfer --mode loopback|e310` 保留。入口只调用应用启动；运行层集中编排工作进程和等待线程，图像会话调用模块公开能力，PHY 继续复用官方 OFDM。`runtime_comm.py` 是独立通信基础接口，不包含协议或业务编排。主数据链路及帧格式不变。

新默认资产按职责分离，历史完整 PHY YAML 仍可加载。可使用 `--app-config`、`--link-config` 选择对应资产；显式资产优先于历史嵌入设置，已有 `--input`、`--output`、`--uri`、`--timeout` 覆盖各自字段。默认运行值保持重构前设置，新增日志级别按应用资产配置。

项目诊断通过唯一 logger 输出到标准错误，带 UTC 时间、等级、模块及进程/线程信息；父子进程写出共享同步边界。工作进程的原生库标准输出重定向至诊断流，父进程标准输出保留最终 JSON；原生字符不伪装成项目日志或精确连续性计数。结果文件保持独立原子保存。

框图和职责边界见 [当前架构](docs/ARCHITECTURE.md)，模块实现导航见 [applications](applications/docs/readme.md) 与 [configs](configs/docs/readme.md)。现有开发规范优先，本次未修改根或既有模块 AGENT.md；新日志模块配齐同一规范要求的 AGENT、L1/L2 与追溯。连续多图复用仍延期，音视频、无线反馈及 FEC 未加入。

本次重构的源码身份、基线及验收证据见 [重构报告](results/framework_refactor_20261015_234808/report.md)。最终软件回归 66 项中 65 通过、1 跳过，另有旧/新各三次同图 E310 对照全部通过；这不是额外提速结论。
