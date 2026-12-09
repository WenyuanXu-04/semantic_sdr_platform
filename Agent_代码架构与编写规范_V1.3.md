# Agent 代码架构与编写规范（V1.3）

> **适用语言**：C、C++、Python  
> **适用项目**：嵌入式 Linux、硬件控制、多线程后台服务、SDR/音视频及其他模块化应用程序  
> **规范定位**：用于约束 Codex 等 Coding Agent 的代码生成、功能新增、修改与重构行为。  
> **核心原则**：**唯一程序入口、线程集中编排、通信独立封装、业务模块解耦、分级配置、统一日志、统一优雅退出。**
> **V1.1 更新**：新增 `app_request_stop()` / `app_stop()` 明确的退出接口与清理路径，补齐统一优雅退出规范。  
> **V1.2 更新**：将架构思维导图改为**从 `main: app_start()` 开始、统一从左向右展开**的程序架构树，不再使用“Agent 代码架构”作为图的根节点。  
> **V1.3 更新**：将 C/C++ 主入口统一调整为先保存 `app_start()` 的返回值，再显式返回退出码；Python 入口采用等价的分步写法。

---

## 1. 总体设计

系统自上而下划分为六个职责单元：

| 单元 | 典型位置 | 唯一职责 |
|---|---|---|
| 程序入口 | `main.c` / `main.cpp` / `main.py` | 只调用 `app_start()`，不承载业务 |
| 系统运行层 | `runtime.c` / `runtime.cpp` / `runtime.py` | 实现 `app_start()`、`app_request_stop()`、`app_stop()`；定义所有**业务线程入口**；线程管理、跨模块业务编排及优雅退出 |
| 线程通信层 | `runtime_comm.c/.h` / `runtime_comm.py` | 统一封装跨线程消息传递、同步和共享状态的安全访问 |
| 应用级配置 | `app/config/` | 功能启停开关、全局参数、运行模式及整体调度策略 |
| 业务模块 | `modules/<module>/` | 模块初始化、处理、释放和公开业务 API；各自拥有 `config/` |
| 公共日志 | `logger/`（仅一套） | 全局统一的日志初始化、格式、等级和输出接口 |

**核心调用关系**：`main → runtime.app_start() → 业务线程入口 → 各模块公开 API`；结束时由 `app_request_stop()` 发出退出请求，`app_start()` 在运行层调用 `app_stop()` 统一清理，随后返回 `main()`；线程之间通过 `runtime_comm` 通信。`app/config` 决定启用哪些功能；各模块自己的 `config` 决定模块的具体参数；所有层共用唯一的 `logger`。

### 1.1 整体代码框图（Mermaid）

> 在支持 Mermaid 的 Markdown 编辑器中可直接渲染为框图（如 GitHub 或启用 Mermaid 的 VS Code 预览环境）。**实线箭头表示调用或控制，虚线箭头表示配置或日志依赖，双向箭头表示跨线程通信。**

```mermaid
flowchart TD
    MAIN["main.c / main.cpp / main.py<br/>唯一程序入口"] --> START["runtime: app_start()"]

    CFG["app/config/<br/>全局开关 · 运行模式 · 调度参数"] -.-> START
    START --> LOGINIT["初始化公共 logger/"]
    START --> COMMINIT["初始化 runtime_comm"]
    START --> MANAGER["runtime<br/>创建 / 管理 / 停止业务线程"]

    subgraph THREADS["所有业务线程入口函数均定义在 runtime 中"]
        direction LR
        T1["thread_1()<br/>业务流程 A"]
        T2["thread_2()<br/>业务流程 B"]
        T3["thread_3()<br/>业务流程 C"]
    end
    MANAGER --> T1
    MANAGER --> T2
    MANAGER --> T3

    STOPREQ["runtime: app_request_stop()<br/>退出请求 / 线程安全通知"]
    STOP["runtime: app_stop()<br/>停线程 · 清资源 · 关日志"]
    EXIT["app_start() 返回状态<br/>main() 返回，进程结束"]
    MANAGER -. "退出请求或致命错误" .-> STOPREQ
    STOPREQ --> STOP --> EXIT

    subgraph MODULES["modules/：具体业务实现（不定义业务线程入口）"]
        direction LR
        A["module_a/<br/>init / process / deinit<br/>config/"]
        B["module_b/<br/>init / process / deinit<br/>config/"]
        C["module_c/<br/>init / process / deinit<br/>config/"]
    end
    T1 --> A
    T1 --> B
    T2 --> B
    T2 --> C
    T3 --> A
    T3 --> C

    IPC["runtime_comm<br/>队列 · 事件 · 锁 · 共享状态"]
    T1 <--> IPC
    T2 <--> IPC
    T3 <--> IPC

    LOG["logger/<br/>全局唯一日志实现"]
    LOGINIT --> LOG
    T1 -.-> LOG
    T2 -.-> LOG
    T3 -.-> LOG
    A -.-> LOG
    B -.-> LOG
    C -.-> LOG

    classDef entry fill:#e7f0ff,stroke:#306ac3,color:#173f79;
    classDef runtime fill:#ede9fe,stroke:#8055be,color:#452873;
    classDef comm fill:#dff7f3,stroke:#168c7b,color:#07564e;
    classDef module fill:#e8f6ea,stroke:#3f9854,color:#216334;
    classDef support fill:#fff5dc,stroke:#b68728,color:#785419;
    class MAIN entry;
    class START,MANAGER,T1,T2,T3,STOPREQ,STOP runtime;
    class IPC,COMMINIT comm;
    class A,B,C module;
    class CFG,LOG,LOGINIT,EXIT support;
```

**图示说明**：一个线程**可以协调多个模块**（例如 `thread_1` 同时调用 `module_a`、`module_b`）；同一个模块**可以被多个线程使用**，但调用方必须保证线程安全及资源所有权。框图中的 3 条线程仅作示意，不强制项目拥有 3 个线程。

### 1.2 程序架构树（从 `main: app_start()` 向右展开，Mermaid）

> **绘图规则**：以 `main: app_start()` 为最左侧、唯一根节点。`main` **仅调用** `app_start()`；其实现、全部业务线程入口和退出控制函数均位于 `runtime`。使用 Mermaid `flowchart LR`，所有分支从左到右展开。此图描绘**程序代码架构与执行组织**，不是对 Agent 规范条目的分类。

```mermaid
flowchart LR
    MAIN["main: app_start()<br/>唯一程序入口（调用）"]
    MAIN --> RT["runtime<br/>定义 app_start() · 系统运行编排"]

    RT --> THREADS["业务线程入口与生命周期<br/>统一在 runtime 中定义与管理"]
    THREADS --> T1["thread_1()<br/>协调模块 A + B"]
    THREADS --> T2["thread_2()<br/>协调模块 B + C"]
    THREADS --> T3["thread_N()<br/>按实际并发需求创建"]

    RT --> MODS["modules/<br/>仅实现业务 API，不自建业务线程"]
    MODS --> MA["module_a/<br/>init · process · deinit"]
    MODS --> MB["module_b/<br/>init · process · deinit"]
    MODS --> MC["module_c/ · ...<br/>各模块对外提供清晰接口"]
    MA --> MACFG["config/<br/>模块 A 私有参数"]
    MB --> MBCFG["config/<br/>模块 B 私有参数"]
    MC --> MCCFG["config/<br/>各自独立配置"]

    RT --> IPC["runtime_comm<br/>跨线程通信封装"]
    IPC --> IPC1["消息队列 / 缓冲区"]
    IPC --> IPC2["锁 / 事件 / 条件变量"]
    IPC --> IPC3["共享状态保护 / 停止唤醒"]

    RT --> CFG["app/config/<br/>应用级全局配置"]
    CFG --> CFG1["模块功能开关"]
    CFG --> CFG2["整体调度 / 运行模式 / 全局参数"]

    RT --> LOG["logger/<br/>根目录唯一日志实现"]
    LOG --> LOG1["统一日志接口 / 级别 / 输出"]
    LOG --> LOG2["退出时刷新与关闭"]

    RT --> REQ["app_request_stop()<br/>收到退出请求时发出停止通知"]
    REQ --> STOP["app_stop()<br/>停止线程 · 等待退出 · 释放资源"]
    STOP --> RET["app_start() 返回<br/>main() 返回 · 进程结束"]

    classDef entry fill:#dbeafe,stroke:#2563eb,color:#1e3a8a;
    classDef runtime fill:#ede9fe,stroke:#8055be,color:#452873;
    classDef module fill:#e8f6ea,stroke:#3f9854,color:#216334;
    classDef comm fill:#dff7f3,stroke:#168c7b,color:#07564e;
    classDef support fill:#fff5dc,stroke:#b68728,color:#785419;
    class MAIN entry;
    class RT,THREADS,T1,T2,T3,REQ,STOP,RET runtime;
    class MODS,MA,MB,MC,MACFG,MBCFG,MCCFG module;
    class IPC,IPC1,IPC2,IPC3 comm;
    class CFG,CFG1,CFG2,LOG,LOG1,LOG2 support;
```

**阅读方式**：从最左侧 `main: app_start()` 向右阅读。`runtime` 是统一运行与线程编排层；线程可调用多个模块，模块配置归各模块所有。为保证**纯右向树形布局**，线程与模块的“调用关系”在各线程节点中以文字注明，而不添加跨分支连线。退出分支表示**发生退出请求后的路径**，不是 `app_start()` 启动后立即执行。线程数量与模块数量均为示例。

### 1.3 纯文本框图（兼容不支持 Mermaid 的阅读器）

```text
main（仅调用 app_start）
  │
  ▼
runtime：app_start / 线程创建与管理 / 业务编排  ◄──── app/config（功能开关、全局参数）
  │
  ├── thread_1() ──► module_a API ─┐
  │               └► module_b API ─┤
  ├── thread_2() ──► module_b API ─┤──► modules/（模块各有 config/）
  │               └► module_c API ─┤
  └── thread_3() ──► module_a API ─┘
           │
           └── 线程间数据与通知 ◄──► runtime_comm

收到正常退出指令 / SIGINT / SIGTERM / 不可恢复错误
  └── runtime.app_request_stop()（线程安全退出请求）
       └── runtime.app_stop()（停止 / 唤醒 / 等待 / 释放）
            └── app_start() 返回 → main() 返回 → 进程结束

所有层共用：logger/（项目根目录唯一一套）
```

---

## 2. 推荐项目目录

以 C 语言为例，推荐的**基础结构**如下：

```text
project/
├── main.c                         # 唯一程序入口：调用 app_start()
├── runtime.c                      # app_start() / app_request_stop() / app_stop()、业务线程入口及编排
├── runtime.h                      # app_start()、app_request_stop() 等公开声明
├── runtime_comm.c                 # 跨线程通信实现
├── runtime_comm.h                 # 通信接口声明
│
├── app/
│   └── config/
│       └── app_config.yaml        # 全局功能开关、调度与系统参数
│
├── logger/
│   ├── logger.c                   # 公共日志唯一实现
│   └── logger.h                   # 公共日志接口
│
└── modules/
    ├── camera/
    │   ├── camera.c               # 摄像头业务实现
    │   ├── camera.h               # 模块公开 API
    │   └── config/
    │       └── camera_config.yaml # 摄像头自身参数
    ├── encoder/
    │   ├── encoder.c
    │   ├── encoder.h
    │   └── config/
    │       └── encoder_config.yaml
    └── network/
        ├── network.c
        ├── network.h
        └── config/
            └── network_config.yaml
```

- **C++**：使用 `main.cpp`、`runtime.cpp`、`runtime_comm.cpp`、模块 `.cpp`，头文件按项目惯例选 `.h`/`.hpp`；保持同样的职责划分。
- **Python**：使用 `main.py`、`runtime.py`、`runtime_comm.py`，`logger/` 为项目级唯一日志封装，模块内使用 `camera.py` 等；可根据导入需求增加 `__init__.py`。
- `app/config/`、每个模块的 `config/`、根目录 `logger/` **是架构要求**；配置文件可以是 YAML/JSON/TOML/INI，或适用平台的等效配置形式，**不强制 YAML**。
- 编译系统、测试、文档、依赖文件可按需要增加；不得以此改变上述核心职责。

---

## 3. 各文件与目录的强制职责

### 3.1 `main`：唯一程序入口

**必须**：只执行最小的启动转发，调用 `app_start()` 并返回其退出状态。资源清理由 `runtime.app_stop()` 负责，不由 `main` 执行。**禁止**：放入模块初始化、线程创建、业务循环、线程通信或其他业务实现。

**推荐入口写法**：主入口先以 `exit_code` 接收 `app_start()` 的返回值，再将该退出码返回给操作系统。这样既保持入口极简，也保留正常退出与异常退出的状态区别。

**C 示例**：

```c
#include "runtime.h"

int main(void)
{
    int exit_code = app_start();

    return exit_code;
}
```

**C++ 示例**：

```cpp
#include "runtime.hpp"

int main()
{
    int exit_code = app_start();

    return exit_code;
}
```

**Python 示例**：

```python
from runtime import app_start

if __name__ == "__main__":
    exit_code = app_start()
    raise SystemExit(exit_code)
```

### 3.2 `runtime`：统一的线程入口与业务编排中心

`runtime` 是**所有业务线程的组织者**，而不是具体算法的实现文件。

**必须负责：**

1. 定义 `app_start()`，作为业务系统的唯一启动入口和统一运行等待点；函数返回表示已完成规定的清理。
2. 定义项目中全部**业务线程入口函数**；统一创建、启动、停止、等待回收这些线程。
3. 加载/应用全局配置，决定哪些功能启用以及哪些线程需要启动。
4. 安排模块初始化顺序、多个模块的组合调用、运行与退出流程。
5. 调用 `runtime_comm` 的接口进行跨线程消息收发与同步。
6. 统一定义 `app_request_stop()`（发出退出请求）和 `app_stop()`（实际停止、回收、释放）；统一处理启动失败、线程退出、停止通知与资源清理。

**不得负责：**摄像头底层采集、编解码算法、协议解析、设备驱动等具体功能实现；它们必须进入相应模块。

> **退出职责**：`app_request_stop()` 只能请求退出，不能在调用线程里直接执行系统级清理；`app_stop()` 由 `runtime` 中唯一的退出协调路径调用，避免多线程并发销毁资源。

> **关键约束**：**线程 ≠ 模块**。一个业务线程可以调用多个模块；一个模块也不一定对应独立线程。若存在一个模块被多线程复用的场景，需明确模块接口是否可重入、资源是否共享、何处加锁。

### 3.3 `runtime_comm`：统一的线程间通信层

**必须负责：**

- 消息队列、有限容量缓冲区、事件/条件通知等跨线程数据交换机制。
- 互斥锁及共享状态的受控访问接口。
- 通信资源的创建、关闭、清理；等待超时、退出唤醒等语义。
- 为消息规定数据生命周期、所有权、拷贝/引用关系及队列满时的策略。

**通信约束：**

- **跨线程**调用通过 `runtime_comm` 提供的接口交互，不允许未受保护的跨线程共享读写。
- **同一线程**中多个模块之间直接通过函数参数、返回值传递数据，**无需绕行通信层**。
- 业务模块原则上**不直接依赖** `runtime` 或 `runtime_comm`；由 `runtime` 获得消息并将数据传递给模块 API。
- 通信方式按场景选择：数据流优先队列；状态/控制信号可用事件；共享状态通过互斥或合适的原子操作保护。不要为简单项目过度抽象。

### 3.4 `modules/<module>/`：业务能力与私有配置

**每个模块必须：**

1. 在自己的目录中完成业务功能实现，并提供清晰的公开 API。
2. 配有独立 `config/`，只存放/管理该模块自己的业务与硬件参数。
3. 在适用时提供初始化、运行、释放等职责清晰的接口（命名可符合语言惯例）。
4. 通过参数、返回值或显式上下文对象与 `runtime` 交互；不隐式读取其他模块的内部状态。
5. 对可能被多个线程调用的 API 明确其线程安全约束。

**禁止：**在模块内定义或自行创建新的**业务线程入口**，进行系统级线程调度，直接修改其他模块配置，或复制一套日志/通信基础设施。

> 不强制所有模块只有 `init/process/deinit` 三个函数。允许 `capture()`、`encode()`、`send()` 等符合真实业务语义的接口；也不强制不需要资源的模块实现无意义的 `deinit()`。

### 3.5 `app/config/`：全局配置与功能开关

用于管理**系统级**而非模块私有的参数，例如：

- 允许/禁止某个功能模块或业务流程。
- 系统运行模式、全局日志等级、统一退出超时。
- 全局调度策略、线程是否启动等决策所需参数。

**示例 `app/config/app_config.yaml`：**

```yaml
system:
  mode: normal
  log_level: INFO

features:
  camera: true
  encoder: true
  network: false

runtime:
  shutdown_timeout_ms: 3000
```

**注意**：**功能开关不等于线程开关**。如果一个线程同时处理摄像头和编码，关闭 `encoder` 仅代表相关功能流程被跳过或调整；不能机械地停掉整个线程。具体处理策略由 `runtime` 统一决定。

### 3.6 每个 `modules/<module>/config/`：模块独立参数

**示例 `modules/camera/config/camera_config.yaml`：**

```yaml
camera:
  device: /dev/video0
  width: 1920
  height: 1080
  fps: 30
  pixel_format: YUYV
```

规则：

- 模块提供本模块配置的读取、校验和默认值处理能力。
- `runtime` 只决定**是否启用、何时调用**，不直接操作模块配置的具体字段。
- 模块不得直接修改其他模块的配置；跨模块约束由 `runtime` 编排或经过明确的公共接口协调。
- 配置加载时进行必要的类型、范围、路径、依赖项检查。
- 配置路径应有确定的解析方式，不能依赖偶然的当前工作目录；敏感信息不得硬编码或提交到仓库。

### 3.7 `logger/`：根目录全局唯一日志模块

日志系统只有一套；全局初始化由 `runtime` 在启动阶段执行，其他组件通过公共日志 API 使用。

**规范：**

- 统一日志级别（例如 DEBUG / INFO / WARN / ERROR）。
- 统一格式（建议含时间、级别、模块名、线程名或线程 ID）。
- 统一管理输出位置（控制台、文件或平台日志系统）。
- 不允许在各业务模块内复制日志实现；临时打印不得替代正式日志机制。
- 线程并发写日志必须安全；必要时采取异步日志或缓冲方案。

---

## 4. 线程执行流程、优雅退出和模块调用规范

### 4.1 统一生命周期（含正常退出与初始化失败）

```mermaid
flowchart TD
    A["main()"] --> B["runtime.app_start()"]
    B --> C["读取与校验 app/config"]
    C --> D["初始化 logger / runtime_comm"]
    D --> E["根据全局开关准备模块及资源"]
    E --> F["创建 / 启动业务线程"]
    F --> H["线程执行多个模块公开 API"]
    H --> I{"发生退出条件？"}
    I -- "否" --> H
    I -- "是" --> REQ["app_request_stop()<br/>仅发出退出请求"]
    C -. "初始化失败" .-> FAIL["记录失败状态 / 已创建资源清单"]
    D -. "初始化失败" .-> FAIL
    E -. "初始化失败" .-> FAIL
    F -. "部分线程启动失败" .-> FAIL
    FAIL --> STOP["runtime.app_stop()<br/>统一且仅一次执行清理"]
    REQ --> STOP
    STOP --> J["停止接收新工作 / 设置停止标志"]
    J --> K["唤醒等待中的线程；按约定清空或丢弃消息"]
    K --> L["等待所有已启动业务线程退出"]
    L --> M["按依赖关系释放已初始化的模块资源"]
    M --> N["关闭通信资源 / 刷新关闭日志"]
    N --> O["app_start() 返回退出状态"]
    O --> P["main() 返回，进程结束"]
```

**资源归属原则**：每项资源明确且仅有一个初始化/释放责任方；支持**部分初始化失败回滚**，不得释放未初始化资源，也不得重复释放。线程如需使用共享资源，则必须在该线程退出后才能销毁资源。设备若需在线程上下文初始化和释放，应在该线程入口中以受控方式完成，`app_stop()` 负责通知并等待该线程完成清理，而非跨线程直接释放该设备。

### 4.2 系统优雅退出的唯一出口（强制）

**统一定义位置**：`runtime.c` / `runtime.cpp` / `runtime.py`。

| 接口 | 职责 | 调用约束 |
|---|---|---|
| `app_start()` | 完成初始化、启动业务线程、等待结束事件，执行清理后返回退出码 | 唯一由 `main` 调用的系统级入口 |
| `app_request_stop()` | 通过线程安全方式登记停止请求、退出原因，唤醒运行层等待 | 业务线程、控制入口可调用；**不得直接释放全局资源** |
| `app_stop()` | 只在运行层统一执行停止线程、唤醒阻塞、等待回收、释放模块及基础设施 | **只能由统一退出协调路径调用一次**；不允许业务线程直接调用 |

**统一退出顺序**：

1. 收到用户退出、业务完成、不可恢复错误或系统终止通知，调用 `app_request_stop()`；需要报告错误时同时登记故障原因和返回状态。
2. `app_start()` 或其唯一的运行层退出协调者检测退出请求，进入 `app_stop()`。正常退出、运行错误、初始化失败都收敛到同一清理路径。
3. 停止接收新工作，设置全局停止状态，通知业务线程退出；根据业务需求明确**排空队列**或**丢弃待处理消息**的策略。
4. 通过 `runtime_comm` 唤醒阻塞队列、事件等待、条件变量等；不可依赖死循环轮询等待停止。对可能无限期阻塞的 I/O 必须设计可中断、可关闭或带超时的方案。
5. 等待全部**已经启动**的业务线程完成；不允许线程 `join` 自己。超时应记录、上报并遵守项目定义的升级策略；**不得在线程仍使用资源时贸然销毁资源**。
6. 依照依赖关系释放**已经初始化**的业务模块，随后销毁 `runtime_comm`；最后刷新并关闭 `logger`。清理失败也应保存错误状态，避免二次释放。
7. `app_stop()` 返回后，`app_start()` 返回成功或失败退出码；`main()` 返回，由操作系统结束进程。**不得在业务模块或业务线程中直接调用 `exit()` / `os._exit()` 作为正常退出途径。**

**退出事件处理**：

- **Linux SIGINT/SIGTERM**：统一在运行层接入；建议使用 `sigwait` 专用等待路径，或信号处理函数只写入 self-pipe/eventfd 等符合异步信号安全要求的通知，再由正常线程调用 `app_request_stop()`。**不得在异步信号处理函数内调用复杂的 `app_stop()`，也不能假定涉及锁、队列的 `app_request_stop()` 在信号处理函数内是安全的。**
- **Python `KeyboardInterrupt` / 外部停止**：在 `runtime.app_start()` 中统一转化为停止请求，进入 `finally` 或等效的受控清理路径；`main.py` 仍保持只转发调用。
- `SIGKILL`、进程被强制杀死、操作系统崩溃等情况不能保证执行优雅退出，不属于这一机制能够覆盖的范围。

**架构伪代码（C，展示接口分工；不是可直接编译的实现）**：

```c
// main.c：程序唯一入口
int main(void)
{
    int exit_code = app_start();

    return exit_code;
}

// runtime.c：以下省略并发控制、错误记录及资源状态结构
int app_start(void)
{
    int status = runtime_initialize_and_start(); // 可能部分成功

    if (status == 0) {
        status = runtime_wait_for_stop_request();
    }

    // 无论正常结束、运行错误还是初始化失败，均走同一清理路径
    app_stop();
    return status;
}

void app_request_stop(void)
{
    runtime_mark_stop_requested(); // 线程安全地标记停止及原因
    runtime_notify_stop_waiter();  // 唤醒 app_start 的等待
}

void app_stop(void)
{
    // 仅由运行层退出协调路径调用一次
    runtime_stop_accepting_work();
    runtime_request_threads_stop();
    runtime_wakeup_blocked_threads();
    runtime_join_started_threads();
    runtime_deinit_initialized_modules();
    runtime_comm_deinit();
    logger_deinit();
}
```

> 这些函数名是架构语义示例，不代表已实现。Agent 必须根据 C/C++/Python 和目标平台实现可验证的停止通知、错误返回、初始化状态跟踪、超时与安全销毁策略。C/C++ 中是否将 `app_stop()` 作为对外公开 API 取决于实现；**默认仅在 `runtime` 内部可用，防止外部并发清理**。

### 4.3 多模块单线程示意

例如，`camera_pipeline_thread()` 可以完成：

```text
camera_pipeline_thread()  [在 runtime 中定义]
    ├── camera_init(camera_config)
    ├── encoder_init(encoder_config)   # 仅在全局配置开启编码时
    └── while (running):
          ├── frame = camera_capture()
          ├── if encoder_enabled:
          │     payload = encoder_encode(frame)
          └── runtime_comm.send(payload/frame)  # 如需跨线程传递
```

以上是**逻辑伪代码**，并非可以直接复制编译的完整实现。线程退出时还必须处理阻塞解除、错误路径、资源释放和消息所有权等问题。

### 4.4 线程间通信示例

```text
runtime.c
├── camera_thread()
│     ├── camera_capture()       [modules/camera]
│     └── comm_send_frame()      [runtime_comm]
│
└── network_thread()
      ├── comm_recv_frame()      [runtime_comm]
      └── network_send()         [modules/network]
```

这里的 `comm_send_frame()`、`comm_recv_frame()` 应在 `runtime_comm` 定义，业务模块只实现 `camera_capture()`、`network_send()` 等公开能力。队列容量、积压策略、消息释放责任须在接口契约中明确。

---

## 5. 语言适配规则

| 架构职责 | C | C++ | Python |
|---|---|---|---|
| 入口 | `main.c` 中 `int main()` | `main.cpp` 中 `int main()` | `main.py` 的 `if __name__ == "__main__"` |
| 运行层 | `runtime.c/.h` | `runtime.cpp/.hpp` | `runtime.py` |
| 业务线程入口 | `runtime.c` 内线程函数 | `runtime.cpp` 内线程函数/可调用对象 | `runtime.py` 内线程目标函数 |
| 系统退出入口 | `runtime.c` 内 `app_request_stop()` / `app_stop()` | `runtime.cpp` 内等效接口 | `runtime.py` 内等效接口 |
| 线程通信 | `runtime_comm.c/.h` | `runtime_comm.cpp/.hpp` | `runtime_comm.py` |
| 业务模块 | `modules/<name>/*.c/.h` | `modules/<name>/*.cpp/.hpp` | `modules/<name>/*.py` |
| 模块配置 | `modules/<name>/config/` | 同左 | 同左 |
| 全局配置 | `app/config/` | 同左 | 同左 |
| 统一日志 | `logger/` | `logger/` | `logger/` |

- C 项目可使用 POSIX 线程或目标平台线程 API；C++ 项目可使用 `std::thread`、`std::jthread`（取决于标准版本）或平台 API；Python 可使用 `threading`、`queue` 等。
- Python 的线程不应被默认视为适合 CPU 密集型并行计算；如果确需多进程/异步执行，应在 `runtime` 层统一编排，并为跨进程通信另行设计适配接口，而不是让模块私自创建业务执行单元。
- 底层第三方库可能自行维护驱动或内部工作线程，不等于允许业务模块随意新增项目级业务线程；应明确封装并由 `runtime` 管理其生命周期调用。

---

## 6. Agent 必须遵守的强制规则（MUST）

1. **入口极简**：`main` 只调用 `app_start()` 并返回状态，不得堆放初始化、线程或业务逻辑。
2. **唯一运行中心**：`app_start()`、`app_request_stop()`、`app_stop()` 与全部项目级业务线程入口定义在 `runtime`。
3. **线程集中管理**：业务线程的创建、停止、等待与回收由 `runtime` 统一负责。
4. **线程与模块解耦**：不允许为了新增一个模块就机械地新建一个线程；一个线程可以调用多个模块。
5. **模块业务内聚**：算法、硬件访问、协议、编解码等具体业务代码放在相应模块，不得写入 `runtime`。
6. **禁止模块私建业务线程**：`modules/` 中不定义项目级业务线程入口，也不另建一套线程调度框架。
7. **跨线程通信统一封装**：通过 `runtime_comm` 的公开接口完成跨线程通信和同步；禁止无保护共享可变状态。
8. **避免反向依赖**：业务模块不得直接依赖 `runtime` 的内部实现；原则上不直接依赖 `runtime_comm`。
9. **模块配置独立**：每个功能模块必须有 `config/`；仅维护本模块参数。
10. **全局配置独立**：项目必须有 `app/config/`；功能开关、运行模式及全局调度参数在这里管理。
11. **单一日志实现**：根目录仅有一套 `logger/`；所有模块使用公共日志接口。
12. **配置控制业务而非强制对应线程**：`runtime` 应按功能依赖处理开关，不机械地将功能模块与线程一一绑定。
13. **统一退出请求**：业务线程、异常处理和系统终止事件统一通过 `app_request_stop()` 或等效线程安全通道发出退出请求；不在业务线程中直接执行系统级清理。
14. **唯一优雅退出执行者**：`app_stop()` 在 `runtime` 的唯一协调路径中执行一次；线程停止、唤醒、回收与资源释放按依赖顺序完成。
15. **启动失败可回滚**：部分初始化或部分线程启动失败，必须清理已初始化/已创建的资源，不得重复释放或释放未初始化对象。
16. **阻塞与信号安全**：所有阻塞线程有明确唤醒和退出机制；POSIX 信号处理不得调用非异步信号安全的清理或同步接口。
17. **生命周期完整**：线程及模块必须有正确的初始化、停止、阻塞唤醒及资源回收策略。
18. **共享资源明确所有权**：跨线程队列、消息、缓冲区、锁和设备对象需要明确谁创建、谁使用、谁释放。
19. **遵循现有项目**：新增或修改功能必须优先复用既有模块和接口，不得未经要求更改总体架构、重复建框架或大规模无关重构。
20. **变更必须验证**：至少进行与修改范围匹配的编译/运行/测试验证；不能执行时明确说明未验证项。

> 对简单的单线程程序，上述规范仍然成立：`app_start()` 可以不创建任何线程，直接组织业务调用；没有跨线程需求时，`runtime_comm` 可以保留简洁接口或不实例化通信资源。**不得为了“符合框图”而强行引入无用线程。**

---

## 7. Agent 新增功能的标准工作流程

当收到“新增功能 X”的任务时，Agent 按顺序执行：

1. **识别现有结构**：检查 `main`、`runtime`、`runtime_comm`、`app/config`、`logger` 和相关 `modules/`。
2. **确认实现边界**：判断新功能属于哪个模块；优先扩展现有模块，必要时新建 `modules/x/` 与 `modules/x/config/`。
3. **设计公开接口**：在模块公开 API 中新增必要的 `init/process/deinit` 或业务专用接口，不暴露不必要的内部细节。
4. **更新应用配置**：若需要业务开关或全局调度参数，则写入 `app/config`；模块私有参数写入自身 `config/`。
5. **接入 runtime**：在既有业务线程中编排模块调用；只有确实需要独立并发流程时，才在 `runtime` 中新增线程入口。
6. **接入通信**：只有涉及跨线程数据/事件时，才扩展 `runtime_comm`；明确定义消息格式、所有权和超时机制。
7. **使用统一日志**：新增代码复用根目录 `logger/`，不可自行实现日志系统。
8. **检查退出路径**：新线程必须响应 `app_request_stop()` 所触发的停止通知；阻塞操作可被唤醒；新增资源进入 `app_stop()` 的依赖顺序清理，部分初始化失败可安全回滚。
9. **执行检查**：检查循环依赖、模块配置隔离、线程退出路径、竞态条件、资源释放、构建/测试结果，并汇报改动文件及验证情况。

### 7.1 Agent 提交前自检表

- [ ] `main` 是否仍只调用 `app_start()`？
- [ ] 全部业务线程入口是否都在 `runtime`？
- [ ] 是否优先复用了已有线程与业务模块？
- [ ] 具体业务算法是否保留在 `modules/`？
- [ ] 每个新增模块是否包含自己的 `config/`？
- [ ] 功能开关和全局参数是否放在 `app/config/`？
- [ ] 跨线程通信是否统一走 `runtime_comm`，且不存在未保护共享状态？
- [ ] 业务模块是否避免依赖 `runtime` 内部实现？
- [ ] 日志是否全部使用根目录唯一 `logger/`？
- [ ] `app_request_stop()` 是否能统一触发停止，且业务线程不会直接清理全局资源？
- [ ] `app_stop()` 是否由唯一协调路径执行且能唤醒阻塞线程、等待退出？
- [ ] 正常退出、异常退出和部分初始化失败是否统一回收已分配的资源？
- [ ] SIGINT/SIGTERM 等事件是否使用安全的停止通知途径？
- [ ] 是否避免无关重构、重复造轮子、引入无用线程？
- [ ] 是否完成可执行的编译、静态检查或测试，并说明结果？

---

## 8. 一句话架构总结

> **`main` 只负责调用 `app_start()` 并返回；`runtime` 统一定义业务线程、编排多个模块，并通过 `app_request_stop()` / `app_stop()` 闭环管理启动与优雅退出；`runtime_comm` 统一处理跨线程通信；`modules` 只实现功能且各有 `config/`；`app/config/` 统一控制全局开关与调度；根目录 `logger/` 提供唯一日志服务。**

**本规范中的 MUST/禁止约束优先级高于 Agent 的临时实现便利性**。若用户后续针对某个项目明确修改了架构要求，以用户最新确认的项目级要求为准。
