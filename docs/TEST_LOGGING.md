# pytest 逐用例日志规范

Author: Kawhi.He。核对日期：2026-12-15。

> 2026-12-15：现行运行策略与日志头、VS Code 任务已同步，旧授权 CLI 已移除；Validate LIN Skills offline 完成 **232 passed in 29.46s，无警告**。本次未执行真机、未部署平台，历史日志不重写。

## 日志精简更新（2026-12-15）

以下单主日志规则替代下文历史格式中关于 long traceback、重复步骤前缀的描述：

- 主日志保留初始化、完整 UDS 请求/响应、断言、阶段结果与最终 `RESULT SUMMARY`。步骤格式为 `Test Step 1: Read ...`，不重复追加 `Step:`。
- `run_steps` 每条实际执行步骤输出 `[Step Result]`，包含序号、总数、PASS/FAIL 和耗时；失败还保留请求、预期、实际或 `NO COMPLETE RESPONSE`。失败后未执行步骤只报告数量，不声称已执行或已清理。
- 每个 pytest item 仅生成一份主日志，不生成 `.details.log`。异常保留类型、原因与简短异常链，不保存完整 long traceback；需要完整堆栈时人工选择 pytest 控制台 `--tb=long`，不要自动重跑硬件。
- INFO 级 `GenaraApi.GeneralMethods` 的 `LIN TX/RX`、`LIN diagnostic TX/RX` 逐帧噪声不写入主日志；WARNING/ERROR 和其他日志仍保留。完整 UDS 请求/响应由 exchange 实际路径提供；不修改控制台输出、通信、日志阈值或批准的预期。
- 最终摘要列出各阶段结果、数据驱动步骤结果和首个失败原因。未知、未自动验证的设备状态不推断为成功。
- 头部记录实际 `--offline` 值（选项存在时），不再将硬件或状态变更授权开关作为现行字段。`--offline` 只表示显式跳过硬件 fixture，不证明设备动作已执行；默认硬件 fixture 连接真机。历史日志不重写。分享主日志仍需审核脱敏；单主日志不承诺保留全部逐帧证据。
- 历史日志不自动重写；本次修改使用离线 fake exchange 验证，不重跑写 SN，不声称新的真机结果。
- 主日志步骤采用等号分隔的 `【STEP n】` 标题；完整 UDS 请求和响应分别标记 `【SEND】`、`【RECV】`，批准预期标记 `【EXPECT】`，步骤结果标记 `【RESULT】`。SEND 是发送路径记录，不证明 ECU 已收到；RECV 是完整重组响应，不是单帧。控制台输出不变。

本文描述 [framework/case_logging.py](../framework/case_logging.py) 插件的格式、使用方式与证据边界；设备能力与新旧 API 语义以 [SKILLS.md](../SKILLS.md) 为准。当前公开通用 LIN 诊断收发、字节匹配及数据驱动步骤，日志规则同样适用；不因补日志而增加设备动作或更改批准预期。文档示意不是执行证据，第 11 节为历史日志验证记录，不代表本次通用路径真机验证。

## 1. 自动接入与产物归属

- [conftest.py](../conftest.py) 已通过 `pytest_plugins` 加载插件。在本项目 pytest 配置生效且 item 进入执行协议时自动记录，用例无需导入、初始化、打开或关闭日志。
- 每个 pytest item 各有一个 UTF-8 文件，贯穿 `setup`、`call`、`teardown`。同一函数的每组参数也是独立 item、独立文件。仅收集、导入/收集失败或尚未开始执行的 item 不保证有逐用例日志；会话级错误仍需看 pytest 控制台。
- 默认目录为仓库根下的 [log/](../log/)。`--case-log-dir` 的相对值按 pytest `rootpath` 解析，不按脚本目录解析；绝对值直接使用，目录自动创建。
- Case Number 与文件归属取脚本文件 stem（不含扩展名）。例如 [tests/FCT_Mode-01-001_1.py](../tests/FCT_Mode-01-001_1.py) 的 Case Number 为 `FCT_Mode-01-001_1`，不是从函数名或参数 ID 推断。
- 一个脚本内有多个函数时 stem 相同，必须用日志头的 `Node ID` 区分；参数后缀如 `[value0]` 保留在 Node ID，不拼进日志文件名。

命名规则与**仅作命名示意、不是已有运行产物**的例子：

```text
YYYYmmdd_HHMMSS_microseconds_<文件stem>.log
20261214_160000_123456_FCT_Mode-01-001_1.log
20261214_160000_123789_FCT_Mode-01-001_1.log
```

微秒字段为六位，用于区分连续 item/参数化执行；以独占创建方式打开文件，不覆盖旧文件。当前没有额外的同名碰撞重试：微秒降低重复风险，不是跨进程绝对唯一性保证。单设备仍禁止并行/并发 pytest。

## 2. 每行格式与时间语义

```text
[YYYY-MM-DD HH:MM:SS,mmm] [LEVEL或来源] [phase] 内容
```

- 每个非空行都有主机本地日期与毫秒时间，空白行不写入；多行消息（包括 traceback）拆成独立带前缀的行。同一次写入的多行可共用时间戳。
- `phase` 为 `setup`、`call`、`teardown`；头信息在 setup，最终汇总通常位于 teardown。阶段 START/END 是执行边界，**END 不等于该阶段成功**，以 `Phase result` 为准。
- `INFO`、`WARNING`、`ERROR` 是事件级别；`STDOUT`、`STDERR` 是输出来源；`TRACEBACK` 是异常详情；`CAPTURE` 是报告快照。不要把它们误认为协议字段。
- Python stdout/stderr 的 tee 在接收完整行时记时间；无换行的尾部在 flush 时补写。Python logging 使用 `LogRecord.created` 转为本地时间，记录器名包含在消息内。
- 以上均是**主机侧记录/事件时间，不是硬件采样、总线硬件时间戳或线上的精确收发时刻**。DLL 缓冲、线程调度、子进程批量回传可能使行时间晚于真实动作；毫秒显示精度不等于毫秒测量精度。
- 头中的 `Time zone` 是本机时区名称。异常消息自身可能含 UTC ISO 时间（如 `+00:00`），应保留原值并按时区解释，不能直接与本地显示时间作无转换比较。
- `Phase result` 的 `duration_s` 来自 pytest 阶段报告；`TEST END` 的 `Duration` 来自主机 `perf_counter`，表示该 item 的日志生命周期耗时，含框架开销，不是单次设备响应耗时或严格超时承诺。

## 3. 日志头与敏感信息边界

| 字段 | 内容与限制 |
|---|---|
| `Test Case` / `Case Number` | 记录开始标记、脚本 stem |
| `Node ID` | 完整 pytest 标识，含函数、类（如有）及参数 ID |
| `Script name` | 当前脚本路径 |
| `Case Summary` | 测试对象 docstring 第一行；没有 docstring 时用 item 名，不自动生成需求摘要 |
| `Host` / `OS` | 执行主机名与操作系统 |
| `Python` / `pytest` | 当前运行版本 |
| `Time zone` | 主机本地时区名称 |
| `Start the Test` / `Log file` | 开始提示、实际日志路径 |
| `Lab config` | 配置路径，不是配置全文 |
| `Test Bed` | 仅下述数值白名单字段（存在且类型符合时） |

自动配置摘要仅允许 `device_index`、`lin_channel`、`lin_bitrate`、`can_channel`、`can_bitrate`，值须为 `int`/`float`，排除 `bool`；其他键、字符串和整份 JSON 不自动 dump。通道与设备索引不是稳定硬件身份，波特率按既有配置的 bit/s 解释。配置无法读取/解析时提示 `Lab metadata unavailable; see setup result`，不代替 fixture 的真正错误结论。

**白名单不等于全日志自动脱敏。** tee、logging、异常、traceback 和 snapshot 中已有的内容仍可能带有机密或个人信息。不要打印整份配置、环境变量、凭据、API key、IMEI、SIM PUK 等；也不要把敏感值放进参数 ID/docstring。需留存 SN/原始响应时遵守批准范围、访问控制与对外脱敏要求，不能把生产标识直接放入公开示例。

本机历史参考日志含 IMEI、SIM PUK 等敏感内容，**不得原样复制入文档、模板或提交**。下文只用人工示意字段和离线测试的非敏感固定字符串。现有忽略规则覆盖默认日志目录与 `*.log`；Git 忽略并非访问控制，也不保证移除已经被跟踪或对外上传的产物。

## 4. 步骤、请求、返回与诊断上下文

### 4.1 已实现的记录方式

- 获批准的业务步骤用 `print('Step: ...')` 描述。插件识别去空白后以 `Step:` 或 `Test Step ` 开头的行，追加 item 内递增编号，例如 `Test Step 1: Step: Read approved data`。源消息保留，控制台原始文本不被编号改写。
- stdout/stderr tee 先写回原来的流，再把内容写入日志；是否实时出现在终端仍服从 pytest capture。`-s` 适于实时观察，但不保证捕获所有原生输出。
- 阶段内附加 INFO 级 Python logging handler，只临时为 `GenaraApi.GeneralMethods` 与 `framework.session` 启用 INFO，结束恢复；不降低全局日志阈值，避免改变第三方日志与 `caplog` 行为。其他 logger 按自身有效阈值记录，其过滤器、`propagate=False` 或非 Python 输出仍可阻止记录，不承诺所有库的所有消息都可见。
- 历史 [GenaraApi/GeneralMethods.py](../GenaraApi/GeneralMethods.py) 提供请求尝试、SDK TX/RX 等记录；新 [qa_skills/diagnostic.py](../qa_skills/diagnostic.py) 使用同一 logger 名记录实际执行路径中的 LIN diagnostic TX/RX，输出 NAD、UDS request、完整 response、预算与耗时。**收发应来自实际执行路径，不是插件推断、重发或用例手工伪造。** 通用 TX 日志写在 SDK 调用前，既不证明调用成功，也不证明帧已上总线；SDK 返回也不自动证明 ECU 已接受动作。
- [qa_skills/steps.py](../qa_skills/steps.py) 的 `run_steps` 自动输出 `Step:`、Expected UDS（mode/length）；exchange 输出实际响应，`assert_response` 记录 expected/actual、mode、mask、length。有效步骤无需再手工拼一套收发日志。预检失败或无完整响应时可能没有 actual，必须如实记录异常，不能编造返回。

### 4.2 生成与审核时应保留的上下文

| 类别 | 应记录/解释的内容 | 不能推断的内容 |
|---|---|---|
| 用例上下文 | Node ID、目标/summary、批准的前置状态、配置来源和安全数值字段 | 未记录的固件/模式/设备身份 |
| 步骤 | 动作意图、对应批准步骤、所用公开 API | `Step` 文本不是动作成功证据 |
| 请求 | 实际动作、channel/NAD/DID、请求/SDK TX（路径可提供时） | 不拼裸帧补日志，不假装有未执行的发送 |
| 返回 | 实际 RX、重组结果/长度、异常；按安全策略保留必要字节 | 无响应不等于 ECU 死机，SDK TX 不等于 ECU 收到 |
| 校验 | `label`、批准 `expected` 及来源、`actual`、明确校验范围 | 两次读数一致不证明制造值正确 |
| 时间 | `elapsed_s`、`timeout_s`、阶段 `duration_s`，明确各自范围和单位 | phase 总耗时不是某个请求耗时 |
| 尝试 | 实际 `attempt`、总尝试上限、失败/超时原因 | 不凭等待时间猜尝试次数，不增加外层真机重试 |
| 失败上下文 | phase、异常类型/消息、简短异常链（如存在）、清理错误；完整堆栈按需查看控制台 | 不保证每条异常都有底层 cause，不猜物理根因 |

这些是**记录与审查要求，不是插件已经为每个操作生成的固定结构字段**。已有路径未输出某字段时如实标注“未记录/不可观察”，不得填想象值。旧五个业务 LIN API 的最多两次尝试/共享预算不变；通用 `exchange` 则无自动请求重发，SDK读取0字节仅轮询RX，其他SDK异常失败，cooperative预算包括drain/TX/RX且DLL不可抢占，`run_steps` 每条各给预算。日志不能把新路径写成旧“两次尝试”，也不能根据多帧TX条数推断请求重发。

通用接口返回完整 UDS bytes，负响应原样保留，NRC78默认不等待最终响应；长耗时 routine 可经批准显式使用 `wait_for_final_response=True`，继续接收期间不会重发原请求。不能把“收到响应”当作肯定响应或业务通过。`assert_response` 仅做 exact/prefix/contains/masked 字节匹配，不解释NRC。若预期负响应回显SID与请求不匹配，保留WARNING及原始expected/actual，不改预期、不称其证明该请求被标准拒绝。尤其用户指定 `2E F100 + 00..16` 与 contains `7F22` 的示例，必须保留SID不匹配警告，不解释成标准写入拒绝。

## 5. Capture snapshot 的限制

`capsys`、`capfd`、原生 DLL/FD 输出、native subprocess 等可能绕过 Python tee。插件会在 `pytest_runtest_makereport` 中补入该 phase 报告可用的 stdout/stderr sections，格式标识为：

```text
[2026-12-14 16:00:00,800] [CAPTURE] [call] Captured stdout call (phase-end snapshot; may duplicate live lines)
```

上行是**格式示意**。snapshot 的时间是报告阶段补写时间，**不是其中每条输出的原始事件时间，更不是硬件采样时间**。它可能与实时 tee 重复，包括步骤文本；重复步骤可能再次获得编号，因此不能按编号或相同行数统计物理发送/重试次数。

只补入 pytest 报告里实际存在的内容：被 `readouterr()` 消费、重定向到独立 pipe/文件、使用 `capture_output=True` 却未打印回来的子进程文本等，可能仍不可见。即使子进程结果后来被打印，tee 时间也只是父进程打印时刻。禁止承诺无损捕获或完整原生 I/O 覆盖。

## 6. 阶段结果、失败与收尾

每个可获得的 phase 报告记录 `Phase result: <phase>=<outcome>; duration_s=...`。有异常时写 `Reason` 与 `style="line"` 简短异常链；跳过原因也保留。主日志不保存 long traceback 或逐帧 INFO 详情，分享前仍须审核。

汇总按以下优先级，不以最后一条正文输出判定：

1. 任一已记录 phase 为 failed → `FAIL`，包括 setup 失败和 **call 成功但 teardown 失败**。
2. 无失败但存在 skipped → `SKIP`，`--offline` 导致的硬件 fixture 跳过不算真机通过；设备连接失败或无响应不能当作正常离线跳过。
3. 无失败/跳过且 setup、call、teardown 报告齐全 → `PASS`。
4. 无上述失败/跳过但阶段报告不齐全 → 正常进入收尾时写 `INCOMPLETE`，不得假 PASS。

`xfail`/`xpass` 不在插件中单独解释；保留 pytest 原始 outcome/原因，严格按当前报告规则汇总，不能把此简表当作扩展的预期失败策略。

文件独占创建后按时间顺序持续追加记录，不是每次覆盖；每次写入后 flush（不等于 fsync/断电落盘保证）。正常收尾写 `Status <stem>: ...` 与 `TEST END; Duration: ...`，关闭后控制台输出 `[Case Log] <path>`。强杀、断电、中断、文件系统错误等不保证执行完 finally 或写出 `TEST END`/定位提示；缺尾部时应结合控制台调查，不能补写“已通过”。

## 7. 完整格式示意：不是实际硬件结果

下面时间、主机名、路径与数据均为**人工构造的历史格式示意**，不是执行记录、不是 FCT 用例的实际步骤，也没有证明任何硬件 PASS。当前真实主日志仅写简短异常链，标签以本文开头的更新规则为准。示意中的函数/参数仅用于说明 Node ID 归属。

```text
[2026-12-14 16:00:00,123] [INFO] [setup] Test Case
[2026-12-14 16:00:00,123] [INFO] [setup] Case Number: FCT_Mode-01-001_1
[2026-12-14 16:00:00,123] [INFO] [setup] Node ID: tests/FCT_Mode-01-001_1.py::test_example[value0]
[2026-12-14 16:00:00,123] [INFO] [setup] Script name: <root>/tests/FCT_Mode-01-001_1.py
[2026-12-14 16:00:00,123] [INFO] [setup] Case Summary: Illustrative approved comparison
[2026-12-14 16:00:00,123] [INFO] [setup] Host: EXAMPLE-HOST; OS: Windows
[2026-12-14 16:00:00,123] [INFO] [setup] Python: <runtime version>; pytest: <runtime version>
[2026-12-14 16:00:00,123] [INFO] [setup] Time zone: <host-local zone>
[2026-12-14 16:00:00,123] [INFO] [setup] Start the Test; timestamps are host-local event times
[2026-12-14 16:00:00,123] [INFO] [setup] Log file: <root>/log/20261214_160000_123456_FCT_Mode-01-001_1.log
[2026-12-14 16:00:00,124] [INFO] [setup] Lab config: <approved lab config path>
[2026-12-14 16:00:00,124] [INFO] [setup] Test Bed: device_index=0
[2026-12-14 16:00:00,124] [INFO] [setup] Test Bed: lin_channel=0
[2026-12-14 16:00:00,124] [INFO] [setup] Test Bed: lin_bitrate=19200
[2026-12-14 16:00:00,125] [INFO] [setup] Test phase START: setup
[2026-12-14 16:00:00,130] [INFO] [setup] Test phase END: setup
[2026-12-14 16:00:00,130] [INFO] [setup] Phase result: setup=PASSED; duration_s=0.005000
[2026-12-14 16:00:00,131] [INFO] [call] Test phase START: call
[2026-12-14 16:00:00,132] [STDOUT] [call] Test Step 1: Step: Compare approved value
[2026-12-14 16:00:00,133] [INFO] [call] Test phase END: call
[2026-12-14 16:00:00,134] [ERROR] [call] Phase result: call=FAILED; duration_s=0.003000
[2026-12-14 16:00:00,134] [ERROR] [call] Reason: device=assertion; action=assert_equal; reason=Illustrative value; expected=b'approved'; actual=b'wrong'
[2026-12-14 16:00:00,134] [TRACEBACK] [call] E   qa_skills.errors.QaSkillError: <illustrative mismatch detail>
[2026-12-14 16:00:00,135] [INFO] [teardown] Test phase START: teardown
[2026-12-14 16:00:00,136] [INFO] [teardown] Test phase END: teardown
[2026-12-14 16:00:00,136] [INFO] [teardown] Phase result: teardown=PASSED; duration_s=0.001000
[2026-12-14 16:00:00,137] [INFO] [teardown] Status FCT_Mode-01-001_1: FAIL
[2026-12-14 16:00:00,137] [INFO] [teardown] TEST END; Duration: 0.014 s
```

实际顺序以插件为准：phase END 在该 phase 的 makereport 记录前，随后记录 `Phase result` 和可用的 `Reason`/`TRACEBACK`。不能用人工示意替代原始日志取证。

## 8. 真实失败内容：观察结果与猜测分开

以下固定消息来自 [unit_tests/test_case_logging.py](../unit_tests/test_case_logging.py) 的 pytester 子进程故意制造的失败，用于检查日志行为，不是雷达故障。运行产物可被清理，不是必须提交的文档依赖。

以下为对应的非敏感失败消息形式，时间由每次运行产生，省略其他 traceback 内容：

```text
qa_skills.errors.QaSkillError: device=assertion; action=assert_equal; reason=Device SN; expected=b'approved'; actual=b'wrong'; when=<UTC event time>
RuntimeError: device connection failed
RuntimeError: device cleanup failed
```

| 可观察事实 | 能说明什么 | 不能当作已证实的原因 |
|---|---|---|
| `expected=b'approved'` / `actual=b'wrong'`，`QaSkillError` | 固定离线值比较不等，断言路径失败；这两串不是合法制造 SN 样本 | 真实 SN 写错、器件损坏、制造数据库错误 |
| `RuntimeError: device connection failed`，setup 位置 | fake fixture 显式抛出连接错误，setup 失败 | USB 断线、驱动不兼容、供电异常 |
| `RuntimeError: device cleanup failed`，teardown 位置 | fake fixture 清理抛异常，必须汇总 FAIL，正文正常不覆盖清理失败 | 真机已恢复/未恢复、硬件损坏 |

外层离线检查可能因为成功验证这些预期失败而被 pytest 判为通过；内层失败 item 仍是失败，不能混淆 Node ID 与进程层级。旧日志中的伪造 `LIN Send/Receive` 文本也是测试输入，不是硬件证据。

真机若出现 `NO COMPLETE RESPONSE`、超时或负响应，只陈述实际收到/未收到的内容、attempt、预算、异常与对应 phase；接线、模式、NAD、供电等只能列为**待排查假设**，需额外证据确认。不得为了写“根因”而新增未批准设备动作。

## 9. 生成模板的日志写法

生成器遵循 [生成指南](SKILL_GENERATOR_GUIDE.md) 的通用诊断 profile 或旧只读SN兼容 profile。新的推荐核心包为 [SKILLS.md](../SKILLS.md)、本生成指南、本文，以及 [templates/lin_diagnostic_case.py](../templates/lin_diagnostic_case.py)、[templates/lin_diagnostic_input.example.json](../templates/lin_diagnostic_input.example.json)。种子读取 `--lin-case-file`，省略时使用配套示例；示例含写请求，不是只读demo。旧 [templates/lin_readonly_case.py](../templates/lin_readonly_case.py) 保留可选兼容。

**日志由插件自动接入；只为尚未由执行器输出的获批准步骤增加 `print('Step: ...')`，不为日志增加设备动作、不修改批准预期、不初始化日志、不吞异常。** 通用 `run_steps` 已自动打印步骤及预期，exchange与断言提供actual；不重复拼日志假冒硬件I/O。

通用模板及独立写SN示例不读取授权CLI、不传 `allow_state_change`，使用API默认True，允许任意符合契约的SID。Python API保留bool兼容，显式False限制非0x22请求，用于只读限制而非审批；JSON不允许该字段，schema不变，不承担运行策略。硬件fixture默认连接真机，`--offline` 显式跳过；仍须人工供电接线、风险审核和单设备串行。UDS请求只含UDS、不含3C/3D/NAD/PCI，使用自动SF（最多6bytes）或MF（FF5bytes、CF最多6bytes）；该路径不是raw-frame。普通LIN帧须经 `lin.send_frame` / `lin.read_frame`，日志使用底层驱动的 LIN TX/RX 记录，不能把帧payload标成UDS或把调用成功写成ECU通过。仍无任意raw-frame注入、自动电源/CAN/串口或完整刷机接口。日志规范及API默认值不授权任何新状态变更。

`run_steps` 全量预检后才由执行器I/O（不覆盖fixture前置连接/清队列），每条独立预算、失败即停，无自动清理/回滚/变量替换。不得在日志中声称末尾恢复步骤必定运行或设备已恢复；获批的额外清理也必须以实际结果为准。标准协议与旧003专用路径独立，不能以日志格式相同声称已验证路径等价。

下例仅展示如何在既有已审核的两次只读 SN 稳定性流程中放置步骤文本；不是独立可运行测试，也不代表运行通过。`lin_bus`、`nad`、`timeout_s` 来自现有 fixture/配置验证区，既有其他断言和可选批准 SN 比较继续保留：

```python
# TEST BODY: Keep the approved reads and checks unchanged.
print('Step: Read SN for the stability baseline')
first = lin.read_sn(lin_bus, nad=nad, timeout_s=timeout_s)
print('Step: Read SN again for the approved stability comparison')
second = lin.read_sn(lin_bus, nad=nad, timeout_s=timeout_s)
print('Step: Compare the complete SN bytes for stability')
asserts.assert_equal(second.data, first.data, label="SN stability")
```

不手写 `PASS`、`TEST END`、编号器、时间戳文件 handler 或上传逻辑。失败让异常自然传播给 pytest；有获批准的清理仍照既有 `finally` 执行，不用 `except: print(...)` 掩盖失败。两次成功读取只是稳定性检查，第一读失败不得追加外层重试。不得打印配置全文或从私人参考日志复制设备标识。

## 10. 定位日志、命令与 Runner 边界

以下是供人工按需复现的 PowerShell 命令，在仓库根目录使用项目解释器。纯unit_tests使用fake/mock，无需 `--offline` 也不连接真机；可追加该开关显式跳过硬件fixture。无参数pytest会收集业务硬件测试，必须指定目标文件或unit_tests目录。仅运行离线日志专项检查：

```powershell
& '.\.venv-run\Scripts\python.exe' -m pytest unit_tests/test_case_logging.py -v -s -o addopts= --case-log-dir log
```

指定另一日志目录并生成 JUnit 的离线示例：

```powershell
& '.\.venv-run\Scripts\python.exe' -m pytest unit_tests/test_case_logging.py -v -s -o addopts= --case-log-dir logs --junitxml=log/case_logging.xml
```

`-s` 只控制 pytest capture，不改变默认硬件连接或替代风险审核。若另行批准执行 [tests/FCT_Mode-01-001_1.py](../tests/FCT_Mode-01-001_1.py)，也可使用 `-v -s --case-log-dir log` 定位日志；该旧例不能当所选只读 SN 模板，本规范不授权执行、写入或模式切换。

- 正常收尾在控制台搜索 `[Case Log]`，按路径打开文件；同时核对头中的 Node ID 和最终各 phase 结果。
- 插件将 `("case_log", <path>)` 追加到 item 的 `user_properties`，供启用 JUnit 的 pytest 写入 testcase properties。仅记录路径，不嵌入日志内容；不使用 `--junitxml` 就没有这份 XML。换机查看还需自行保留/搬运产物。
- [automation_runner.py](../automation_runner.py) **目前仍捕获并回传 console 文本**；新增逐用例日志没有自动上传平台附件/产物的接口。控制台定位提示和 JUnit 路径都不等于平台已经收到日志文件，Runner 的文本截断也不等于本地文件完整展示。
- 默认日志目录、报告及 `*.log` 已由 [.gitignore](../.gitignore) 忽略；自定义目录中的其他类型文件仍须核对规则。共享前人工审核脱敏，不强制加入 Git。

## 11. 历史日志验证记录与本次通用路径边界

以下保留2026-12-14既有日志功能验证记录，**仅对应当日执行范围，不外推为通用路径真机验证**：

- 完整离线回归 **168 passed in 27.03s**，包含新增 4 个日志集成场景；内层故意构造的失败、前置失败、清理失败和跳过均被外层正确验证。
- 两个只读真机用例 **2 passed in 0.70s**，没有写 SN 或切换模式。已检查真实日志包含逐帧 TX/RX 的毫秒时间、完整 UDS、多帧重组、步骤、期望、校验、阶段及收尾。
- 真机日志命名实例为 `20261214_152043_392433_test_lin_skill_demo.log` 与 `20261214_152043_742223_test_sn_stability.log`，位于默认日志目录；运行产物不纳入 Git。
- 没有执行原 001_1 或 008 的写请求；不能将只读 demo 通过扩大为全部 FCT 硬件回归通过。
- 失败日志与采集模式兼容性由离线 mock 验证，不为制造失败而对真机发送错误命令。平台文件上传不在本轮实现范围。

2026-12-14 历史完整离线回归230项通过，其中当时新 `lin.exchange`、`asserts.assert_response`、`run_steps`、真实JSON/种子、独立脚本及当时的确认开关共62项覆盖；62仅为当日历史范围。

2026-12-15 最新完整离线回归 **232 passed in 29.46s，无警告**，通过 VS Code Validate LIN Skills offline 完成。fake 集成验证默认连接及 `--offline` 跳过时无设备构造/无 I/O；直接 API 默认允许 SID 0x2E/0x10，False 阻止；真实模板及独立生成脚本已使用 fake 验证。没有通用路径真机通过结论；生成完成、打印PASS、旧只读demo通过或fake/mock成功均不能替代新路径真机验证。
