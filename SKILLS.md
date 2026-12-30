# Hardware Skills 公共契约

Author: Kawhi.He。核对日期：2026-12-28。

> 2026-12-15：运行策略实现与 VS Code 任务已同步，旧硬件/状态变更授权 CLI 已移除；硬件 fixture 默认连接真机，`--offline` 显式跳过，API 默认 `True` 并兼容显式 `False`。Validate LIN Skills offline：**232 passed in 29.46s，无警告**。本次未执行真机、未部署平台。

> 2026-12-21：按附件改为 SUI-201 调试命令 `>>GetVal`；COM54 实测成功，获得电压/电流/功率/电量四项读数。此前通用 SCPI 指令错误，已移除。详见 [docs/ELECTRICAL_METER_SKILL.md](docs/ELECTRICAL_METER_SKILL.md)。
> 2026-12-21：SUI-201 协议更新后离线 Skills 回归 **254 passed in 28.36s**，无失败。六个测量 API 均已在 COM54 实机调用；观测结果及限制见 [docs/ELECTRICAL_METER_SKILL.md](docs/ELECTRICAL_METER_SKILL.md)。

## 平台生成日志规则（2026-12-15）

- 每个 pytest item 仅生成一份精简主日志，无详细日志文件。
- 主日志自动标记 `【STEP n】`、`【SEND】`、`【RECV】`、`【EXPECT】`、`【RESULT】` 并汇总阶段与失败原因。SEND/RECV 是完整 UDS 请求/重组响应，不是原始 LIN 帧或 ECU 已执行证明。
- UDS 用例复用 `lin.exchange` + `asserts.assert_response` 或 `run_steps`；普通 LIN 帧用例复用 `lin.send_frame` / `lin.read_frame`，再用 `asserts.assert_response` 校验接收数据。前者每条操作前打印 `Step: <意图>`；`run_steps` 已自动输出步骤，不再重复打印。不手写收发记录、不创建日志 handler、不生成第二份日志、不吞异常。
- 日志样式来自框架实现。平台知识库需更新本文、生成指南和日志规范，执行仓库同步同版本实现；只上传文档不能改变旧测试机的日志行为。
- 硬件 fixture 默认连接真机；`--offline` 显式跳过硬件 fixture。执行前仍需人工审核、供电接线确认及单设备串行，不以 API 默认值代替风险审核。

本文面向**看不到驱动源码**的 AI 用例生成系统；仅凭本文即可选择公开接口、理解结果与失败，并遵守硬件边界。实现依据是当前 [qa_skills/lin.py](qa_skills/lin.py)、[qa_skills/diagnostic.py](qa_skills/diagnostic.py)、[qa_skills/steps.py](qa_skills/steps.py)、[qa_skills/asserts.py](qa_skills/asserts.py)、[qa_skills/electrical_meter.py](qa_skills/electrical_meter.py)、[qa_skills/errors.py](qa_skills/errors.py) 和 [qa_skills/__init__.py](qa_skills/__init__.py)，不是历史规划中的能力清单。生成规则见 [docs/SKILL_GENERATOR_GUIDE.md](docs/SKILL_GENERATOR_GUIDE.md)。

## 1. 范围、导入与安全边界

推荐统一导入：

```python
from qa_skills import QaSkillError, asserts, lin, run_steps
```

通用诊断公开 `lin.exchange`、`asserts.assert_response`、`qa_skills.run_steps`（上述导入后写作 `run_steps`）；普通 LIN 单帧公开 `lin.send_frame` / `lin.read_frame`；历史业务 API `lin.read_sn`、`lin.read_hardware_version`、`lin.read_software_version`、`lin.enter_customer_mode`、`lin.enter_fct_mode`、`asserts.assert_equal` 继续兼容。包根重导出同名函数，不增加设备能力。`LinReading` 和 `QaSkillError` 是公共数据类型与错误类型。

- 通用 `exchange`/`run_steps` 保留 `allow_state_change: bool` 兼容，默认 `True`，允许任意符合格式契约的 SID；显式 `False` 时限制非 `0x22` 请求，用于只读限制，**不是审批或权限系统**。默认允许不证明请求无风险或已获批准；写入及模式变更仍须人工审核。历史 mode API 不受该参数控制，不因此改变旧签名或旧行为。
- 可通过公开 `lin.exchange` 传任意符合本契约的 UDS 请求，包括经审核的写 SN 和负响应字节匹配；不再因请求是写入/NRC 就一刀切 `UNSUPPORTED`。没有独立高层 `write_sn` API，也没有自动解释 NRC 或判断业务拒绝原因的功能。
- 支持通过 `lin.send_frame` / `lin.read_frame` 发送或读取单个普通 LIN 数据帧，以及 `lin.keep_active` 按已审核序列后台重复发送普通帧；这是受约束的 Skill 接口，不等同于可自行构造 PID、校验和或 LIN break 的 raw-frame 注入，也不实现通用多帧业务调度/刷机编排。仍不支持自动电源、CAN 或任意串口协议。独立例外是本契约第 5 节的 Electrical Meter Skill：只支持其列出的只读电流/电压查询，不得借此进行任意串口I/O。
- 不允许生成系统直接导入驱动、手工构造 LIN wire frame/PID/校验和、调用 `lin_bus.device`、自行打开/关闭会话，或直接调用 `lin_bus` 的通信方法。普通应用 payload 可按已审核步骤传给 `lin.send_frame`。
- 真机由人工供电并确认 LIN 接线。没有自动上电、断电、重启或掉电恢复功能。
- 超时/失败不得触发重启、刷机、自动重复运行 pytest 或无限真机重试。先保留错误、停止当前流程并交人工处理。

## 2. fixture、配置与运行约束

### 2.1 现有 fixture 的职责

由 [conftest.py](conftest.py) 提供，不由生成用例重新实现：

| 名称 | 作用域 | 可依赖的行为 |
|---|---|---|
| `lab_config` | session | 以 UTF-8 读取 `--lab-config` 指定 JSON；默认 [config.json](config.json)；返回解析结果 |
| `platform_version` | session | 返回 `(version, source)` 两个字符串；仅读取平台/本地版本参数，不连接硬件；见第 2.3 节 |
| `device_session` | session | 默认创建并连接真机 UTA0504/DeviceSession；`--offline` 时跳过硬件 fixture，会话结束关闭；不是电源控制 |
| `lin_bus` | function | 返回框架管理的同一个 DeviceSession；用例前清 LIN 接收队列，用例后仅在会话 healthy 时清队列；**不切模式** |
| `lin_activation` | function | 循环执行 Kick LDF 的 `FM_Normal_LHZCU_LIN8` 调度；将 `KickSnsrDetnEnb_l` 置 ON，预热10秒后在测试期间继续运行；由旧 FCT/LIN 或 Kick 协议目录自动夹具及生成 LIN 用例请求 |

生成用例通常只声明 `lin_bus, lab_config` 参数。不要因 `lin_bus: object` 注解就传入任意对象：真机必须使用此 fixture。清队列失败可使会话 unhealthy，后续操作会拒绝使用；fixture 不会自动重连。配置加载、设备创建、连接、队列清理、关闭等 fixture 错误在 Skill 调用范围之外，**不保证转换成 `QaSkillError`**。

硬件 fixture 默认连接真机，`--offline` 显式跳过硬件 fixture，不将业务用例改为 fake 执行。纯 `unit_tests` 使用 fake/mock，无需该开关也不访问真机。领科协议目录内的用例由目录级 autouse fixture 自动依赖 `lin_activation`；根 `tests/` 下带 `fct` 与 `lin` 标记的旧用例也由 [tests/conftest.py](tests/conftest.py) 自动启用；其他生成 LIN 用例须在测试参数中声明该 fixture。激活严格执行 `framework/kick_lin_activation.py` 中的 LDF `FM_Normal_LHZCU_LIN8` 六个调度槽，槽间隔10ms（整轮约60ms），不再要求实验室本地配置激活帧。`KickSnsrDetnEnb_l` 在 frame ID `0x13` 的 bit 5 置 ON，对应 payload `20 00 00 00 00 00 00 11`，使用增强校验；完整帧表见下方。fixture 启动后先运行10秒预热，测试期间持续循环，结束后停止。通用模板及独立写 SN 示例不读取授权 CLI、不传 `allow_state_change`，使用 API 默认 `True`；需要只读限制的 Python 调用可显式传 `False`。JSON 不允许 `allow_state_change` 字段，schema 不变，也不承担运行策略；`allowed_apis` 或审批文字不能代替人工风险审核。单设备禁止 pytest-xdist 并行（`-n`、`--numprocesses`、worker 等）；当前 pytest 配置钩子主动拒绝并行 worker。不得通过另一进程同时占用设备。

**Kick LIN UDS 专用通信配置：**所有 Kick 诊断请求的 NAD 必须显式使用 `0x7F`（JSON 数值为 `127`），包括 `lin.exchange`、`run_steps` 与旧业务诊断 API；不得依赖通用 API 的 NAD 默认值 `111`。诊断请求 PID 固定为 `0x3C`、响应 PID 固定为 `0x3D`，由标准诊断实现管理；它们不是 UDS payload，不要添加到 `request` / `request_hex`，也不要给普通 LIN 帧 API 使用。此专用规则不改变其他项目的通用 NAD 默认值。生成或复制 Kick UDS 用例时，必须显式传 `nad=0x7F`；Kick 普通 LIN 帧用例不使用 UDS NAD。

无参数 `pytest` 会收集业务硬件测试，应始终指定目标文件或 `unit_tests` 目录；不要把整个业务目录当作安全默认执行目标。设备未连接、无响应或连接失败不是正常离线跳过，须按实际 setup/通信错误处理。

### 2.2 实验室配置

当前 [config.json](config.json) 的 LIN 相关字段：

| 字段 | 当前值 | 含义与单位 |
|---|---|---|
| `device_index` | `0` | SDK 枚举设备索引，不是稳定设备序列号 |
| `dll_dir` | `null` | DLL 路径配置字段；为 null 时使用驱动默认路径查找，不是输入需求文件路径 |
| `lin_channel` | `0` | LIN 通道，**0-based** |
| `lin_bitrate` | `19200` | LIN 速率，**bit/s**，不是 kbit/s |

领科激活调度固定来自用户提供的 LDF 与界面确认：

| 顺序 | 操作 | Frame ID | Payload / 校验 |
|---:|---|---:|---|
| 1 | 主机发送 | `0x13` | `20 00 00 00 00 00 00 11`，增强校验；其中 `KickSnsrDetnEnb_l=ON` |
| 2 | 主机调度接收 | `0x15` | 接收帧，无主机 payload |
| 3 | 主机调度接收 | `0x14` | 接收帧，无主机 payload |
| 4 | 主机发送 | `0x16` | `00 00 FF FF 00 00 00 00`，增强校验 |
| 5 | 主机调度接收 | `0x17` | 接收帧，无主机 payload |
| 6 | 主机发送 | `0x18` | `FF FF 00 00 00 00 00 00`，增强校验 |

依据 LDF `FM_Normal_LHZCU_LIN8`，每个调度槽延时10ms，六槽连续循环；设备工具负责 PID 与增强校验。此序列实现于 [framework/kick_lin_activation.py](framework/kick_lin_activation.py)，不得从旧诊断请求或本地配置覆盖。

`diagnostic_timeout_ms`、旧用例小节中的 `timeout_ms` 等旧字段不会自动控制 Skill。五个历史 LIN API 和通用 API 均不自行读取 `lab_config`，用例必须显式取值并传入 `timeout_s`（单位秒）。不要把毫秒数直接传为秒，也不要假定旧 `max_attempts` 会改变 Skill 行为；通用 `exchange` 不自动重发请求。平台测试版本通过 `platform_version` fixture 获取，不是已批准的 ECU 版本预期。

以下仅为可选 `skills_readonly` 小节的**文档示例**，不是要求修改 [config.json](config.json)，也不是完整实验室配置：

```json
{
  "skills_readonly": {
    "nad": 111,
    "timeout_s": 3.0
  }
}
```

可再提供可选字符串 `expected_sn_hex`，必须由获批准的目标设备 SN 形成，`bytes.fromhex` 解析后**恰好 23 bytes**；连续十六进制或按字节空白分隔均可。不提供或提供 null 时，当前模板不做批准 SN 精确值比较。不可拿示例值或本次读数冒充批准预期。此小节整体不提供时，模板使用 `nad=111`、`timeout_s=3.0`。

[templates/lin_readonly_input.example.json](templates/lin_readonly_input.example.json) 是**平台需求输入**，不是 `--lab-config` 的实验室配置；其中顶层 `nad` 不会自动进入模板的 `skills_readonly`。两者映射须由生成系统显式完成，详见生成指南。本文不修改任何配置。

### 2.3 平台测试版本（不是 ECU 固件版本）

`platform_version` fixture 使用 [framework/runtime_params.py](framework/runtime_params.py)，返回 `(version, source)`；`version` 是去除首尾空白的字符串，缺失时为空，由用例按需求断言失败。读取优先级为：

1. 非空环境变量 `QA_VERSION`。
2. `QA_PARAMS_FILE` 指定的 UTF-8（允许 BOM）JSON 文件中的 `params.version`。
3. 环境变量 `QA_PARAMS` 的 JSON 对象中的顶层 `version`。
4. 仅没有非空 `QA_RUN_ID` 的本地运行，读取 `--lab-config` 指定配置的**顶层** `test_version`。

有 `QA_RUN_ID` 而当前任务渠道没有版本时返回空版本，禁止用旧本地配置兜底。明确提供但不可读取、JSON 格式错误或版本类型不符会抛 `OSError`/`ValueError`，不静默忽略。没有 `skills_readonly.test_version` 读取能力。

无硬件示例见 [tests/test_platform_version.py](tests/test_platform_version.py)。这类用例不声明 `lin_bus`，不需要 hardware/lin markers 或 `--offline`。该 fixture 不读取 ECU；参数非空也不证明平台所选版本正确或与 ECU 一致。设备精确版本校验仍需批准的完整字节预期、来源及明确的编码/映射规则，不能直接比较平台字符串与 `LinReading.data`。

## 3. 数据结构、错误与时间语义

### 3.1 `LinReading`

`LinReading` 是 `@dataclass(frozen=True)`，四个字段均无默认值。返回对象不可原地修改：

| 字段 | 类型 | 含义 |
|---|---|---|
| `did` | `int` | 读取的数据标识符，不是要求调用者处理字节序 |
| `data` | `bytes` | 完整、未改写的值字节，不含响应服务与 DID，不含 LIN 分帧头和尾部填充 |
| `payload` | `bytes` | 重组后的完整 UDS 响应，含响应服务、DID 和 `data`；不是原始 LIN 帧集合 |
| `text` | `Optional[str]` | 从 `data` **第一个字节起**连续可打印 ASCII（0x20～0x7E）形成的展示文本；遇首个不可打印字节立即停止 |

| 读取函数 | `did` | `len(data)` | `len(payload)` |
|---|---|---|---|
| `read_sn` | `0xF100` | 23 bytes | 26 bytes |
| `read_hardware_version` | `0xF193` | 3 bytes | 6 bytes |
| `read_software_version` | `0xF195` | 64 bytes | 67 bytes |

`text` 不是对全部二进制的解码，不跳过开头不可打印字节再寻找后面的文字。若数据没有可打印 ASCII **前缀**，`text is None`，**不是读取失败**。不同二进制可能具有相同 `text`；完整相等断言用 `data`，展示完整数据可用 `data.hex(" ")`。没有自动去空格、删零或规范化版本号的保证。

### 3.2 `QaSkillError`

签名：`QaSkillError(device: str, action: str, reason: str) -> None`（构造器）；继承 `RuntimeError`。

实例属性 `device`、`action`、`reason` 的公共契约均为字符串；构造器按传入值保存，没有额外运行时类型转换/校验。字符串格式固定为：

```text
device=<device>; action=<action>; reason=<reason>
```

- 历史业务 LIN 错误的设备显示名形如 `UTA0504[index=0,LIN=0]`，属性取不到时可显示 `?`；通用路径使用 `UTA0504/LIN`，`action` 为 `exchange`、`validate_steps` 或 `run_steps`。
- 参数无效、会话不可用、未收到完整匹配响应、响应格式或长度错误、模式确认错误等以 `QaSkillError` 报告；不以 `False`、空 bytes 或 `None` 充当 LIN 失败哨兵。
- 捕获到底层异常再包装时使用 `raise ... from exc`，保留 `__cause__` 异常链；传输包装的原因通常有 `elapsed_s` 和 `timeout_s`。历史业务传输层的某些收发错误会转为“无完整响应”，需结合日志；通用 `exchange` 对SDK读取0字节仅继续轮询RX，其他SDK异常立即失败，不自动重发，原因另含 `request_may_have_been_sent`，不能据失败推断 ECU 未执行。
- 直接检测出的响应长度/内容不符、模式响应不符、普通相等断言失败是直接构造的错误，不保证有 `__cause__`；不能宣称每个错误都有底层异常链。
- `assert_equal` 使用 `device="assertion"`、`action="assert_equal"`；普通不相等原因含 `label`、预期/实测的 `repr`、UTC ISO 时间。相等比较本身抛异常时，原因记录比较异常并保留链。
- `assert_response` 参数错误以 `action="assert_response"` 包装；普通匹配失败经 `assert_equal` 抛出，label 中包含 UDS expected/actual、mode、mask 和 length。`run_steps` 再包装失败时保留步骤名和异常链；不要假定所有断言错误的 action 都是 `assert_response`。
- fixture 失败不在统一异常范围内。Python 导入错误、错误调用签名等也不能误写为被 Skill 全局拦截。

### 3.3 五个历史业务 LIN 操作的协作式阻塞预算

本节**仅适用于** `read_sn`、`read_hardware_version`、`read_software_version`、`enter_customer_mode`、`enter_fct_mode`，不适用于新通用接口。五个业务 API 均同步阻塞。`timeout_s` 是一次底层交换内**共享两轮的协作式预算**，不是每轮各给同样时长；最多 **2 次尝试**，每轮响应窗口最多 **1.2 s**，并受剩余总预算限制。第二次尝试前沿用队列清理；预算不足可少于两次，足够大也不会增加次数或将单轮响应窗口扩到 1.2 s 以上。

原生 DLL 调用不可被 Python 参数强制抢占，清队列、调度及日志等也有耗时。返回 Python 后会检查共享预算，已过共享预算的响应不接受，但**不能保证函数在 `timeout_s` 内严格返回**，也不能简单承诺最多 2.4 s 墙钟时间。默认 3.0 s 不表示必等满 3.0 s。此预算不涵盖整个 fixture 生命周期或多次 API 组成的用例；两次读取各自有一个预算。

禁止用后台线程“伪超时”后继续占用设备，禁止超时后重启或循环真机重试。失败应直接终止当前用例；清理只按获批准的计划尝试，不能承诺成功恢复。

### 3.4 通用诊断的独立预算与响应语义

`lin.exchange` 默认 `nad=111`、`timeout_s=3.0`；每次调用只有一次请求发送流程，**无自动请求重发**。协作式预算包含参数/健康检查、drain、TX、RX 及期间调度；DLL 调用不可抢占，返回 Python 后检查预算，不保证严格在 3 s 内返回。这里没有旧业务 API 的“两次尝试/每轮 1.2 s”规则。

返回首个完整 UDS `bytes`（包括原样负响应），不是 `LinReading`；不会核对响应 SID/DID 是否与请求匹配，业务匹配由断言负责。NRC `0x78` 默认直接返回；调用方可显式启用 `wait_for_final_response=True`，让同一次 exchange 在原总预算内继续轮询响应帧，直到非 `0x78` 最终响应或超时，期间**不重发原请求**。SDK读取返回0字节仅继续轮询RX（不重发请求），其他SDK异常、预算耗尽或帧格式错误即失败；状态可能已改变，不能自动重发。`run_steps` 为每条 exchange 各给独立预算，不是整组步骤共享 3 s，也不涵盖 fixture 生命周期。

## 4. 公共 API 逐项契约

第 4.1～4.6 节保留历史业务 API；第 4.7～4.9 节是新的通用诊断、匹配及数据驱动接口。以下五个历史 LIN 签名用十进制默认值 `111` 展示，源码使用的 `0x6F` 与之完全相等。`*` 表示后续参数只能按关键字传入。通信参数验证不接受布尔值冒充整数/数字。

### 4.1 `lin.read_sn(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> LinReading`

#### 参数表

| 参数 | 类型 | 默认值 | 约束 |
|---|---|---|---|
| `lin_bus` | `object` | 无，必填 | 框架 `lin_bus` fixture；已连接且 healthy |
| `nad` | `int` | `111` | 0～255 的整数，拒绝 bool、字符串 |
| `timeout_s` | `float` | `3.0` | 秒；运行时接受有限正 int/float，拒绝 bool、NaN、无穷、0、负数 |

#### 返回

成功返回 `LinReading`，`did=0xF100`，`data` 为完整 23 bytes，`payload` 为 26 bytes，`text` 为可选 ASCII 前缀。失败抛 `QaSkillError`。

#### 行为

验证参数及会话状态，复用现有 SN 读取与响应重组，验证肯定响应标识及精确长度；打印读取摘要。不切模式，不写 SN，不控制电源。当前模式须由已知前置条件保证可读。

#### 阻塞

同步阻塞；一次调用适用第 3.3 节共享两轮预算：每轮响应窗口至多 1.2 s、最多 2 次尝试，非硬实时，不保证严格截止。

#### 示例

在已取得 fixture 的用例内：

```python
reading = lin.read_sn(lin_bus, nad=111, timeout_s=3.0)
asserts.assert_equal(reading.did, 0xF100, label="SN DID")
asserts.assert_equal(len(reading.data), 23, label="SN byte count")
print(reading.data.hex(" "))
```

#### 已知坑

23 是字节数，不是字符数。`text=None` 不失败；不可只比 `text`。两次 `data` 相等只证明读取稳定，未提供批准的 SN 时不证明制造 SN 正确。不能读取失败后偷偷进入客户/FCT 模式再试。

### 4.2 `lin.read_hardware_version(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> LinReading`

#### 参数表

| 参数 | 类型 | 默认值 | 约束 |
|---|---|---|---|
| `lin_bus` | `object` | 无，必填 | 框架 `lin_bus` fixture；已连接且 healthy；用例显式进入 FCT |
| `nad` | `int` | `111` | 0～255 的整数，不含 bool |
| `timeout_s` | `float` | `3.0` | 秒；有限正 int/float，不含 bool |

#### 返回

成功返回 `LinReading`，`did=0xF193`，`data` 精确 3 bytes，`payload` 为 6 bytes；`text` 可为 None。失败抛 `QaSkillError`。

#### 行为

仅执行硬件版本读取，校验肯定响应及完整 3 字节；**不会代替用例进入 FCT**。调用者必须把 `enter_fct_mode` 写为显式准备步骤，经过模式变更安全审核。若已知业务要求最终处于客户模式，应在 `finally` 显式调用 `enter_customer_mode`。

#### 阻塞

读取本身同步阻塞，适用第 3.3 节共享两轮预算，非硬实时。准备和清理的 mode 调用各自另有预算，整个流程不是一个 3 s 截止任务。

#### 示例

仅适用于**已审核允许进 FCT，且明确要求结束后进入客户模式**的需求；不是所选只读 SN demo：

```python
try:
    lin.enter_fct_mode(lin_bus, nad=111, timeout_s=3.0)
    reading = lin.read_hardware_version(lin_bus, nad=111, timeout_s=3.0)
    asserts.assert_equal(len(reading.data), 3, label="Hardware version byte count")
finally:
    lin.enter_customer_mode(lin_bus, nad=111, timeout_s=3.0)
```

#### 已知坑

上例是进入**需求指定的客户模式**，不是“恢复未知原模式”；没有查询原模式/自动恢复 API。`finally` 清理仍可能失败，Python 中清理异常可能成为主要抛出异常，须保留完整异常上下文且不得吞掉失败。缺审核或清理目标不明时停止生成状态变更用例。只验长度不证明版本值符合产品要求；不得编造 `H04` 等预期。

### 4.3 `lin.read_software_version(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> LinReading`

#### 参数表

| 参数 | 类型 | 默认值 | 约束 |
|---|---|---|---|
| `lin_bus` | `object` | 无，必填 | 框架 `lin_bus` fixture；已连接且 healthy |
| `nad` | `int` | `111` | 0～255 的整数，不含 bool |
| `timeout_s` | `float` | `3.0` | 秒；有限正 int/float，不含 bool |

#### 返回

成功返回 `LinReading`，`did=0xF195`，`data` 精确 64 bytes，`payload` 为 67 bytes；`text` 为展示前缀或 None。失败抛 `QaSkillError`。

#### 行为

沿用现有 003 的项目专用发送格式及公共响应重组路径，验证响应标识与完整 64 字节；不切模式，不把整个字段强制转字符串。调用者不需要也不应重建其发送格式。

#### 阻塞

同步阻塞，适用第 3.3 节共享两轮预算：单轮响应窗口至多 1.2 s，最多 2 次尝试，DLL 不可抢占；不是严格截止。

#### 示例

```python
reading = lin.read_software_version(lin_bus, nad=111, timeout_s=3.0)
asserts.assert_equal(len(reading.data), 64, label="Software version byte count")
print(reading.text)
print(reading.data.hex(" "))
```

#### 已知坑

字段可含二进制尾部，不能完整 UTF-8/ASCII 解码或以相同 `text` 证明全部字节一致。没有预设的 ECU 版本预期；平台 `test_version` 不是该字段的自动预期。不可改用其他底层 UDS 路径并声称等价；精确值校验需要外部批准的完整二进制预期。

### 4.4 `lin.enter_customer_mode(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> None`

#### 参数表

| 参数 | 类型 | 默认值 | 约束 |
|---|---|---|---|
| `lin_bus` | `object` | 无，必填 | 框架 `lin_bus` fixture；已连接且 healthy |
| `nad` | `int` | `111` | 0～255 的整数，不含 bool |
| `timeout_s` | `float` | `3.0` | 秒；有限正 int/float，不含 bool |

#### 返回

模式响应精确匹配时返回 `None`；失败抛 `QaSkillError`。`None` 是成功返回值，不是失败。

#### 行为

显式发送当前已有的客户模式进入动作，验证精确肯定响应。改变 ECU 模式；不写 SN、不供电、不保证其他状态复位。必须有审核批准及明确目标模式要求。

#### 阻塞

同步阻塞，适用第 3.3 节共享两轮预算，每轮响应窗口至多 1.2 s，最多 2 次尝试；不是硬实时，超时不自动重启。

#### 示例

仅在需求与安全审核明确允许后，在 fixture 用例中调用：

```python
lin.enter_customer_mode(lin_bus, nad=111, timeout_s=3.0)
```

#### 已知坑

不是无副作用“准备 fixture”，不能隐藏在只读 demo 或读失败兜底中。不能用 `if not lin.enter_customer_mode(...)` 判断失败，因为成功也返回 None。失去确认不证明 ECU 没有切换；无查询原模式 API，不得声称恢复原状态。

### 4.5 `lin.enter_fct_mode(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> None`

#### 参数表

| 参数 | 类型 | 默认值 | 约束 |
|---|---|---|---|
| `lin_bus` | `object` | 无，必填 | 框架 `lin_bus` fixture；已连接且 healthy |
| `nad` | `int` | `111` | 0～255 的整数，不含 bool |
| `timeout_s` | `float` | `3.0` | 秒；有限正 int/float，不含 bool |

#### 返回

成功返回 `None`；失败抛 `QaSkillError`。没有模式值返回，也不返回 bool。

#### 行为

复用已有有效 FCT 进入动作并验证精确肯定响应，不写 SN。不提供自选入口参数、错误密钥或负响应测试。硬件版本场景由用例显式调用，不由读函数或 fixture 代办。

#### 阻塞

同步阻塞，适用第 3.3 节共享两轮预算，每轮响应窗口至多 1.2 s、最多 2 次尝试；DLL 不可抢占，无严格截止保证。

#### 示例

仅在 FCT 状态变更已获批准并有明确后置状态计划后调用；需要回客户模式的完整片段见第 4.2 节：

```python
lin.enter_fct_mode(lin_bus, nad=111, timeout_s=3.0)
```

#### 已知坑

不是只读 API；没有自动退出，也不识别之前模式。超时不保证模式未改变；不得循环调用直到成功。不能把它扩展为任意诊断会话接口，更不能借此写 SN 或刷机。

### 4.6 `asserts.assert_equal(actual: object, expected: object, *, label: str = "value") -> None`

#### 参数表

| 参数 | 类型 | 默认值 | 约束 |
|---|---|---|---|
| `actual` | `object` | 无，必填 | 实测值；推荐 bytes/int/str 等能产生单一相等判断的普通值 |
| `expected` | `object` | 无，必填 | 需求规定的精确预期，或明确标注为稳定性基准的上次读数 |
| `label` | `str` | `"value"` | 仅关键字；可读校验名称；实现没有额外类型校验 |

#### 返回

相等返回 `None` 并打印 PASS；不相等或比较过程出错时抛 `QaSkillError`，不是 `AssertionError` 或 bool 返回值。

#### 行为

执行 Python 的 `actual == expected` 判断，不自动做类型转换、容差、前缀比较或文本解码。普通不相等报告 label、expected/actual 的 `repr` 和 UTC 时间；比较异常时记录异常与时间并保留链。不访问硬件。

#### 阻塞

无硬件等待/重试，无 `timeout_s` 参数；在当前线程执行比较和日志。自定义对象的 `__eq__`/`__repr__` 仍可能耗时，因此不承诺任意对象比较均瞬时结束。

#### 示例

```python
asserts.assert_equal(23, 23, label="SN byte count")
asserts.assert_equal(b"ABC", b"ABC", label="Binary equality example")
```

#### 已知坑

Python 相等不是强制类型相同，如 `1 == True`；需要类型校验时在准备阶段显式验证。二进制传 `data`，不要传 `text` 假装完整值。不能捕获此异常后只打印并继续当作通过；没有批准预期时不得用实测值自比来证明产品值正确。

### 4.7 `lin.exchange(lin_bus: object, request: bytes, *, nad: int = 111, timeout_s: float = 3.0, allow_state_change: bool = True, wait_for_final_response: bool = False) -> bytes`

| 参数 | 约束与含义 |
|---|---|
| `lin_bus` | 现有框架 fixture，已连接且 healthy；生成器不得直接调用其方法 |
| `request` | 完整 UDS `bytes`，长度 1..4095；**不含 `0x3C`/`0x3D` PID、NAD、PCI 或填充** |
| `nad` | 0..255 的真整数，默认 111（0x6F），不接受 bool |
| `timeout_s` | 有限正 int/float，秒，默认 3.0；不接受 bool，协作式而非硬截止 |
| `allow_state_change` | 真 bool，默认 True，允许任意符合契约的 SID；显式 False 限制非 0x22 请求，仅用于只读限制，不是审批；不来自 JSON |
| `wait_for_final_response` | 真 bool，默认 False。True 时仅对与请求 SID 匹配的 `7F <SID> 78` 继续接收，不重新发送请求；共享同一 `timeout_s` 预算 |

接口自动封装标准 LIN 诊断：UDS 长度不超过 6 bytes 使用 SF；更长时 FF 携带前 5 bytes，后续 CF 各携带最多 6 bytes，末帧填充不进入返回值。发送使用 0x3C、接收使用 0x3D，由实现管理 NAD/PCI/序号和重组；**这不是 raw-frame 接口**。标准路径与旧 003 的项目专用发送格式独立，不得擅自替换旧业务路径。

默认成功返回首个完整 UDS `bytes`，保留 SID、DID、负响应等原始内容，不自动解码、去除业务字段或判定响应业务正确性。默认 NRC 0x78 原样返回；只有用例按 routine 规范明确启用 `wait_for_final_response=True` 时，才在原预算内继续接收相同诊断响应通道上的帧，舍弃匹配请求 SID 的 NRC 0x78 并等候后续非 NRC 0x78 响应。该模式不重新发送请求；如最终响应在预算内未到达则超时失败。无自动请求重发，SDK读取0字节仅继续轮询RX，其他SDK异常立即抛 `QaSkillError`；失败可能已经发送并改变设备状态。时间语义见第 3.4 节。以下断言接口负责按获批准的规则匹配响应。

### 4.8 `asserts.assert_response(actual: bytes, expected: bytes, *, mode: str = "exact", mask: bytes = None, length: int = None, label: str = "UDS response") -> None`

`actual` 是完整 UDS bytes，`expected` 必须是非空 bytes。`label` 为可读校验说明。成功返回 None，失败抛 `QaSkillError`，不返回 bool、不访问硬件；不解释 SID/DID/NRC，也不替用户修正预期。

| `mode` | 匹配规则 |
|---|---|
| `exact`（默认） | 全部字节精确相等 |
| `prefix` | actual 以 expected 开头 |
| `contains` | actual 中包含连续 expected 字节；不限定位置或业务含义 |
| `masked` | actual 与 expected **等长**，逐字节 `(actual & mask) == (expected & mask)`；mask 的 1 位比较、0 位忽略 |

`mask` 仅能在 masked 模式提供，必须是与 expected 等长的 bytes，且至少有一个非零位，禁止全零掩码假通过。`length` 可省略/None，否则是正真整数，约束 **actual 完整响应总长度**，不是截取长度；不得小于 expected 长度，exact/masked 时必须等于 expected 长度。prefix/contains 不提供 length 时不约束响应精确总长度。合法匹配的记录包含 expected、actual、mode、mask、length；无效参数不保证存在可显示的 actual/expected 字节。

### 4.9 `qa_skills.run_steps(lin_bus: object, steps: list, *, nad: int = 111, timeout_s: float = 3.0, allow_state_change: bool = True) -> dict`

根包公开 `run_steps`；推荐导入后直接调用。`lin_bus`、NAD、预算与只读限制参数遵循 `exchange`。`steps` 必须为非空 list，每个元素只允许下表字段，未知键即失败：

| 步骤字段 | 约束 |
|---|---|
| `name` | 必填，非空白字符串；用作步骤文本和断言 label，不要求唯一 |
| `request_hex` | 必填，`bytes.fromhex` 可解析的十六进制字符串，解析后满足 UDS 1..4095 bytes 规则 |
| `expect` | 必填对象，只允许 `mode`、`value_hex`、`mask_hex`、`length` |
| `save_as` | 可选；省略/None 不保存，否则为本组内唯一的非空白字符串 |

`expect.mode` 和 `expect.value_hex` **均必填**，不会继承 `assert_response` 的默认 mode。`value_hex` 解析后必须非空；`mask_hex` 若提供必须是可解析字符串、仅用于 masked 且等长非全零；`length` 可省略/None，其余约束见第 4.8 节。JSON 中不能放 `allow_state_change`、任意 Python、API 名称或清理命令来扩展执行器。

执行器先预检**全部步骤**（字段、十六进制、匹配规则、NAD、预算、bool 参数及保存名；显式 `allow_state_change=False` 时还检查只读 SID 限制），成功后才在执行器内部进行 I/O；任意后续步骤无效也不会先发前面的请求。默认 True 不取消格式、超时与断言预检。此保证不覆盖 pytest fixture 在调用执行器前的连接/清队列。

按顺序对每步调用一次 exchange 并匹配；每条独立预算，首个失败立即停止，异常含步骤名及原异常链。**无自动清理、回滚、请求重发或变量替换**，`save_as` 结果不能插入后续 request。仅在匹配成功后保存完整 UDS bytes，全部成功才返回 `dict[str, bytes]`；没有 save_as 时返回空字典，失败不返回部分结果，也不证明先前动作被撤销。fixture 收尾仍按既有规则清队列/关闭，不恢复业务状态。

每步自动打印 `Step:`、Expected UDS；exchange 输出实际响应，断言保留 expected/actual。如果预期以 7F 开头且第二字节不同于请求 SID，会打印 WARNING，但仍原样字节匹配，不自动纠正或将其解释成该请求的标准拒绝。完整示例与审核方式见 [生成指南](docs/SKILL_GENERATOR_GUIDE.md)。

### 4.10 普通 LIN 单帧操作

#### `lin.send_frame(lin_bus: object, frame_id: int, data: bytes, *, enhanced_checksum: bool = False) -> None`

发送一个普通 LIN 帧，不进行 UDS NAD/PCI 封装，也不等待 ECU 响应。

| 参数 | 约束与含义 |
|---|---|
| `lin_bus` | 框架管理且 healthy 的 LIN 会话；不直接操作其底层 device |
| `frame_id` | 真整数 `0..63`，不接受 bool；传 6 位 frame ID，不传包含奇偶校验位的 PID。例如截图的 PID `D3` 对应 frame ID `0x13` |
| `data` | `bytes`，长度 `1..8`；不接受 `bytearray` 或空数据 |
| `enhanced_checksum` | 真 bool；默认 `False`（classic），为 `True` 时请求驱动使用 enhanced checksum |

SDK 写调用正常返回时函数返回 `None`。这仅表示本地发送调用完成，不证明 ECU 收到、执行或回复。失败抛 `QaSkillError`；Skill 不自动重试。当前驱动由 SDK 根据 frame ID 生成 PID，并由 SDK 处理所选 checksum 类型；调用者不传 PID 或 checksum 字节。

#### `lin.keep_active(lin_bus: object, frames, *, interval_s: float = None, cycle_interval_s: float = None) -> context manager`

在后台按顺序运行普通 LIN 调度项。`frames` 项为 `(frame_id, payload)`、`(frame_id, payload, enhanced_checksum)`、`("write", frame_id, payload[, enhanced_checksum])` 或 `("read", frame_id)`。必须二选一传入 `interval_s`（每个调度项后的间隔）或 `cycle_interval_s`（整组 start-to-start 周期；槽内无额外间隔，整轮后等待下一周期）。领科 LDF fixture 使用 `interval_s=0.010`，按六个调度槽约每60ms循环一轮。退出上下文会停止并等待后台线程；传输失败会将 session 标为 unhealthy 并在退出时报告。此 API 不接收诊断 ID `0x3C/0x3D`；诊断帧传输仍由 `lin.exchange` 管理。

#### `lin.read_frame(lin_bus: object, frame_id: int, *, timeout_s: float = 1.0) -> bytes`

在指定 frame ID 上轮询接收一个普通 LIN 帧。`frame_id` 遵循上表的 6 位整数规则；`timeout_s` 是有限正数秒且拒绝 bool。成功返回 payload 原始 `bytes`（不含 PID/checksum），有效长度 `1..8`。没有帧则在协作式预算耗尽后抛 `QaSkillError`；SDK 的 `LIN_EX_MasterRead` 返回码 `0` 视为“当前无帧”并继续轮询，其他 SDK 错误立即失败。SDK 原生调用不能被 Python 截断，因此不是硬实时截止。此函数不发送请求、不清理队列、不验证帧 checksum，也不判断数据业务含义；测试必须依据需求使用 `asserts.assert_response` / `asserts.assert_equal` 校验字节。

#### 生成脚本范式与边界

普通帧步骤不是 UDS，不能放入 `run_steps` 的 `request_hex`。生成 Python 测试时应从已审核步骤提取 frame ID、payload、checksum 模式和接收期望，调用公开 API；不得改用 `lin_bus.device.lin_write/lin_read`。领科激活是特例，由公共 fixture 按 LDF `FM_Normal_LHZCU_LIN8` 执行；以下通用单帧范式不得替代激活调度：

```python
print("Step: Send LIN frame ID 0x13 and verify response frame ID 0x14")
lin.send_frame(
    lin_bus, approved_frame_id, approved_payload,
    enhanced_checksum=True,
)
response = lin.read_frame(lin_bus, approved_response_id, timeout_s=1.0)
```

示例仅复现截图中明确的发送配置和接收帧 ID；截图未给出精确响应 payload 的完整判定位置/规则。生成器必须取得批准的 byte/bit 位置、掩码、长度及必要的等待时序后，再添加断言；不能只凭收到一帧就报告“投影灯亮/亮度电流正常”，也不能把接收超时自动重发发送帧。普通帧的 `assert_response` 只对 payload bytes 做匹配，不解释物理量、LIN PID 或 checksum。

## 5. 历史业务 API：可复制的只读端到端用例

流程：人工供电/接线 → fixture 建立 LIN 会话并清队列 → 验证可选配置 → 两次 `read_sn` → 校验格式与完整字节稳定性 → 有批准 SN 时精确比较 → fixture 清队列/会话结束关闭。**没有电源/CAN 步骤，也没有模式切换。**

下面是与 [templates/lin_readonly_case.py](templates/lin_readonly_case.py) 相同逻辑的完整代码，可用于理解或经审核复制到独立测试模块；无占位接口，无驱动源码依赖。当前 [tests/test_lin_skill_demo.py](tests/test_lin_skill_demo.py) 已直接导入该模板函数，勿同时复制到该文件而重复收集。

```python
"""Read-only LIN SN verification using framework-owned fixtures.

Inputs: lin_bus and lab_config fixtures with optional skills_readonly settings.
Returns: None on success; raises QaSkillError on invalid settings or checks.
Author: Kawhi.He.
"""

import math

import pytest

from qa_skills import QaSkillError, asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test_generated_readonly_sn(lin_bus, lab_config):
    """Verify complete stable SN bytes and optionally an approved exact SN.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
        lab_config: Lab JSON with an optional skills_readonly object.
    Returns:
        None on success. Raises QaSkillError for invalid settings or checks.
    Author: Kawhi.He.
    """
    # TEST SETUP: Validate settings before communication; never switch modes.
    device = "UTA0504/LIN"
    try:
        settings = lab_config.get("skills_readonly", {})
        if not isinstance(settings, dict):
            raise ValueError("skills_readonly must be a JSON object")
        nad = settings.get("nad", 111)
        timeout_s = settings.get("timeout_s", 3.0)
        if isinstance(nad, bool) or not isinstance(nad, int) or not 0 <= nad <= 255:
            raise ValueError("nad must be a JSON integer in 0..255")
        if (
            isinstance(timeout_s, bool)
            or not isinstance(timeout_s, (int, float))
            or not math.isfinite(timeout_s)
            or timeout_s <= 0
        ):
            raise ValueError("timeout_s must be finite and positive, in seconds")
        expected_hex = settings.get("expected_sn_hex")
        expected_sn = None
        if expected_hex is not None:
            if not isinstance(expected_hex, str):
                raise ValueError("expected_sn_hex must be a string")
            expected_sn = bytes.fromhex(expected_hex)
            if len(expected_sn) != 23:
                raise ValueError("expected_sn_hex must encode exactly 23 bytes")
    except Exception as exc:
        raise QaSkillError(device, "validate_readonly_case_config", str(exc)) from exc

    # TEST BODY: Each operation has its own explicit cooperative budget.
    first = lin.read_sn(lin_bus, nad=nad, timeout_s=timeout_s)
    second = lin.read_sn(lin_bus, nad=nad, timeout_s=timeout_s)
    asserts.assert_equal(first.did, 0xF100, label="SN data identifier")
    asserts.assert_equal(len(first.data), 23, label="SN byte count")
    asserts.assert_equal(second.data, first.data, label="SN stability across two reads")
    if expected_sn is not None:
        asserts.assert_equal(first.data, expected_sn, label="Approved device SN")

    # TEST CLEAN UP: No state changes; the fixture drains the queue.
```

本用例两次读取不是“失败就再试”的外层重试：第一读失败会立即抛异常，不会进入第二读。两个成功读取比较的是完整二进制。未提供批准 SN 时，结果仅表示**响应格式/长度正确且两次读数稳定**，不证明 SN 制造正确、唯一性或与标签一致。

## 6. 封装来源与反例

历史业务 API 从 [tests/FCT_Mode-01-003.py](tests/FCT_Mode-01-003.py) 的软件版本路径、[tests/FCT_Mode-01-005.py](tests/FCT_Mode-01-005.py) 的 FCT 入口/硬件版本路径，以及现有 SN 读取路径提取为**薄封装**，保留既有业务格式与两轮预算。新通用标准协议路径独立实现，不替换 003 专用旧发送路径，不声称两者等价。写入需求可经公开 `lin.exchange` 和审核实现，不得因旧例存在就直接复制其驱动收发代码。

| 不应生成的做法 | 问题 | 正确做法 |
|---|---|---|
| 直接调用驱动收发函数或 `lin_bus.device` | 泄漏底层、混淆返回语义、绕过公共契约 | 调用公开业务 API 或 `lin.exchange` / `run_steps` |
| 自行拼裸帧/手工重组响应 | 易混淆值数据、分帧头、填充和既有特殊发送格式 | 通用接口只传 UDS、返回完整 UDS bytes；业务接口用 `LinReading.data` 与 `payload` |
| `while True` 不断读，或失败后重启再试 | 无限占用设备，掩盖原始故障与状态不确定性 | 通用 exchange 不重发；旧业务 API 仅保留有界内部尝试；失败上报 |
| 用 `text` 代替二进制比较 | 忽略不可打印字节及尾部 | 对完整 `data` 做 `asserts.assert_equal` |
| 假设 fixture 会进/出 FCT | 实际只清队列，模式会遗留 | 审核通过后显式 mode 步骤与已知目标清理；只读 demo 不切模式 |

## 7. 验证与运行

以下 PowerShell 命令在项目根目录执行。纯 `unit_tests` 回归使用 fake/mock，无需 `--offline` 也不连接真机；可追加 `--offline` 显式跳过硬件 fixture。无参数 pytest 会收集业务硬件测试，务必指定目标。2026-12-15 已通过 VS Code Validate LIN Skills offline 完成 **232 passed in 29.46s，无警告**。2026-12-14 历史完整离线回归为230项通过，其中通用诊断及独立脚本测试62项；62仅为当日历史范围：

```powershell
& '.\.venv-run\Scripts\python.exe' -m pytest unit_tests -q -o addopts= --tb=short
```

专项覆盖见 [unit_tests/test_qa_skills.py](unit_tests/test_qa_skills.py)，仅文档生成验证见 [unit_tests/test_generated_from_docs.py](unit_tests/test_generated_from_docs.py)。集成测试内部的子 pytest 设备构造器替换为 fake，不访问真机；是否 fake 取决于测试隔离，不取决于授权 CLI。

确认供电、接线、设备未被其他进程占用后，只运行这两个只读示例：

```powershell
& '.\.venv-run\Scripts\python.exe' -m pytest tests/test_lin_skill_demo.py examples/generated/test_sn_stability.py -v -s
```

不要改为执行整个 tests 目录：旧例可能包含写 SN、模式变更或升级。硬件 fixture 默认连接真机；追加 `--offline` 的 demo 跳过不是硬件验证通过。

2026-12-14 真机执行上述两个只读用例：**2 passed，0.90 s**。只读取 SN，无写入或模式切换。完整验证范围见 [docs/LIN_SKILL_VALIDATION.md](docs/LIN_SKILL_VALIDATION.md)。

盘点与历史验证文档记录的是各自基线，当前能力以本文为准。2026-12-15 的232项离线回归中，fake 集成验证了不加开关连接 fake、`--offline` 跳过且不构造设备/不进行 I/O；直接 API 默认允许 SID 0x2E/0x10，显式 False 阻止；真实模板与独立生成脚本使用 fake 验证。**没有通用路径的真机通过结论**；旧 SN demo 的通过不得外推到通用读写、NRC、全部 FCT 或制造 SN 正确性。

## 8. 生成用例的日志要求

完整规范见 [docs/TEST_LOGGING.md](docs/TEST_LOGGING.md)。日志由框架自动接入，生成用例只在**已批准的步骤**前使用 `print('Step: ...')`；不初始化日志、不伪造 TX/RX/PASS、不吞异常，不为日志新增设备动作或外层重试。保留现有 API 白名单、精确签名、批准 expected 与 actual 校验，缺失上下文不得猜填；禁止 dump 配置或复制 IMEI、SIM PUK 等敏感内容。

日志按脚本 stem 归属，每个参数化 item 独立文件，函数/参数区别看 Node ID。snapshot 可能重复且不代表事件/硬件采样时间；最终结果须看全部 phase，teardown 失败仍 FAIL，SKIP 不算 PASS。Runner 尚无新增日志自动上传接口；本次离线回归通过不表示平台已部署或已获得真机结果。

## 9. Electrical Meter Skill（只读电流/电压）

硬件测量接口及协议边界见 [docs/ELECTRICAL_METER_SKILL.md](docs/ELECTRICAL_METER_SKILL.md)。本 Skill 用 SUI-201 明文调试命令 `>>GetVal` 只读取得一行 V/I/P/W 快照，不等于通用串口 API；不发送配置、寄存器写入或输出控制命令。

| 操作 | 公开签名 | 返回 |
|---|---|---|
| 瞬时电流 | `read_current(electrical_meter: ElectricalMeter) -> MeterReading` | `value` 与 `unit="A"` |
| 区间平均电流 | `average_current(electrical_meter, duration_s, *, sample_interval_s=0.1) -> MeterStatistics` | 平均、最小、最大、样本数、区间和单位 |
| 瞬时电压 | `read_voltage(electrical_meter: ElectricalMeter) -> MeterReading` | `value` 与 `unit="V"` |
| 区间平均电压 | `average_voltage(electrical_meter, duration_s, *, sample_interval_s=0.1) -> MeterStatistics` | 平均、最小、最大、样本数、区间和单位 |
| 区间电流极值 | `current_extrema(electrical_meter, duration_s, *, sample_interval_s=0.1) -> MeterStatistics` | 读取 `minimum` / `maximum` 获取极小/极大值 |
| 区间电压极值 | `voltage_extrema(electrical_meter, duration_s, *, sample_interval_s=0.1) -> MeterStatistics` | 读取 `minimum` / `maximum` 获取极小/极大值 |

区间值是本机按间隔轮询得到的样本统计，非仪表内部连续采样统计；测量次数、采样精度受仪表响应速度、串口超时和调度影响。fixture 使用当前 Runner 任务的 `params.meterComPort`，缺失时失败且不从机器旧配置猜端口。用例使用独立 `electrical_meter` fixture，不依赖 LIN/UTA0504；`--offline` 显式跳过硬件 fixture。串口测量按附件中的 `>>GetVal` 协议并已在 COM54 实测六个公开 API。附件中的自定义帧和 Modbus RTU 寄存器接口未封装，不允许生成器据此增加写操作。任意其他串口协议仍 `UNSUPPORTED`。
