# 平台自动生成测试代码：接入清单

Author: Kawhi.He。文档契约更新日期：2026-12-21；历史验证日期保持不变。

> 2026-12-15：运行策略实现与 VS Code 任务已同步，旧授权 CLI 已移除；Validate LIN Skills offline 完成 **232 passed in 29.46s，无警告**。本次未执行真机、未部署平台；本地离线通过不代表平台发布完成。

历史核对提交 `af91a3f9e1e52459a13854d99672ec7a88a716ae` 仅作为旧实现基线，不代表包含当前通用诊断接口、模板或文档修订；发布时须记录完整实际提交SHA，未提交内容另记快照及哈希。当前清单以工作区公开实现为依据，并保留平台版本读取层级与QA_RUN_ID限制。工程提供Skill、数据驱动执行器及运行框架，**不等于已部署自动生成服务、自动审核系统或完整刷机工具**。

## 1. 给生成 AI 的材料

| 优先级 | 材料 | 平台中的用途 |
|---|---|---|
| 必需 | [docs/SKILL_GENERATOR_GUIDE.md](SKILL_GENERATOR_GUIDE.md) | 第 2 节作为系统规则；其余作为输入验证与拒绝规则 |
| 必需 | [SKILLS.md](../SKILLS.md) | 当前 API、fixture、数据、错误与超时契约 |
| 必需 | [docs/TEST_LOGGING.md](TEST_LOGGING.md) | 步骤、预期、实测、失败与自动日志要求 |
| 必需 | [templates/lin_diagnostic_case.py](../templates/lin_diagnostic_case.py) | 通用可执行种子；读取JSON并调用run_steps使用默认值，不读取授权CLI、不传allow_state_change |
| 必需 | [templates/lin_diagnostic_input.example.json](../templates/lin_diagnostic_input.example.json) | 通用请求/匹配数据示例，不是lab配置或硬件执行授权 |
| 必需（执行端） | [conftest.py](../conftest.py)、[tests/conftest.py](../tests/conftest.py) 与 [tests/projects/kick/protocol/conftest.py](../tests/projects/kick/protocol/conftest.py) | LIN 激活后台任务与领科/FCT 协议用例的统一预热入口 |
| 可选兼容 | [templates/lin_readonly_case.py](../templates/lin_readonly_case.py) | 旧只读SN可执行种子，不是任意业务模板引擎 |
| 可选兼容 | [templates/lin_readonly_input.example.json](../templates/lin_readonly_input.example.json) | 旧SN profile需求示例，不可直接作为lab配置 |
| 可选兼容 | [examples/generated/test_sn_stability.py](../examples/generated/test_sn_stability.py) | 已按旧文档生成的SN范例，不证明新通用路径通过 |
| 按需 | [tests/test_platform_version.py](../tests/test_platform_version.py) | 无硬件读取平台测试版本的范例 |
| 电流/电压测试 | [docs/ELECTRICAL_METER_SKILL.md](ELECTRICAL_METER_SKILL.md) | SUI-201只读 `>>GetVal` 查询、平台 `meterComPort` 参数及协议限制 |

前三份文档与两份新通用模板组成推荐生成核心包，完整示例入口为 [examples/generated/test_lin_sn_write_negative.py](../examples/generated/test_lin_sn_write_negative.py)。生成的领科 LIN 测试必须声明 `lin_activation`；该 fixture 执行 [Kick 激活调度](../framework/kick_lin_activation.py)：循环 LDF `FM_Normal_LHZCU_LIN8` 六个槽，将 `KickSnsrDetnEnb_l` 置 ON，按10ms槽间隔运行并预热10秒，测试期间保持激活。平台执行包必须同步两层 conftest、调度实现、LIN Skill、模板和文档；不需要额外的本地 `kick_lin_activation_frames` 配置。无需向模型暴露驱动/SDK 源码、真实 Runner 配置、API key 或生产 SN。fixture 契约已在公共文档说明；执行端仍必须保留实际实现。历史盘点文档不是当前能力白名单。

## 2. 每次生成请求还必须提供什么

- 用例标识、目标/摘要：明确是格式、稳定性，还是批准值的精确正确性。
- 人工确认的前置条件、逐步动作和每步预期、明确后置/清理要求。
- 选择通用诊断或兼容旧SN profile，以及本次允许的公开API集合。经审核可用 `lin.exchange` 传任意UDS（包括写SN）并用 `asserts.assert_response` 匹配负响应字节；模式/写入等状态变更须单独审核及明确后置风险计划，输入布尔值不代替审批。
- **Kick LIN UDS 必须覆盖通用默认值：**显式将 NAD 设为 `0x7F`（JSON 中写数值 `127`），并在生成代码中对 `lin.exchange`、`run_steps` 或旧业务诊断 API 显式传入该 NAD。诊断请求 PID `0x3C`、响应 PID `0x3D` 已由实现固定管理，不属于 UDS 请求字节，不能拼进 `request_hex`。普通 LIN 帧用例不应用该 UDS 地址规则。
- 通信参数：NAD、秒单位预算；省略时只接受明确的默认值 111/3.0。
- 预期字节、匹配mode及可追溯来源；prefix/contains不等于完整业务正确。旧业务值区SN为23bytes、软件版本64bytes、硬件版本3bytes，通用接口返回完整UDS而非值区。缺必要预期返回 `NEEDS_INPUT`，不以读数自证正确。
- 参数落地方式：通用模板通过 `--lin-case-file` 读取JSON，省略时使用配套示例；从中绑定steps/nad/timeout_s。旧SN仍只读lab配置的 `skills_readonly`，非默认通信值/批准SN需显式映射。平台需求JSON不能直接传作lab配置，也不能授权执行。
- 输出目标：新测试脚本位置、命名及平台可接受的交付格式；结构化返回 `status/scope/missing/unsupported/warnings/code`，只有 `READY_FOR_REVIEW` 附代码，不代表执行通过。

通用公开签名：

- `lin.exchange(lin_bus: object, request: bytes, *, nad: int = 111, timeout_s: float = 3.0, allow_state_change: bool = True) -> bytes`。
- `asserts.assert_response(actual: bytes, expected: bytes, *, mode: str = "exact", mask: bytes = None, length: int = None, label: str = "UDS response") -> None`，支持exact/prefix/contains/masked。
- `qa_skills.run_steps(lin_bus: object, steps: list, *, nad: int = 111, timeout_s: float = 3.0, allow_state_change: bool = True) -> dict`。

步骤仅接受name/request_hex/expect/save_as，expect仅mode/value_hex/mask_hex/length（mode/value_hex必填）；全组预检后才由执行器I/O，fixture可能已先连接/清队列。每条独立预算、失败即停；返回save_as对应的完整UDS bytes，无自动清理/回滚/变量替换。请求仅UDS、不含3C/3D/NAD/PCI，长度1..4095bytes，自动SF最多6bytes、MF首帧5bytes/后续每帧最多6bytes；不是raw-frame接口，标准路径与旧003专用路径独立。

`allow_state_change` 保留bool兼容，默认True允许任意符合契约的SID；显式False限制非0x22请求，仅用于只读限制，不是审批或权限系统。通用模板及独立写SN示例不读取授权CLI、不传该参数，使用默认值；JSON不允许该字段，schema不变，不承担运行策略。默认允许不代替人工风险审核，也不取消格式、超时与断言预检。负响应原样返回，NRC78默认不等待最终响应；对规范确认的长耗时routine，可在单个 `lin.exchange` 调用显式设置 `wait_for_final_response=True`，在同一预算内只轮询响应、不重发请求。SDK读取0字节仅轮询RX，其他SDK异常失败，cooperative预算含drain/TX/RX、DLL不可抢占。旧业务API才保留最多两次共享预算/每轮窗口至多1.2s，不能混用。

任意raw-frame注入、LIN break控制、自动电源、CAN、任意串口协议及完整刷机编排等未实现能力返回 `UNSUPPORTED`；普通LIN单帧使用 `lin.send_frame` / `lin.read_frame` 的受限Skill API，不能绕过并直调驱动。只读电流/电压测量限用 [Electrical Meter Skill](ELECTRICAL_METER_SKILL.md) 的 `>>GetVal` 公开API。平台任务须下发字符串参数 `params.meterComPort`（例如 `COM54`）。附件中的寄存器写入、改波特率/地址、清电量等不属于该Skill；生成器不得调用。不能因是写SN、任意UDS或NRC字节匹配而一律拒绝。示例读22F100匹配prefix62F1，写2EF100+00..16共23字节数据匹配contains7F22，详见 [生成指南](SKILL_GENERATOR_GUIDE.md)：写请求需要人工风险审核及明确前后置计划，原始预期回显SID不符必须WARNING，不修正、不解释成标准写入拒绝。

## 3. 平台版本与设备版本必须分开

- `platform_version` 返回 `(version, source)`；优先 `QA_VERSION` → `QA_PARAMS_FILE` 的 `params.version` → `QA_PARAMS` 的顶层 `version`。
- 非空 `QA_RUN_ID` 表示平台任务；当前任务没有版本就返回空，不使用旧 lab 配置。只有无 `QA_RUN_ID` 的本地运行可读取 lab 配置**顶层** `test_version`，不支持 `skills_readonly.test_version`。
- 指定但不可读/格式错误/类型不符的输入报错，不静默兜底。用例按目标检查缺失，不填假版本。
- 平台测试版本是任务参数，不是 `read_software_version().data` 的自动预期；跨两者比较必须先批准编码/映射规则。
- 只读 SN 种子不依赖平台版本是正常职责边界；纯平台参数测试不需要 `lin_bus`、硬件 markers 或 `--offline`。

## 4. 测试机部署包（不是模型知识包）

测试机应拉取完整对应版本仓库，保留 [qa_skills/](../qa_skills/)、[framework/](../framework/)、[GenaraApi/](../GenaraApi/)、[sdk/](../sdk/)、[根 conftest.py](../conftest.py)、[tests/conftest.py](../tests/conftest.py)、[领科协议目录夹具](../tests/projects/kick/protocol/conftest.py)、[pytest.ini](../pytest.ini)、[requirements.txt](../requirements.txt)、模板和获审核的测试脚本。激活调度为版本化的 LDF 实现，不要求额外提交实验室激活帧配置。

按 [README.md](../README.md) 创建本机 Python 环境、安装依赖与厂商 USB 驱动，提供本机 lab 配置及 Runner 凭据。凭据、环境、运行时参数和日志不入库。Runner 命令使用本机绝对解释器路径，不假设仓库缓存带有虚拟环境。

硬件fixture默认连接真机，`--offline` 显式跳过硬件fixture，不将业务流程改为fake执行；纯 `unit_tests` 无需该开关仍fake/mock无真机，离线命令 `pytest unit_tests -q -o addopts=` 可追加 `--offline`。无参数pytest会收集业务硬件测试，应指定目标文件。LIN执行仍需人工供电、接线、设备空闲确认和风险审核。单设备串行，只运行获批单文件；禁止生成器通过lin_bus驱动方法绕过公开Skill。日志插件自动接入，步骤记录expected/actual，不拼日志假冒硬件I/O。当前Runner捕获console，**不会自动上传逐用例日志附件**；平台若需要下载日志，需另行接入产物收集。

## 5. 如何保证一直使用最新版

1. 将上述知识材料作为同一版本包更新，记录仓库地址、分支、完整 commit SHA 及每份材料内容哈希。不要只根据日期/文件名判断最新版。
2. 发布前核对接口签名、fixture 与文档，并运行离线单测；硬件验证单独记录，不从离线通过推断真机通过。
3. 将知识包 SHA 与测试机实际 checkout SHA 绑定；有未提交修订时使用显式快照及哈希，不能声称远端已包含修订。
4. 本地材料更新后，平台还须重新导入/索引并失效旧缓存。本地与远端一致不证明平台缓存已更新；需平台返回其知识包版本才能确认。
5. 生成后先静态审查、mock 验证，再经人工批准执行指定硬件用例；生成成功、跳过和日志输出均不等于测试通过。

2026-12-15 最新完整离线回归 **232 passed in 29.46s，无警告**；fake 集成验证默认连接及 `--offline` 跳过时无设备构造/无 I/O，直接 API 默认允许 SID 0x2E/0x10、False 阻止，真实模板及独立生成脚本也已使用 fake 验证。2026-12-14 历史完整离线回归230项通过，其中通用诊断与独立生成脚本62项，仅为当日范围。没有通用路径真机通过结论；历史SN只读真机/日志记录不能外推为通用写入、NRC或全部旧FCT验证。
