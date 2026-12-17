# LIN Skill 验证与系统交接

历史记录日期：2026-12-14；最终离线回归日期：2026-12-15。Author: Kawhi.He。

> 第1至6节保留2026-12-14交付、mock与真机验证基线；不扩大历史结果。现行能力以 [SKILLS.md](../SKILLS.md) 为准，2026-12-15最终离线结果见下文。

## 2026-12-15 最终离线回归

- 运行策略实现与 VS Code 任务已同步；旧 `--hardware`、`--allow-lin-state-change` CLI 已移除。`--offline` 为 store_true，默认 False；硬件 fixture 默认连接真机，显式离线时跳过，不改为 fake 业务执行。
- `lin.exchange`/`run_steps` 默认 `allow_state_change=True`，兼容显式 False 只读限制；通用模板与独立生成脚本不读取授权 CLI、不传该参数。JSON schema 不变，不接受该字段。
- VS Code **Validate LIN Skills offline** 已完成：**232 passed in 29.46s，无警告**。执行范围为 `unit_tests --offline -q -o addopts= --tb=short --junitxml=log/lin_skills_unit.xml`。
- fake 集成测试证明：不加开关会连接 fake；加 `--offline` 会跳过，且不构造设备、不进行 I/O。直接 API 默认允许 SID 0x2E/0x10，False 阻止；真实模板与独立生成脚本均使用 fake 验证。
- 2026-12-14 后续历史完整离线回归为 **230 passed**，其中通用诊断及独立脚本测试 **62项**；这些数字仅属于当日记录，不是本次专项数量。下文164项为更早交付基线，报告链接对应的本地产物可能已被后续回归覆盖。
- 本次未执行真机、未部署平台；人工风险审核、供电接线及单设备串行要求不变。历史日志与 repo-cache 保持不变，离线通过不等于真机通过。

## 1. 最终交付范围

按用户“现在只有 LIN 可以封装、先打通 demo”的范围交付，不以电源/CAN/串口空实现凑齐最初任务书的目录。

- 统一出口与错误：[qa_skills/__init__.py](../qa_skills/__init__.py)、[qa_skills/errors.py](../qa_skills/errors.py)。
- LIN 业务动作：[qa_skills/lin.py](../qa_skills/lin.py)，包括两种显式模式切换、SN/硬件版本/软件版本读取。
- 公共精确断言：[qa_skills/asserts.py](../qa_skills/asserts.py)。
- 接口契约：[SKILLS.md](../SKILLS.md)，包含每项动作的参数、返回、行为、阻塞、示例与已知坑。
- 生成系统规则：[docs/SKILL_GENERATOR_GUIDE.md](SKILL_GENERATOR_GUIDE.md)。
- 可执行模板：[templates/lin_readonly_case.py](../templates/lin_readonly_case.py)。
- 平台需求输入样例：[templates/lin_readonly_input.example.json](../templates/lin_readonly_input.example.json)。
- 薄封装设计与调用盘点：[docs/LIN_SKILL_DESIGN.md](LIN_SKILL_DESIGN.md)、[docs/LIN_SKILL_INVENTORY.md](LIN_SKILL_INVENTORY.md)。

本轮未引入新的第三方依赖；复用现有 pytest 和 Python 标准库。没有创建 power/can/serial 空壳；没有暴露任意诊断命令、NRC 校验、写 SN 或刷机 API。

## 2. 离线验证

完整 unit_tests 回归：**164 passed**。报告为本地生成的 [log/lin_skills_unit.xml](../log/lin_skills_unit.xml)，日志目录按既有规则不纳入 Git。

| 覆盖项 | 验证内容 |
|---|---|
| 旧框架回归 | 既有设备会话、公共驱动、原 FCT 精确请求/断言路径、集成 fixture mock |
| 新 API | 参数和默认值、原有字节格式、单帧/多帧、返回长度、文本视图、frozen 结果 |
| 失败语义 | 无/错误响应、会话 unhealthy、SDK 异常链、设备名/动作/原因 |
| 超时 | 两次尝试共享预算、短预算不重发、原生调用迟到响应被拒绝、旧调用省略参数的时序保持 |
| 模板 | 原样语法编译、mock 总线执行、无效配置在发送前失败、可选批准 SN 精确校验 |
| 公开文档生成 | 独立生成脚本的 13 项 mock 检查：正常、SN 不一致、读失败传播、参数转发、错误长度等 |

专项代码：[unit_tests/test_qa_skills.py](../unit_tests/test_qa_skills.py)、[unit_tests/test_generated_from_docs.py](../unit_tests/test_generated_from_docs.py)。Pylance 已解析核对两个旧公共入口的调用签名兼容；旧参数调用仍有效。

## 3. “只看文档，不看实现”的生成验证

独立生成流程仅阅读 SKILLS.md 和生成规则文档，不读取模板、测试或驱动实现。给定需求为：

> 人工供电，当前模式不变，读取当前设备 SN 两次；两次均为完整 23 字节且完全一致。不要求固定 SN，不切模式、不写入、不升级。

生成结果：[examples/generated/test_sn_stability.py](../examples/generated/test_sn_stability.py)。

- 无须修改生成脚本即可通过语法导入与 13 项公开 API mock 验证。
- mock 严格接收公开的 lin_bus / nad / timeout_s 参数，不依赖私有驱动。
- 随后该脚本与模板 demo 一起进行了真实 LIN 执行并通过。
- 通过只证明格式、完整性和本次两读一致，不证明制造 SN 正确、唯一或与标签一致。

这取代最初任务书中目前没有电源/CAN 实现支撑的 12 V + CAN 终极示例。系统收到电源/CAN需求应返回 UNSUPPORTED，而不是伪造可执行接口。

## 4. 真机结果

环境：Windows，项目独立虚拟环境 .venv-run，Python 3.12.15，pytest 9.2.0，UTA0504 device_index=0，LIN 通道 0，19200 bit/s，NAD=111。人工供电，沿用当前模式。

| 用例 | 结果 | 设备动作 |
|---|---|---|
| [tests/test_lin_skill_demo.py](../tests/test_lin_skill_demo.py) | PASSED | 直接执行完整生成模板，读取两次 SN 并比较 |
| [examples/generated/test_sn_stability.py](../examples/generated/test_sn_stability.py) | PASSED | 文档独立生成用例，读取两次 SN 并比较 |

pytest 汇总：**2 passed in 0.90s**。本地报告：[log/lin_skills_hardware.xml](../log/lin_skills_hardware.xml)。

总计四次 SN 读取；没有写 SN，没有进入/退出 FCT，没有重启或升级。不存在用 skip 冒充硬件通过的情况。

## 5. 兼容性与未扩大的结论

- 原有 14 条 FCT、conftest.py、config.json 均未改写；没有批量触发原 FCT 真机执行。
- 公共收发方法仅增加可选 timeout_s，省略时保持旧路径；新调用才启用共享预算。不重写底层协议算法。
- 旧 FCT 的 mock 回归通过，不等同于“22 条硬件全通过”。当前目录仅 14 条，且含暂不支持 NRC 用例及会改 SN 的 008。
- 其他四个 LIN 动作（两种模式、软件版本、硬件版本）完成 mock 验证；本轮真机范围仅为 read_sn 和相等断言，不扩大为全部动作真机认证。
- DLL 调用不可抢占，timeout_s 不是硬实时保证；详细契约见 SKILLS.md。
- 原有驱动中的历史行长样式不做无关批量重构。新增文件按现有静态检查清理。
- 不自动推送 Gerrit/GitLab，不创建提交，不访问附件给出的另一仓库。保留现有未跟踪工作区文件。

## 6. 交给平台的最小输入包

按以下顺序向脚本生成 AI 提供：

1. **系统规则**：将 SKILL_GENERATOR_GUIDE.md 的系统提示词及白名单规则加入系统上下文。
2. **接口知识**：提供完整 SKILLS.md，不提供驱动源码也可生成支持范围内的脚本。
3. **范例/模板**：提供 templates/lin_readonly_case.py；也可加入独立生成并已验证的 examples/generated/test_sn_stability.py。
4. **本次任务**：按 templates/lin_readonly_input.example.json 的方式传入批准步骤、预期、NAD、秒单位预算及安全许可；不是把它作为实验室配置直接传给 pytest。
5. **执行机部署**：仍需部署 qa_skills、现有框架、SDK 与实际实验室 config.json；生成 AI 不看源码不等于执行机不需要实现。

生成脚本放入 tests 下，先离线校验/mock、再安全审核、再指定单文件执行真机；失败回传完整日志和 QaSkillError，不自动循环真机重试。

可复用的 VS Code 任务位于 [.vscode/tasks.json](../.vscode/tasks.json)，已同步现行命令：Validate LIN Skills offline 使用 `--offline`，并已取得上述232项通过结果；Run read-only LIN Skills demos 默认连接真机，本次未执行。真机任务仅在人工审核后运行指定目标，不附旧授权开关。
