# 语义通信开源项目硬件部署筛选

> **目标平台**：原版 Jetson Nano + ANTSDR E310  
> **目标**：图像/视频语义通信，优先真实 SDR / OTA，可接受改造，不限定 GNU Radio 或既有 QPSK–OFDM 框架。  
> **依据**：结合《SemCom代码收集.xlsx》《语义通信模型发展链路与学习路线》及此前对公开仓库/论文的核查整理。  
> **注意**：**论文有硬件实验 ≠ 开源仓库可完整复现硬件系统 ≠ 已验证能在 E310 上运行**。下述难度为移植判断，不是实测结果。

## 1. 优先候选一览

| 项目 | 已报道的硬件/OTA | 公开实现线索 | E310 移植难度* | 推荐用途 |
|---|---|---|---|---|
| **GenSC-6G** | HackRF + GNU Radio 原型 | `GNURadio/`、语义模型 | **中低** | 快速尝试轻量任务型语义通信 |
| **ViT/CNN Semantic Prototype** | NI USRP-2943R OTA | 语义模型、LabVIEW/SDR 接口 | **中高** | **图像 JSCC 真实传输首选候选** |
| **Semantic MIMO-OFDM** | USRP X310 | Python 语义编解码、OFDM、收发端 | **中高** | **长期 PHY/OTA 工程参考** |
| **FVSC** | Jetson Xavier NX + USRP-2974R OTA | `OTA/`、`FVSC_KeyFrame/`、MIMO-OFDM | **高** | 图像关键帧/视频系统研究 |
| **R-ACP** | Jetson Orin NX + Wi-Fi | 感知模型、应用代码 | **高** | 协同感知/任务型研究 |
| **ASCViT** | 论文报告 SDR OTA | **未确认完整官方开源硬件代码** | **高** | 语义重要性与子信道分配参考 |

\* 难度针对**原版 Jetson Nano + ANTSDR E310**；复杂模型如果允许外接 GPU 服务器会更容易验证。

## 2. 推荐重点项目（含仓库）

### A. GenSC-6G：最快尝试移植
- **仓库**：[CQILAB-Official/GenSC-6G](https://github.com/CQILAB-Official/GenSC-6G)
- **可利用部分**：GNU Radio `.grc` 流图、语义模型组件。
- **移植方法**：优先使用 MobileNet-V3/ResNet 等较轻模型；把 HackRF 收发块改为与 E310 匹配的 IIO/libiio 设备接口。
- **风险**：需要进一步实测确认“语义模型 → SDR → 接收端任务结果”是否能依仓库完整串通。
- **适用**：先打通**任务型**语义无线传输，不是首选高清图像重建方案。

### B. ViT/CNN Semantic Prototype：图像 JSCC OTA 候选
- **仓库**：[kmsiapps/Semantic-Communications-with-a-Vision-Transformer](https://github.com/kmsiapps/Semantic-Communications-with-a-Vision-Transformer)
- **已做**：基于 NI USRP-2943R 的图像语义通信原型；模型到复数信道符号的接口较清楚。
- **移植方法**：保留编码器/解码器，使用 E310 重建 IQ 收发、帧同步、导频、频偏补偿等；可不沿用原 LabVIEW 软件。
- **限制**：原始演示以低分辨率图像为主，不能直接等同于高清图片/实时视频能力。
- **适用**：**优先验证“神经网络符号 → E310 OTA → 图像重建”**。

### C. Semantic MIMO-OFDM：长期系统参考
- **仓库**：[kmsiapps/semantic-mimo-ofdm](https://github.com/kmsiapps/semantic-mimo-ofdm)
- **已做**：USRP X310 原型；包含 Python 发射/接收、OFDM、均衡、语义编解码及传统图像基线。
- **移植方法**：将 UHD/USRP 设备调用替换为 E310 的 libiio/IIO 接口，先做 **SISO**，再决定是否使用 2×2 MIMO。
- **限制**：原系统有服务器端 TensorFlow 推理结构；若所有推理必须在原版 Nano 本地完成，需换轻量网络或做模型优化。
- **适用**：以后搭建可替换语义模型的**标准 OTA/PHY 平台**。

### D. FVSC：视频/关键帧的中长期参考
- **仓库**：[JrunDing/FVSC](https://github.com/JrunDing/FVSC)
- **论文**：[IEEE TWC](https://ieeexplore.ieee.org/document/11142601/)
- **已做**：Jetson Xavier NX、USRP-2974R、MIMO-OFDM 的 OTA 原型。
- **重点读**：`FVSC_KeyFrame/`、`Quantization.py`、`physical_mimo_ofdm.py`、`OTA/`。
- **移植建议**：先考虑关键帧而不是整个视频系统；原版模型及可能涉及的服务器端计算对 Nano 偏重。
- **适用**：图像 → 视频扩展、实际部署结构和论文实验方法。

## 3. 不优先部署，但值得参考

| 项目 | 链接 | 当前结论 |
|---|---|---|
| **R-ACP** | [GitHub](https://github.com/fangzr/R-ACP) | Orin NX + Wi-Fi 协同感知；与 E310 不同，迁移量较大 |
| **ASCViT** | [arXiv](https://arxiv.org/abs/2410.17536) | 有 SDR OTA 论文工作；未确认完整官方代码，重点借鉴重要性/子信道设计 |
| **OFDM-guided JSCC** | [GitHub](https://github.com/mingyuyng/OFDM-guided-JSCC) | 适合作为神经 JSCC + OFDM **仿真到硬件的改造候选**，并非现成 OTA 工程 |
| **MDJCM** | [GitHub](https://github.com/zhang-guangyi/Semantic-MDJCM) | 数字调制研究价值高；缺少可直接套用的完整 E310 OTA 收发系统 |
| **JCM** | [GitHub](https://github.com/SJTU-mxtao/Joint-Coding-Modulation-for-Digital-Semantic-Communication) | 适合研究离散星座和联合编码调制，不是最短部署路线 |
| **NTSCC** | [GitHub](https://github.com/wsxtyrdd/NTSCC_JSAC22) | 适合理解图像 latent / JSCC，不优先做首次硬件移植 |
| **GESCO** | [GitHub](https://github.com/ispamm/GESCO) | 生成式模型偏重，暂不适合原版 Nano 的首次部署 |

## 4. Jetson Nano + E310 的主要移植障碍

1. **模型算力**：原版 Nano 计算资源有限；大型 ViT、Diffusion 和复杂视频模型可能无法满足实时性，先用低分辨率、离线推理和轻量模型。
2. **软件环境**：原版 Nano 常用 JetPack 4 系列，现代 PyTorch/TensorFlow 仓库依赖可能不兼容，先核对 CUDA、框架版本与算子支持。
3. **SDR 驱动**：E310 按设备固件及官方接口采用 **libiio/IIO**；USRP/UHD、NI LabVIEW、HackRF 的设备操作不能照搬。
4. **波形接口**：模型的复数 **symbol 不一定是可直接发射的时域 IQ samples**；根据输出类型补充脉冲成形或 OFDM、帧结构、前导/导频、同步、频偏补偿、均衡等。
5. **真实信道**：AWGN 仿真精度不能代表 OTA 效果。应先用同轴线 + 合适衰减链路验证，再做无线 OTA。

## 5. 建议的实际推进顺序

```mermaid
flowchart TD
    A[快速验证: GenSC-6G 轻量任务链路<br/>或 ViT/CNN 图像 JSCC] --> B[确认符号/IQ接口与 E310 稳定收发]
    B --> C[借鉴 Semantic MIMO-OFDM<br/>完善同步、均衡、帧结构及PHY]
    C --> D[参考 FVSC_KeyFrame<br/>从静态图像扩展到视频]
    D --> E[比较 NTSCC / MDJCM / SwinJSCC 等模型<br/>开展真实信道鲁棒性研究]
```

**实施优先级（按目标选）：**
- **只想尽快完成硬件演示**：GenSC-6G 的轻量任务型链路。
- **想尽快做图像重建型语义 OTA**：**ViT/CNN Semantic Prototype**（首选正式评估）。
- **想构建长期可复用的 PHY/OTA 实验平台**：**Semantic MIMO-OFDM**。
- **想最终做视频语义通信**：后续研究 **FVSC_KeyFrame → FVSC**。

**建议第一个落地目标**：用 ViT/CNN Prototype 做 **单张低分辨率图片 → 神经编码符号 → E310 → 神经解码 → 重建图片**。确认可重复后，再提高分辨率、帧率和 PHY 复杂度。

## 6. 最终结论

> **硬件已有验证且最值得首先尝试图像 OTA：ViT/CNN Semantic Prototype。**  
> **最值得作为长期 SDR 通信平台参考：Semantic MIMO-OFDM。**  
> **最快试验轻量任务型语义通信：GenSC-6G。**  
> **视频路线的重要参考：FVSC。**

现有 **GNU Radio + QPSK + OFDM + E310** 保留为 **SDR baseline** 即可；最终架构由所选模型的输出（bits / symbols / waveform IQ）决定，不强制使用旧链路。上述推荐为公开资料基础上的工程可行性判断，**并不等于已在 Jetson Nano + E310 上验证成功**。
