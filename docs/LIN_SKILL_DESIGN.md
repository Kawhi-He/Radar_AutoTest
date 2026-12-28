# LIN-only Skill 最小设计

Author: Kawhi.He。范围采用用户明确缩小后的 LIN + demo + 生成模板，不是任务书中不存在驱动依据的电源/CAN/串口全量库。

> 下文保留最初薄封装设计基线；其中“本轮”指旧 LIN-only 交付，不是现行能力限制。当前通用诊断与运行契约以 [SKILLS.md](../SKILLS.md) 为准。2026-12-15 文档同步：硬件 fixture 默认连接真机，`--offline` 显式跳过；纯 `unit_tests` 无需开关仍 fake/mock 无真机。无参数 pytest 会收集业务硬件测试，须指定目标文件；离线使用 `pytest unit_tests -q -o addopts=`，可追加 `--offline`。

现行补充：普通 LIN 单帧可通过 `lin.send_frame` / `lin.read_frame` 受控发送和接收，普通帧不再整体视为 UNSUPPORTED；任意 raw-frame 注入、LIN break 及其余未实现能力仍不支持。完整参数契约见 [SKILLS.md](../SKILLS.md) 第 4.10 节。

## 现行通用诊断补充

- `lin.exchange` / `run_steps` 保留 `allow_state_change: bool` 兼容，默认 True 允许任意符合契约的 SID；显式 False 限制非0x22请求，用于只读限制，不是审批。
- 通用模板及独立写SN示例不读取授权CLI、不传该参数，使用默认值。JSON 不允许 `allow_state_change` 字段，schema不变，不承担运行策略。
- 人工供电接线、风险审核、单设备串行和格式/超时/断言全量预检不变；默认允许不代替人工审核。无任意raw-frame注入、LIN break、自动电源/CAN/串口或完整刷机编排能力。
- 2026-12-15：运行策略实现与 VS Code 任务已同步，旧授权 CLI 已移除；Validate LIN Skills offline 完成 **232 passed in 29.46s，无警告**。fake 集成覆盖默认连接与离线无设备构造/无 I/O，直接 API 的默认允许及 False 限制、真实模板与独立脚本均已离线验证；本次未执行真机、未部署平台。

## 公共 API 面

| 模块 | 签名 | 职责 |
|---|---|---|
| lin | enter_customer_mode(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> None | 显式进入客户模式 |
| lin | enter_fct_mode(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> None | 显式进入 FCT 模式 |
| lin | read_sn(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> LinReading | 读取完整 23 字节 SN |
| lin | read_software_version(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> LinReading | 读取完整 64 字节软件版本字段 |
| lin | read_hardware_version(lin_bus: object, *, nad: int = 111, timeout_s: float = 3.0) -> LinReading | 读取完整 3 字节硬件版本字段 |
| asserts | assert_equal(actual: object, expected: object, *, label: str = "value") -> None | 精确相等校验，失败带预期、实测、UTC 时间 |

只读函数不会切换模式。硬件版本场景由用例显式进入 FCT，并在业务要求恢复客户模式时使用 try/finally。只读 demo 不切换模式，不发送写入。

## 类型与失败

- LinReading 是 frozen dataclass：did: int、data: bytes、payload: bytes、text: Optional[str]。
- text 仅为数据开头连续可打印 ASCII 的展示视图；None 是“没有可打印文本”，不是读取失败。二进制断言必须使用 data。
- QaSkillError(RuntimeError)：device / action / reason 均为 str，底层异常通过 raise ... from ... 保留。
- 公共操作失败抛 QaSkillError；成功无返回值的模式切换/断言返回 None，这不属于失败哨兵。
- fixture 连接/清理保持旧行为，其异常发生在 Skill 之外，不能承诺也转换为 QaSkillError。
- 旧设计基线未暴露原始帧、任意 UDS、异常长度请求、写 SN 或刷机；现行通用接口允许符合契约的任意 UDS/写SN/负响应字节匹配，普通 LIN 单帧也有受控公开API，不应一律标记 UNSUPPORTED。未实现的任意 raw-frame 注入、LIN break、电源/CAN/串口与完整刷机编排仍反馈 UNSUPPORTED，不猜接口。

## 复用与兼容

- 沿用 lin_bus、device_session、lab_config 和既有配置，不改变 conftest.py。
- 旧公共收发方法新增可选 timeout_s=None；旧调用省略参数，保持原先每轮 1.2 秒、最多两次尝试的路径和字节格式。
- 新 API 显式传 timeout_s。两轮尝试共享总协作式预算，每轮响应窗口仍至多 1.2 秒。重试前仍沿用旧队列清理。
- 原生 DLL 调用不可被 Python 参数强制抢占，预算不构成硬实时上限；返回 Python 后检查是否过期，过期响应不接受。
- 不使用线程伪超时，因为超时后线程仍可能占用真实硬件；不重写分帧/重组算法。
- 软件版本保留现有 003 的已验证特殊发送格式，不能改用 SDK UDS 请求就宣称等价。
- 旧 FCT 不改写。本轮以相同模板的独立只读 demo 证明新封装，旧 FCT 的离线 mock 回归证明旧入口兼容；不自动执行会改 SN 的 008。

## 生成系统输入包

- 根目录 SKILLS.md：唯一公开接口契约。
- docs/SKILL_GENERATOR_GUIDE.md：可直接用作系统规则的生成约束。
- templates/lin_readonly_case.py：可执行、无占位语法的完整模板。
- templates/lin_readonly_input.example.json：平台需求输入示例（不是 --lab-config）。
- tests/test_lin_skill_demo.py：直接导入上述模板函数，不复制实现。
- unit_tests/test_qa_skills.py：接口、异常、预算、底层字节、模板 mock 验证。
