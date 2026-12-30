# LIN Skill 用例生成指南

Author: Kawhi.He。核对日期：2026-12-21。

> 2026-12-15：运行策略实现与 VS Code 任务已同步，旧授权 CLI 已移除；Validate LIN Skills offline 完成 **232 passed in 29.46s，无警告**，真实模板及独立生成脚本已使用 fake 验证。本次未执行真机、未部署平台；发布知识包仍须绑定同版本实现快照。

面向看不到驱动源码的生成系统。公共契约以 [SKILLS.md](../SKILLS.md) 为准；本指南同时定义**通用 LIN 诊断 profile** 与**兼容旧 SN profile**。已实现通用收发、字节匹配与数据驱动执行器，不等于已有自动生成服务、任意 JSON 模板引擎、审批系统或完整刷机工具。

## 1. 推荐生成核心包与兼容材料

| 材料 | 用途 |
|---|---|
| [SKILLS.md](../SKILLS.md) | 公共 API、fixture、返回值、双路径预算和安全边界 |
| [docs/SKILL_GENERATOR_GUIDE.md](SKILL_GENERATOR_GUIDE.md) | 本指南；系统规则、profile、输入落地与拒绝条件 |
| [docs/TEST_LOGGING.md](TEST_LOGGING.md) | 自动日志、步骤 expected/actual、证据与失败判定 |
| [templates/lin_diagnostic_case.py](../templates/lin_diagnostic_case.py) | 通用 profile 可执行种子；读取需求 JSON，调用 run_steps 使用 API 默认值，不读取授权 CLI、不传 allow_state_change |
| [templates/lin_diagnostic_input.example.json](../templates/lin_diagnostic_input.example.json) | 通用 profile 需求示例；不是硬件执行授权或 lab 配置 |

上述五项构成新的推荐核心包。种子默认读取配套示例，也可通过 `--lin-case-file` 指定另一份 JSON；相对路径按运行进程工作目录解析。模板依赖框架的 `lin_activation` fixture；它按 `framework/kick_lin_activation.py` 执行 LDF `FM_Normal_LHZCU_LIN8`，开启 `KickSnsrDetnEnb_l`，以10ms槽间隔循环六个帧槽，预热10秒后保持运行至测试结束。示例包含写入尝试，不能当只读 demo 执行。发布知识包须连同实现同步版本并重新索引平台缓存。

可选兼容材料：[templates/lin_readonly_case.py](../templates/lin_readonly_case.py)、[templates/lin_readonly_input.example.json](../templates/lin_readonly_input.example.json)、[tests/test_lin_skill_demo.py](../tests/test_lin_skill_demo.py) 和 [examples/generated/test_sn_stability.py](../examples/generated/test_sn_stability.py)。它们保留旧两次 SN 读取的格式/稳定性流程，不自动变成通用执行器。

测试机仍需完整实现、框架及 SDK；给生成模型的知识包不必含驱动源码、生产 SN、凭据或真实 Runner 配置。历史盘点/验证文档不是当前能力白名单。

## 2. 可直接使用的系统规则

```text
你是 Radar_Auto_Test 的 LIN pytest 用例生成器，以随附 SKILLS.md 的真实接口为准，不猜函数。
推荐导入：from qa_skills import QaSkillError, asserts, lin, run_steps。
通用公开操作：lin.exchange、asserts.assert_response、qa_skills.run_steps（导入后 run_steps）。
普通 LIN 单帧公开操作：lin.send_frame、lin.read_frame；普通帧场景使用 Python 脚本调用它们，不能塞入 UDS run_steps。
旧业务操作继续可用：lin.read_sn、lin.read_software_version、lin.read_hardware_version、
lin.enter_fct_mode、lin.enter_customer_mode、asserts.assert_equal。

电流计仅可使用 Electrical Meter Skill 公共操作：read_current、average_current、
current_extrema、read_voltage、average_voltage、voltage_extrema；fixture 名为
electrical_meter。参数从当前平台任务 params.meterComPort 读取。不得自行导入pyserial、
打开串口或发送任意命令。设备协议为 SUI-201 调试读取：只发送附件定义的只读
`>>GetVal` 命令；不生成 SCPI、Modbus 写寄存器或其他自定义帧。

只能经公开 Skill 操作设备。使用框架 lin_bus，不调用其方法、不访问 lin_bus.device，
不导入驱动/SDK/ctypes、不另开或关闭会话、不手写 LIN PID/校验和/帧收发；
普通单帧仅通过 lin.send_frame / lin.read_frame。领科协议目录已有用例由目录级 autouse fixture 自动启用 lin_activation；其他新生成的领科 LIN 用例（包括复制到其他目录的脚本）必须在测试签名显式声明 lin_activation。fixture 按已提供的 LDF `FM_Normal_LHZCU_LIN8` 六槽调度循环发送，并将 `KickSnsrDetnEnb_l` 设为 ON；槽间隔10ms，预热10秒后开始测试并保持到测试结束。不要用其他诊断命令替代这条唤醒调度。
公开 lin.exchange 允许传符合契约的任意 UDS；经审核的写请求和负响应字节匹配不应一律拒绝。
普通帧 API 限定单个 frame ID 和最多 8-byte payload，调用由驱动处理 PID/checksum；不支持任意 raw-frame 注入、break 控制或多帧业务编排。
仍不支持电源、CAN、任意串口协议或完整刷机编排。只读电流/电压测量可使用随附 ELECTRICAL_METER_SKILL.md 中明确列出的 Electrical Meter API；超出该契约的串口需求仍输出 UNSUPPORTED。

通用请求只含 UDS bytes，不含 3C/3D PID、NAD、PCI 或填充，长度 1..4095。
默认 nad=111、timeout_s=3.0 秒；NAD 为 0..255 真整数，预算为有限正数，拒绝 bool。
针对 Kick LDF 项目时覆盖该通用 NAD 默认值：所有 UDS 诊断调用（包括 run_steps 与旧业务诊断 API）均显式传 `nad=0x7F`；JSON 数值写为 `127`。请求 PID `0x3C` 与响应 PID `0x3D` 由实现固定处理，不得放入 UDS payload 或 `request_hex`。不要将 Kick UDS 地址规则套用于普通 LIN 帧测试或其他项目。
exchange/run_steps 保留 allow_state_change bool，默认 True 允许任意符合契约的 SID；
显式 False 限制非0x22请求，用于只读限制，不是审批或权限系统。
模板及独立写SN示例不读取授权 CLI、不传 allow_state_change，使用 API 默认值。
JSON 不允许 allow_state_change 字段，schema不变；JSON/API集合/审批文字不承担运行策略。
硬件 fixture 默认连接真机，--offline 显式跳过硬件 fixture，不将业务测试改为fake。
纯 unit_tests 无需该开关仍fake/mock无真机；离线命令可追加 --offline。
无参数 pytest 会收集业务硬件测试，必须指定目标文件或 unit_tests 目录。
真机仍需人工供电/接线/风险审核、设备空闲及单设备串行，禁止 xdist/并发。

exchange 默认返回首个完整 UDS bytes，负响应原样返回，NRC78 不自动等待最终响应。只有测试规范明确要求等待长耗时 routine 的最终响应时，才给 lin.exchange 显式传 wait_for_final_response=True；该选项在同一预算内继续接收，不重发原请求。timeout_s 必须按 routine 的批准执行时长设置，仍是协作式预算。
标准 SF/MF 自动分帧重组；不是 raw-frame，和旧003专用路径独立，不得擅自替换旧路径。
通用 exchange 不自动重发；SDK读取返回0字节仅继续轮询RX，其他SDK异常失败。
单次协作式预算包含 drain/TX/RX，DLL不可抢占。
普通帧 send_frame 接收 6-bit frame ID（0..63，不是 PID）和 1..8 bytes，校验类型由 enhanced_checksum 选择；read_frame 按 frame ID 在 timeout_s 秒协作预算内轮询并返回 payload bytes（不含 PID/checksum）。send_frame 正常返回不等于 ECU 已响应；read_frame 不发送、不重试、不清队列，也不作checksum/业务解释。不要把普通帧流程写成 run_steps 的 UDS request_hex。
旧五个业务 LIN API 才保留共享两轮预算、最多2次尝试、每轮响应窗口至多1.2秒。
不得把旧尝试规则套给新接口，或反过来改写旧业务语义；均不承诺严格墙钟截止。

assert_response 支持 exact/prefix/contains/masked；不解释 SID/DID/NRC，不替用户改预期。
masked 要求等长非全零掩码，actual与expected等长；length约束完整响应精确总长度。
run_steps 的 steps 是非空list，每步只接受 name/request_hex/expect/save_as；
expect只接受 mode/value_hex/mask_hex/length，mode和value_hex必填。
全部步骤预检后才由执行器I/O；不代表fixture尚未连接或清队列。
每条各有预算，失败即停；无自动清理、回滚、请求重发、变量替换。
save_as只保存匹配成功的完整UDS bytes到返回字典，不作为后续请求插值。
NRC预期回显SID与请求不同时保留原字节并告警，不修正、不声称证明该请求被标准拒绝。

保持准备/正文/清理分区；无审批不得暗加模式切换、写入、复位或“恢复”。
旧硬件版本业务API要求显式进入FCT并审核；已知后置客户模式可在获批finally中调用，
这不是恢复未知原模式。run_steps本身没有自动finally或清理步骤。
让QaSkillError向上传播并保留链；fixture错误不保证包装。无响应不证明状态未改变。

沿用日志插件，不初始化handler，不拼日志假冒TX/RX/PASS；每步记录意图、expected/actual。
run_steps已输出Step和预期，不为补日志新增设备动作或外层重试。
每个pytest item只生成一份主日志，不生成details.log或自建日志文件。
插件自动生成【STEP n】、【SEND】完整UDS请求、【RECV】完整重组响应、
【EXPECT】预期与【RESULT】步骤结果。使用exchange时操作前print('Step: <意图>')；
使用run_steps时不重复打印步骤或收发，生成器不得伪造这些标签作为设备证据。
主日志保留简短异常链、阶段和首个失败摘要，不含长堆栈和INFO逐帧噪声。
函数test_命名，LIN硬件用例有hardware/lin markers；领科 LIN 用例签名显式声明lin_activation fixture参数；注释/docstring英语，含概述、Args、Returns、Author: Kawhi.He。
不要dump配置、环境变量、凭据、IMEI、SIM PUK或生产标识。

平台版本用platform_version fixture，返回(version,source)，不重复解析环境变量。
优先QA_VERSION，再QA_PARAMS_FILE的params.version，再QA_PARAMS顶层version；
仅无非空QA_RUN_ID的本地运行可兜底lab配置顶层test_version，不读skills_readonly.test_version。
明确提供但不可读/格式错/类型错的输入报错，不能静默兜底。纯平台参数用例不使用lin_bus或硬件标记。
平台版本不是ECU预期，跨两者比较另需批准的完整字节预期与编码/映射规则。

输出status/scope/missing/unsupported/warnings/code；status用READY_FOR_REVIEW、NEEDS_INPUT或UNSUPPORTED。
只有全部步骤可实现且输入/审核要求明确时提供完整代码；NEEDS_INPUT/UNSUPPORTED时code=null。
缺批准预期不能用实测自证或虚构，格式/稳定性目标须明确限定结论。
生成完成不是测试通过；新通用路径仅有离线验证，不声称真机通过，不自动运行硬件。
仅在另有创建授权时交付新测试，不擅自修改现有Python/JSON/fixture/旧例。
```

## 3. 公共 API 快查与两种 profile

| API | 签名/返回 | 重要边界 |
|---|---|---|
| `lin.exchange` | `(lin_bus: object, request: bytes, *, nad: int = 111, timeout_s: float = 3.0, allow_state_change: bool = True) -> bytes` | 默认允许任意符合契约的 SID，False 可限制只读；首个完整响应，不自动判业务成功 |
| `lin.send_frame` | `(lin_bus: object, frame_id: int, data: bytes, *, enhanced_checksum: bool = False) -> None` | 普通单帧发送；frame ID 0..63（非 PID），payload 1..8 bytes；不等待响应 |
| `lin.read_frame` | `(lin_bus: object, frame_id: int, *, timeout_s: float = 1.0) -> bytes` | 轮询指定 frame ID，返回 payload（不含 PID/checksum）；无请求重发 |
| `asserts.assert_response` | `(actual: bytes, expected: bytes, *, mode: str = "exact", mask: bytes = None, length: int = None, label: str = "UDS response") -> None` | exact/prefix/contains/masked；纯字节匹配，失败抛 QaSkillError |
| `qa_skills.run_steps` | `(lin_bus: object, steps: list, *, nad: int = 111, timeout_s: float = 3.0, allow_state_change: bool = True) -> dict` | 默认允许任意符合契约的 SID，False 可限制只读；全量预检，每条独立预算；返回保存的完整 UDS bytes |
| `lin.read_sn` / `lin.read_software_version` / `lin.read_hardware_version` | `(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> LinReading` | 旧业务路径，data 分别 23/64/3 bytes；硬件版本须显式 FCT 准备 |
| `lin.enter_fct_mode` / `lin.enter_customer_mode` | `(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> None` | 旧模式 API，审核后显式使用；不受新参数自动控制 |
| `asserts.assert_equal` | `(actual: object, expected: object, *, label: str = "value") -> None` | Python 相等比较，不解码/推导预期 |

不得调用私有函数。包根重导出不增加能力；本地 `bytes.fromhex`、类型校验等允许，但不能借动态导入、反射或子进程增加设备访问。

### 3.1 普通 LIN 帧 profile（脚本生成）

普通帧用例按“发送普通帧 → 接收指定帧 → 按已批准的字节/位规则断言”生成 pytest；使用 `lin.send_frame` / `lin.read_frame` 以及 `asserts.assert_response`，不使用 UDS `run_steps`。不要把单帧测试 API 范式误认为领科激活序列；领科激活由公共 `lin_activation` fixture 按 [LDF 调度实现](../framework/kick_lin_activation.py) 执行，其中 frame ID `0x13` 把 `KickSnsrDetnEnb_l` 设为 ON，完整序列见 [SKILLS.md](../SKILLS.md)。

```python
lin.send_frame(lin_bus, approved_frame_id, approved_payload,
               enhanced_checksum=True)
response = lin.read_frame(lin_bus, approved_response_id, timeout_s=1.0)
```

用例的预期文字若描述“bit 4 和 bit 0 为 0”，必须从需求确认它们相对于哪个接收 byte、位编号方向及 mask；截图没有给出这些映射和完整 payload 约束时输出 `NEEDS_INPUT`，不得猜索引、超时、长度或把帧到达当作灯光/电流实测通过。若映射确认为首 byte 的 bit4/bit0，可对实际 payload 使用 masked `assert_response`，mask 对应 byte 为 `0x11`，同时按需求决定 length。匹配数据只证明字节条件，不证明“投影灯亮”或物理电流/亮度正常；这些结果需有独立可测来源和判定方法。

### 3.2 推荐通用 UDS profile

用于已批准的 UDS 请求 + 完整响应字节匹配。默认使用 `run_steps`，需要显式代码控制且仍满足公开契约时可用 `lin.exchange` + `assert_response`。传入的是 UDS，不是 LIN 帧：长度不超过 6 bytes 使用 SF，长请求 FF 携带 5 bytes、CF 每帧最多 6 bytes；实现管理 PID/NAD/PCI/填充/重组。请求长度 1..4095 bytes，不等于支持任意帧注入或完整刷机协议。

每次 exchange 无自动请求重发；SDK读取0字节视为暂未收到帧，仅轮询RX到预算耗尽，其他SDK异常失败。协作式预算包括 drain/TX/RX，DLL 不能强制抢占；每条步骤各自预算，不是整个用例总超时。负响应（含 NRC78）默认原样返回；仅显式 wait_for_final_response=True 时在不重发原请求的前提下等待最终响应。默认不保证响应 SID/DID 相关性。只有匹配规则通过才表示**规定字节条件**成立，不自动证明写入成功、制造正确或某个请求被拒绝。

### 3.3 可选旧只读 SN profile

保留原模板及 `lab_config.skills_readonly`：可选 `nad` 默认 111、`timeout_s` 默认 3.0、`expected_sn_hex` 缺省/null 时不做批准 SN 精确值比较；提供时解析为恰好 23 bytes 且有批准来源。

流程固定为两次 `lin.read_sn` 成功后比较完整 `LinReading.data`；第一读失败不进入第二读，没有外层失败重试。`text` 只是开头连续可打印 ASCII，None 不失败，不代替完整 data。无批准预期时仅证明格式/稳定性，不证明制造 SN 正确、唯一或与标签一致。fixture 不切模式，旧只读种子不切模式。

兼容输入保留 `case_id/goal/allowed_apis/preconditions/nad/timeout_s/expected_sn_length/require_stable_sn/expected_sn_hex/allow_mode_change/allow_persistent_write/allow_upgrade/cleanup` 的旧含义：该 profile 长度固定23、稳定性固定true，三个 allow 开关固定false。若请求写入或通用 NRC 匹配，应**显式转入通用 profile 并审核**，而非称全部 Skill 不支持，也不得只把旧开关改 true 就执行。软件/硬件版本的精确值仍分别需批准的64/3字节预期及来源；不声称旧 SN 模板能自动编排它们。

只有旧五个业务 LIN API 适用“最多两次尝试共享预算、每轮响应窗口至多1.2s”；不能套用到通用接口，也不能用新无重发语义改写旧 API。003 软件版本专用旧路径继续保留，不与标准路径混用。

## 4. 通用输入与实际消费边界

平台输入可用外层对象描述用例；**外层字段是生成端约定，不是 run_steps 的参数对象或现成 Schema 服务**：

| 外层字段 | 生成端要求 |
|---|---|
| `case_id`、`goal` | 非空字符串；标识需安全转换，不作代码执行；目标与结论明确 |
| `preconditions`、`cleanup` | 人工前置与后置风险计划；不会被执行器当命令运行 |
| `allowed_apis` | 本次批准 API 集合，不能扩大公共能力，不承担运行策略或替代风险审核 |
| `nad`、`timeout_s` | 默认111/3.0，范围和单位按公共契约；不得隐含毫秒转换 |
| `steps` | 非空数组，严格遵守下面的执行器字段 |

运行时只向 `run_steps` 传 steps list 和明确的 `nad/timeout_s`，不把整个外层对象展开进去。JSON 不允许 `allow_state_change` 字段，schema 不变；旧 profile 的 allow 字段、`allowed_apis` 和审批人文字均不承担运行策略。模板及独立写SN示例不读取授权 CLI、不传 `allow_state_change`，使用默认 True。Python 调用可显式 False 限制非0x22请求，仅用于只读限制，不是审批。硬件 fixture 默认连接真机，`--offline` 显式跳过；生成/审核方仍须核对实际请求内容、供电接线及风险。

### 4.1 执行器严格字段

| 位置 | 允许字段及规则 |
|---|---|
| 每个 step | 仅 `name`、`request_hex`、`expect`、`save_as`；前三项必填 |
| `name` | 非空白字符串；不是任意 API 名或脚本 |
| `request_hex` | bytes.fromhex 可解析字符串，解析后1..4095 bytes，仅UDS |
| `expect` | 仅 `mode`、`value_hex`、`mask_hex`、`length`；mode/value_hex必填 |
| `expect.mode` | exact / prefix / contains / masked；这里没有默认 mode |
| `expect.value_hex` | 可解析、非空的预期 bytes；来源应可追溯 |
| `expect.mask_hex` | 仅masked；与预期等长、非全零；masked还要求实测等长 |
| `expect.length` | 可省略/null，否则正真整数；完整响应精确总长度，不能小于预期长度；exact/masked时须等于预期长度 |
| `save_as` | 可省略/null；否则为本组唯一的非空白字符串，只保存完整响应bytes |

未知字段会失败；没有循环、条件、变量替换、后续请求插值、自动清理或自动回滚。不能在步骤对象中塞 nad/timeout/allow/cleanup；NAD与预算由调用参数统一指定，但预算对每条独立计算。

执行器预检整组后才 I/O，校验错误以 `validate_steps` 报告；pytest fixture 在此前可能已连接/清队列。执行期失败在首个错误停止，保留步骤名/异常链；后续步骤（包括若被放在末尾的所谓恢复步骤）不执行。save_as 只在匹配成功后保存，全部成功才返回字典；没有保存项返回空字典，失败不返回部分结果、不撤销先前动作。需要后置处理时必须另有明确批准的方案，不能将 run_steps 冒称事务。

### 4.2 平台需求、lab 配置与模板映射

- `lab_config` 从 `--lab-config` 加载既有连接配置，默认 [config.json](../config.json)；`device_index=0` 是枚举索引，`lin_channel=0` 为0-based，`lin_bitrate=19200` 单位bit/s，`dll_dir=null` 使用默认DLL查找。
- 平台需求不是完整lab配置，不能直接把平台示例传给 `--lab-config`。API和执行器不会自行找JSON文件、外层字段、环境版本或模板占位符。
- 通用种子从 `--lin-case-file` 读取 JSON，未指定时读取种子同目录的配套示例；显式绑定 `steps/nad/timeout_s`，不读取 `lab_config.skills_readonly`。外层必填 `case_id/goal/preconditions/cleanup/allowed_apis/steps`，`allowed_apis` 必须为 `["run_steps"]`，`nad/timeout_s` 可省略；未知外层字段报错。外层文字只作为元数据，不是自动执行/验证或授权机制。
- 旧只读模板仅消费 `lab_config.skills_readonly`；顶层NAD/预期不会自动映射进去。缺非默认参数落地授权时返回 `NEEDS_INPUT`，不改现有配置，不声称使用了尚未映射的批准SN。
- 旧 `timeout_ms`、`diagnostic_timeout_ms`、`max_attempts` 不会自动控制新API。平台版本通过现有fixture，完整优先级及QA_RUN_ID限制见 [SKILLS.md](../SKILLS.md) 第2.3节，不把版本串当UDS完整预期。

## 5. 用户指定的通用步骤示例与警告

配套 [JSON示例](../templates/lin_diagnostic_input.example.json) 和 [pytest入口](../examples/generated/test_lin_sn_write_negative.py) 已提供，以下是其中 steps 的说明，不是执行证据。第一条读 `22 F1 00`，按用户要求匹配 prefix `62 F1`（不额外补成完整DID匹配）；第二条写 `2E F1 00` 加 **00..16 共23字节数据**，整个UDS请求26bytes，按用户原要求匹配 contains `7F 22`：

```json
[
  {
    "name": "Read F100 and match the requested prefix",
    "request_hex": "22 F1 00",
    "expect": {"mode": "prefix", "value_hex": "62 F1"},
    "save_as": "read_response"
  },
  {
    "name": "Write F100 and match the user-specified literal bytes",
    "request_hex": "2E F1 00 00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D 0E 0F 10 11 12 13 14 15 16",
    "expect": {"mode": "contains", "value_hex": "7F 22"},
    "save_as": "write_response"
  }
]
```

**WARNING：第二条请求 SID 为 2E，但用户指定的负响应字节中回显 SID 为22，不匹配。保留原要求、不自动改成7F2E、不解释为标准写入拒绝。** 执行器会告警并仅匹配字面字节；contains也未限定匹配位置、完整NRC或长度。第一条prefix同样只证明62F1前缀，不证明完整F100响应/23字节SN正确。若目标需要更强语义，需用户另行批准预期，不能由生成器静默改写。

这组步骤包含写请求，执行前必须人工审核风险；模板及独立示例使用默认 True，不传 `allow_state_change`。若其他 Python 调用显式传 False，**整组因非0x22请求预检失败，执行器连第一条读也不发送**；默认 True 仍执行格式、超时与断言等全量预检。即使预期为负响应，写请求仍可能改变状态，不是只读演示；保存结果为完整UDS bytes，不是 `LinReading.data`。既有验证仅限离线，不能因生成此数据或旧只读demo通过而声称该写流程真机通过。

## 6. 生成、拒绝与交付审核

1. 分类为通用诊断、普通 LIN 单帧、兼容SN或 Electrical Meter Skill；确认每项动作均由公开Skill实现。任意UDS/写SN/负响应匹配不再自动判超界；任意 raw-frame 注入、LIN break、电源、CAN、非该Skill列明的任意串口协议和完整刷机编排等缺能力才 `UNSUPPORTED`。电流计串口参数使用平台 `params.meterComPort`，只按附件发送 `>>GetVal`。
2. 审核请求、预期/来源、匹配强度、NAD、预算、前后置风险和状态变更授权；缺少必要信息用 `NEEDS_INPUT`。前缀/包含字节成立不等于完整业务正确，不能用实测自证制造值。
3. 选择profile并明确数据落地；通用模板及独立写SN示例使用API默认值，不读取授权CLI、不传allow_state_change；JSON不允许该字段，不承担运行策略。简单流程提供JSON即可复用统一种子，复杂流程生成仅使用公共接口的新脚本。
4. 保留准备/正文/清理分区；不隐藏模式切换、重试或恢复动作。通用run_steps不自动清理，末尾恢复步骤不能保证执行；旧业务硬件版本须明确FCT准备及已批准的后置模式。
5. 日志插件自动记录，步骤含expected/actual；不手工拼日志假冒硬件I/O，不吞异常，不追加设备采样或重发“补证据”。按 [docs/TEST_LOGGING.md](TEST_LOGGING.md) 解释snapshot、phase和敏感信息。
6. 函数test_命名，LIN用hardware/lin标记，英语注释/docstring和作者；不并行、不留空壳、不动既有Python/JSON，除非另有明确授权。
7. 交付 `status/scope/missing/unsupported/warnings/code`；`READY_FOR_REVIEW` 只代表生成完成可审查，`NEEDS_INPUT/UNSUPPORTED` 的code为null，不附假可运行占位代码。
8. 发布前静态核查及离线mock验证，再按单独人工批准执行指定硬件单文件；不自动运行硬件、不重复运行失败用例。新通用路径本轮仅有离线验证，未获得真机通过结论。

反馈示例（生成约定，不是执行器返回值）：缺批准制造SN预期 → `NEEDS_INPUT`；通用写请求缺人工风险审核/前后置方案 → `NEEDS_INPUT`，不是“库不支持写入”；普通帧bit位置/期望长度/等待时序不清 → `NEEDS_INPUT`；要求任意原始帧注入或自动供电 → `UNSUPPORTED`；上述字面匹配已明确保留 → 审查反馈必须携带SID不匹配和非业务证明的warnings。

## 7. 验证与证据边界

### 平台日志规则同步清单（2026-12-15）

1. 更新平台知识库的 [SKILLS.md](../SKILLS.md)、本指南、[日志规范](TEST_LOGGING.md) 及配套模板/示例，重新索引并失效旧缓存。
2. 提交并推送同版本的 [framework/case_logging.py](../framework/case_logging.py)、[qa_skills/steps.py](../qa_skills/steps.py) 和文档到平台执行所选 Git 分支；本地修改不代表平台已部署。
3. 生成模型复用公开 API 与框架日志，不生成 handler 或第二份日志。执行端检查实际 checkout 的版本，避免仍使用 repo-cache 中旧实现。
4. 在平台离线验证单主日志和标签，再按人工批准运行指定硬件单文件。默认硬件 fixture 连接真机，`--offline` 显式跳过；纯 `unit_tests` 无需开关仍 fake/mock。知识库更新及 API 默认 True 均不代替人工风险审核，不再读取或传递授权 CLI。
5. Runner 目前回传 console；本地主日志存在不等于平台已自动收到附件。上传/展示日志需另有平台产物通道。

2026-12-14 历史完整离线回归 **230 passed**，包含 [unit_tests/test_lin_diagnostic.py](../unit_tests/test_lin_diagnostic.py) 中62项，覆盖标准SF/MF、4095字节边界与序号回绕、负响应/NRC78原样返回、无重发、SDK读取0字节轮询与错误、cooperative预算、匹配模式、全量预检、真实JSON/模板、独立生成脚本及当时的CLI确认传递。62仅为当日历史范围，全部使用fake/mock，不连接真实设备。

2026-12-15 最新完整离线回归 **232 passed in 29.46s，无警告**，由 VS Code Validate LIN Skills offline 执行。fake 集成证明不加开关连接 fake、`--offline` 跳过且不构造设备/不进行 I/O；直接 API 默认允许 SID 0x2E/0x10、显式 False 阻止；真实模板与独立生成脚本已使用 fake 验证。该结果不等于真机通过或平台部署完成。

独立脚本 [examples/generated/test_lin_sn_write_negative.py](../examples/generated/test_lin_sn_write_negative.py) 直接列出用户步骤、请求、预期及断言，不依赖JSON。JSON驱动则运行 [templates/lin_diagnostic_case.py](../templates/lin_diagnostic_case.py)，使用 `--lin-case-file` 选择已审核JSON。不要向独立脚本传该参数并声称它会改变步骤。两种方式均不读取授权CLI、不传allow_state_change，使用API默认True；默认硬件fixture连接真机，执行前须人工审核并指定单文件。离线追加 `--offline` 仅跳过硬件fixture，不是完成业务流程或真机验证。

历史只读SN示例的既有离线/真机记录见 [docs/LIN_SKILL_VALIDATION.md](LIN_SKILL_VALIDATION.md) 与 [docs/TEST_LOGGING.md](TEST_LOGGING.md)，范围仅限相应旧API/日志场景，不覆盖新通用路径。SKIP、日志PASS文本、代码生成成功、fake/mock成功均不等于真机通过；call成功但teardown失败仍失败。

测试机部署与知识包版本绑定见 [docs/PLATFORM_CODE_GENERATION.md](PLATFORM_CODE_GENERATION.md)。平台需同步同一快照的文档、模板及实现并失效旧索引缓存；Runner目前回传console，逐用例日志不自动上传附件。
