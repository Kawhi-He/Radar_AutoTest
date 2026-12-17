# LIN Skill 封装盘点（实施前基线）

盘点日期：2026-12-14。Author: Kawhi.He。

> 本文保留实施前事实与最初建议，便于追溯；“本轮”指当时的交付基线。当时未公开负响应/任意诊断/持久化写入API，demo采用不切模式的纯读取流程；不是现行能力限制。当前通用接口允许符合契约的任意UDS/写SN/负响应字节匹配，以 [SKILLS.md](../SKILLS.md) 为准。

现行运行契约（2026-12-15）：硬件fixture默认连接真机，`--offline` 显式跳过；纯unit_tests无需开关仍fake/mock无真机。无参数pytest会收集业务硬件测试，须指定目标文件；离线 `pytest unit_tests -q -o addopts=` 可追加 `--offline`。`lin.exchange`/`run_steps` 的 `allow_state_change` bool默认True允许任意符合契约的SID，显式False限制非0x22请求，仅用于只读限制而非审批。模板及独立写SN示例不读取授权CLI、不传该参数；JSON不允许该字段，schema不变，不承担运行策略。人工供电接线、风险审核、单设备串行及格式/超时/断言预检仍保留。

运行策略实现与 VS Code 任务已同步，旧授权 CLI 已移除；2026-12-15 Validate LIN Skills offline 完成 **232 passed in 29.46s，无警告**，覆盖 fake 默认连接/离线无设备构造与无 I/O、API 默认允许 SID 0x2E/0x10 与 False 限制、真实模板及独立脚本。本次未执行真机、未部署平台。

## 1. 基线与范围

- 以当前工作区根目录下的 tests、conftest.py、framework、GenaraApi、config.json、unit_tests 为准；repo-cache 是缓存副本，不重复计数。
- 当前分支为 master，但 origin 为 Gerrit 的 Radar_Auto_Test，不是任务书给出的内网 GitLab Radar。没有自动拉取、切换或覆盖工作区。
- 多数工程文件在当前 Git 中显示为未跟踪文件，不能将当前目录直接视为已提交的 master 基线。
- 实际只有 14 个 FCT 脚本，不是 22 个：001、001_1、002、003、004、005、006、008、009、011、013、015、018、019。
- 若以 001～022 为目标，缺少 007、010、012、014、016、017、020、021、022；001_1 为额外脚本。
- 004、006、011、019 文件名含 NRC暂不支持测试，但仍执行真实断言，不能当作自动跳过或已通过。
- 用户本轮明确缩小为 LIN-only + demo + 生成模板 + 详细说明；不实现无驱动依据的电源、CAN、串口 Skill，也不生成空模块充数。
- 2026-12-14 盘点阶段未修改现有 FCT、fixture 或协议实现，也没有新增硬件执行；现行策略更新见本文开头。

## 2. 硬件操作调用点

下表行号指盘点时的源码；使用脚本数按不同文件去重，不是调用次数。

| API | 调用次数 | 使用 FCT 脚本数 |
|---|---:|---:|
| lin_uds_send_and_check | 22 | 14 |
| lin_uds_send_and_receive | 6 | 4 |
| lin_bus.device.lin_uds_request | 4 | 3 |
| 合计 | 32 | 14（去重） |

| 文件 / 行号 | 调用方式 | 此 API 使用脚本数 | 实际动作 |
|---|---|---:|---|
| [001:21](../tests/FCT_Mode-01-001.py#L21) | lin_uds_send_and_check | 14 | FCT 进入校验 |
| [001_1:18](../tests/FCT_Mode-01-001_1.py#L18) | lin_uds_send_and_check | 14 | 进入客户模式 |
| [001_1:31](../tests/FCT_Mode-01-001_1.py#L31) | lin_uds_send_and_receive | 4 | 读取当前 SN |
| [001_1:51](../tests/FCT_Mode-01-001_1.py#L51) | lin_bus.device.lin_uds_request | 3 | 使用本次原 SN 验证拒写 |
| [002:21](../tests/FCT_Mode-01-002.py#L21) | lin_uds_send_and_check | 14 | 无效 FCT 进入条件的否定响应 |
| [003:19](../tests/FCT_Mode-01-003.py#L19) | lin_uds_send_and_check | 14 | 读取软件版本 F195 |
| [004:20](../tests/FCT_Mode-01-004_NRC暂不支持测试.py#L20) | lin_uds_send_and_check | 14 | 进入 FCT 模式 |
| [004:34](../tests/FCT_Mode-01-004_NRC暂不支持测试.py#L34) | lin_uds_send_and_check | 14 | F196 否定响应 |
| [005:19](../tests/FCT_Mode-01-005.py#L19) | lin_uds_send_and_check | 14 | 进入 FCT 模式 |
| [005:32](../tests/FCT_Mode-01-005.py#L32) | lin_uds_send_and_receive | 4 | 读取硬件版本 F193 |
| [006:20](../tests/FCT_Mode-01-006_NRC暂不支持测试.py#L20) | lin_uds_send_and_check | 14 | 进入 FCT 模式 |
| [006:33](../tests/FCT_Mode-01-006_NRC暂不支持测试.py#L33) | lin_uds_send_and_check | 14 | 版本请求否定响应 |
| [008:24](../tests/FCT_Mode-01-008.py#L24) | lin_uds_send_and_check | 14 | 进入 FCT 模式 |
| [008:36](../tests/FCT_Mode-01-008.py#L36) | lin_uds_send_and_receive | 4 | 保存当前原 SN |
| [008:61](../tests/FCT_Mode-01-008.py#L61) | lin_bus.device.lin_uds_request | 3 | 写随机测试 SN（持久化副作用） |
| [008:72](../tests/FCT_Mode-01-008.py#L72) | lin_uds_send_and_receive | 4 | 测试 SN 读回 |
| [008:93](../tests/FCT_Mode-01-008.py#L93) | lin_bus.device.lin_uds_request | 3 | finally 恢复原 SN |
| [008:103](../tests/FCT_Mode-01-008.py#L103) | lin_uds_send_and_receive | 4 | 恢复后读回核对 |
| [009:18](../tests/FCT_Mode-01-009.py#L18) | lin_uds_send_and_check | 14 | 进入客户模式 |
| [009:30](../tests/FCT_Mode-01-009.py#L30) | lin_uds_send_and_receive | 4 | 保存当前原 SN |
| [009:51](../tests/FCT_Mode-01-009.py#L51) | lin_bus.device.lin_uds_request | 3 | 使用本次原 SN 验证拒写 |
| [011:20](../tests/FCT_Mode-01-011_NRC暂不支持测试.py#L20) | lin_uds_send_and_check | 14 | 进入 FCT 模式 |
| [011:33](../tests/FCT_Mode-01-011_NRC暂不支持测试.py#L33) | lin_uds_send_and_check | 14 | 请求否定响应 |
| [013:19](../tests/FCT_Mode-01-013.py#L19) | lin_uds_send_and_check | 14 | 进入 FCT 模式 |
| [013:33](../tests/FCT_Mode-01-013.py#L33) | lin_uds_send_and_check | 14 | 请求及其预期响应 |
| [015:19](../tests/FCT_Mode-01-015.py#L19) | lin_uds_send_and_check | 14 | 进入 FCT 模式 |
| [015:32](../tests/FCT_Mode-01-015.py#L32) | lin_uds_send_and_check | 14 | 请求及其预期响应 |
| [018:19](../tests/FCT_Mode-01-018.py#L19) | lin_uds_send_and_check | 14 | 准备：进入 FCT 模式 |
| [018:32](../tests/FCT_Mode-01-018.py#L32) | lin_uds_send_and_check | 14 | 正文：模式切换 |
| [018:45](../tests/FCT_Mode-01-018.py#L45) | lin_uds_send_and_check | 14 | 清理：重新进入 FCT 模式 |
| [019:20](../tests/FCT_Mode-01-019_NRC暂不支持测试.py#L20) | lin_uds_send_and_check | 14 | 进入 FCT 模式 |
| [019:34](../tests/FCT_Mode-01-019_NRC暂不支持测试.py#L34) | lin_uds_send_and_check | 14 | 错误长度请求的否定响应 |

## 3. 公共生命周期与配置

| 入口 | 位置 | 行为 |
|---|---|---|
| lab_config | [conftest.py](../conftest.py#L29) | 加载 --lab-config 指定的 JSON，默认根目录 config.json |
| device_session | [conftest.py](../conftest.py#L36) | session 级 UTA0504 + DeviceSession；现行默认连接真机，--offline 显式跳过硬件fixture（行号为盘点时基线） |
| lin_bus | [conftest.py](../conftest.py#L51) | 用例级复用 DeviceSession，用例前后清接收队列；不切换业务模式 |
| connect | [framework/session.py](../framework/session.py#L16) | 打开设备、初始化 LIN 主模式 |
| drain_lin | [framework/session.py](../framework/session.py#L43) | 每轮最多 100 帧，最多 10 轮；首轮不足 100 帧即返回；失败标记 unhealthy |
| close | [framework/session.py](../framework/session.py#L33) | 会话结束关闭设备 |

实际配置字段：device_index=0（SDK 枚举索引，非稳定设备序列号）、dll_dir=null（驱动默认路径）、lin_channel=0（零起始）、lin_bitrate=19200（bit/s）。

- 所有 FCT 均使用 lin_bus / lab_config；CAN fixture 没有被 FCT 使用。
- 现有框架单会话、单 LIN 通道，不支持 pytest 并行；本次不扩大为多设备管理。
- 多数用例从各自 fct_mode_01_xxx 小节读取整数 NAD，默认 111（0x6F）。字符串 "0x6F" 不能直接给当前 int(value) 解析方式。
- diagnostic_timeout_ms 和 003 小节的部分配置存在，但旧公共 LIN 收发方法并未读取它们；不能把配置字段存在写成已生效。
- config.json 当前没有任务书提到的 test_version。

## 4. 当前两条不同的 LIN 通信路径

### 路径 A：已用于所有 FCT 的公共收发方法

[GenaraApi/GeneralMethods.py](../GenaraApi/GeneralMethods.py#L30) 的 lin_uds_send_and_check / lin_uds_send_and_receive 调用内部 _lin_uds_exchange，复用 lin_write / lin_read 及现有多帧重组。

- check 返回 bool；receive 成功返回完整 UDS bytes，失败返回 None。
- 旧 expected_response 比较的是原始 LIN 响应帧拼接数据的前缀，不是返回的 UDS bytes 前缀；不能混用。
- raw_frame=True 时请求必须恰好 8 字节且首字节为 NAD。
- raw_frame=False 有现有项目专用发送格式；003 使用它。不能未经验证改为 SDK UDS 路径并声称行为等价。
- _lin_uds_exchange 最多发送 2 次，每次响应窗口硬编码 1.2 秒，并每轮休眠 0.015 秒；底层 SDK 调用耗时另计。
- 旧公共方法没有 timeout 参数，无法仅在外面加 timeout_s 就保证端到端超时。下一步设计需明确：经确认向兼容入口增加可选超时控制，或限制新 API 的超时承诺。不能伪装成可抢占原生调用的硬超时。
- 完整响应去除 NAD、PCI 和尾部填充后返回。SN 是 23 字节，不保证 ASCII；软件版本含二进制尾部，不能盲目将全部数据 UTF-8 解码。

### 路径 B：SDK UDS 收发

[UTA0504.lin_uds_request](../GenaraApi/GeneralMethods.py#L506) 用于 001_1 / 008 / 009 的 SN 写入：输入不含 NAD / PCI / 填充的 UDS bytes，返回完整 UDS bytes。

- timeout_ms 只传给 SDK 响应等待，发送调用没有可抢占超时保证。
- 否定响应本身属于成功完成的通信，须根据用例预期判断，不能一律作为通信错误。
- 本次 Skill 对外统一秒，内部再转换；异常统一 QaSkillError，包含设备、动作、原因，并保留异常链。

## 5. 可封装范围与 demo 安全边界

| 能力 | FCT 实际使用 | 本轮处理 |
|---|---|---|
| LIN 诊断收发 / 单多帧响应 | 是 | 纳入 |
| 模式切换 | 是 | 作为显式业务步骤，不藏进 fixture |
| SN / 软件版本 / 硬件版本读取 | 是 | 优先纳入；返回结构描述原始数据与可选文本 |
| 否定响应校验 | 是 | 纳入，区分通信失败与预期拒绝 |
| 随机 SN 写入 / 恢复 | 仅 008 | demo 不执行，不自动批量回归 |
| CAN | 仅驱动和 fixture 支持，FCT 未用 | 不纳入 |
| 程控电源 / 串口 | FCT 未用，未发现业务驱动 | 不纳入；上电保持人工前置 |
| LIN 固件升级 | 独立 Upgrade_test，不属于 FCT 范例集 | 不纳入 |

推荐 demo：复用既有 fixture，读取当前 SN（单多帧重组验证），必要时显式进入客户模式；不写 SN、不升级、不控制电源。模式切换有状态副作用，若需要执行必须在 demo 契约中写明。

现有 001_1 不是“纯只读”用例：虽然使用原 SN，仍确实发出写请求；不能拿它替代只读 demo 的安全承诺。

## 6. 后续拟交付（设计确认后实现）

1. 最小 qa_skills 包：统一出口、QaSkillError、LIN 业务能力及需要的响应校验；不创建电源/CAN/串口空实现。
2. 根目录 SKILLS.md：逐 API 参数、返回、行为、阻塞、示例、已知坑；fixture、配置、单位、负响应、日志和安全约束。
3. 不依赖驱动源码的完整 pytest 生成模板：合法命名/marker、显式准备/正文/清理、配置读取；当时选定的SN demo只读，不代表现行通用API默认只读。
4. 供生成系统直接输入的规则文档：API 白名单、输入约束、缺少预期不得猜测、禁止直调驱动、禁止自动写 SN/升级/循环真机重试。
5. 最小 mock 单测和使用同一模板的可执行 demo；先 mock 后仅执行明确选中的 LIN demo。

不承诺“22 条全部通过”：当前仅有 14 条、其中有未支持 NRC 用例，且 008 会改 SN。本轮验收为新增单测 + 只读 LIN demo，通过后报告实际结果，不以跳过代替通过。

## 7. 待确认

- 是否以当前工作区这 14 条 FCT 为唯一盘点基线（不自动访问任务书 GitLab）？
- 是否按当时 LIN-only 范围交付，SKILLS.md 放根目录，所选demo只读、不改原 FCT？（历史待确认项，不是现行通用API默认策略。）
- LIN 硬件沿用现有 UTA0504、device_index=0、lin_channel=0、19200 bit/s、NAD=111；不引入电源和串口配置，是否正确？

下一步先提交 API 签名与超时兼容方案供确认，然后编码。
