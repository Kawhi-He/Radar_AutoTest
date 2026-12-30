# Radar Auto Test

Windows 下基于 pytest、UTA0504 的雷达自动化测试框架，包含现有 FCT、LIN Skill、生成模板及离线单测。

> 2026-12-15：运行策略实现与 VS Code 任务已同步，移除旧硬件/状态变更授权 CLI，硬件 fixture 默认连接真机，`--offline` 显式跳过；API 默认 `allow_state_change=True`，兼容显式 `False`。Validate LIN Skills offline 已完成 **232 passed in 29.46s，无警告**；本次未执行真机、未部署平台。
> 2026-12-21：新增只读 SUI-201 Electrical Meter Skill；附件的 `>>GetVal` 命令已在 COM54 读取 V/I/P/W，并实测六个公开测量操作。此前试发的通用 SCPI 命令已认定为错误且移除。

## 新测试机部署

1. 安装 Git、Python（已验证 Python 3.12 x64）及 UTA0504 厂商 USB 驱动，克隆本仓库。
2. 在仓库根目录 PowerShell 创建本机虚拟环境并安装依赖：

   ```powershell
   py -3.12 -m venv .venv-run
   .\.venv-run\Scripts\python.exe -m pip install -r requirements.txt
   ```

   不复制其他电脑的虚拟环境；虚拟环境内包含绝对解释器路径。没有 Python 3.12 时先安装该版本。

3. 仓库保留 [config.json](config.json) 默认配置以及 [sdk/libs/windows/x86_64/USB2XXX.dll](sdk/libs/windows/x86_64/USB2XXX.dll)、[sdk/libs/windows/x86_64/libusb-1.0.dll](sdk/libs/windows/x86_64/libusb-1.0.dll) 等运行库。DLL 位数必须与 Python 匹配；DLL 不是 USB 驱动安装程序，USB 驱动仍需在机器上安装。
4. 设备索引、LIN 通道等不同时，复制默认配置为本机配置，使用 `--lab-config` 指定，避免在每台测试机修改被跟踪文件：

   ```powershell
   Copy-Item config.json config.local.json
   ```

   编辑本机配置中的 `device_index`、`lin_channel`、`lin_bitrate`。`dll_dir=null` 使用仓库相对路径，无须保留原电脑磁盘路径。默认配置的固件路径仅为历史升级配置；运行升级必须在本机配置中改为获批准的真实固件路径，普通 LIN demo 不使用它。本机配置已忽略，不会上传。

## 验证与跑测

先运行离线单测，不连接/使用真实硬件：

```powershell
.\.venv-run\Scripts\python.exe -m pytest unit_tests -q -o addopts= --tb=short
```

确认人工供电、LIN 接线及设备空闲后，运行只读 demo：

```powershell
.\.venv-run\Scripts\python.exe -m pytest tests/test_lin_skill_demo.py -v -s --lab-config config.local.json
```

如果没有本机配置，去掉 `--lab-config config.local.json`，直接使用仓库默认配置。硬件 fixture 默认连接真机；`--offline` 显式跳过硬件 fixture，不把业务测试改为 fake 执行，跳过不代表真机通过。纯 `unit_tests` 无需该开关仍使用 fake/mock，不访问真机；上述离线命令也可追加 `--offline`。单设备不允许并行或多个测试进程同时占用。设备未连接或无响应应按实际错误处理，不是正常离线跳过。

无参数 `pytest` 会收集业务硬件测试；应指定目标文件，离线回归明确指定 `unit_tests`。不要直接执行整个 tests 目录：部分旧例会切换模式、写 SN 或升级。按批准的用例清单执行单文件。

## 平台 Runner

按 [runner-config.example.json](runner-config.example.json) 创建本机 Runner 配置，填写平台地址、个人/测试机凭据、本机工作目录、实际远端分支和虚拟环境解释器。示例中的域名、密钥和仓库地址只是占位值，不能直接运行。真实配置与 API key 不入库。

启动入口为 [automation_runner.py](automation_runner.py)。如果使用 [install_runner.py](install_runner.py)，注意它会从配置平台下载 Runner；应先核实平台地址和权限。Runner 任务命令须使用本机虚拟环境的 Python，不能假设系统 PATH 已激活环境。

日志、报告、仓库缓存、运行时参数和虚拟环境均被忽略；不影响运行时自动创建。SDK 运行 DLL、依赖清单、测试代码和配置示例必须保留。SDK 的开发链接库、安装包未入库，如需安装 USB 驱动/系统运行库，请从厂商或官方渠道获取。

### 平台版本号读取验证

- 新用例：[tests/test_platform_version.py](tests/test_platform_version.py)，只有一条测试，不使用硬件 fixture，不需要 `--offline`。
- 平台「执行脚本」填写：`"F:\Quectel\Radar\Radar_Auto_Test\.venv-run\Scripts\python.exe" -m pytest tests/test_platform_version.py -v -s`。这是 Runner 在 Windows `shell=True` 下使用的命令，不加 PowerShell 的 `&`。解释器路径按测试机实际环境调整；仓库缓存里未必存在虚拟环境，不使用缓存内的相对解释器路径。
- 平台仓库/分支须包含本次新增代码。日志中核对 `Current test version:` 是否与平台本次选择的版本完全一致，并查看 `Version source:`；正常 Runner 下来源应为 `QA_VERSION`。
- 公共读取逻辑位于 [framework/runtime_params.py](framework/runtime_params.py)，通过 `platform_version` fixture 返回 `(version, source)`。优先级为 `QA_VERSION` → `QA_PARAMS_FILE` 中的 `params.version` → `QA_PARAMS` 中的顶层 `version` → 本地配置顶层 `test_version`（不是 `skills_readonly.test_version`）。仅无非空 `QA_RUN_ID` 的本地运行允许最后一项兜底，避免当前平台任务缺版本时误用旧配置。
- 明确指定但不可读取/格式错误的参数会报错，不静默使用旧值；所有渠道都没有版本则断言失败。不写入示例版本，不修改设备配置，不打印完整参数或凭据。
- 该用例只验证**平台测试版本参数可读且非空**，不读取 ECU 固件，也不证明 ECU 版本与平台一致。需人工核对日志与平台所选版本；运行结果以对应执行记录为准。

## Skill 与脚本生成系统

- [docs/PLATFORM_CODE_GENERATION.md](docs/PLATFORM_CODE_GENERATION.md)：平台接入资料清单、任务输入及版本核查方式。
- [SKILLS.md](SKILLS.md)：公开API契约，含通用LIN诊断收发、字节匹配/数据驱动执行器和兼容旧业务API。
- [docs/SKILL_GENERATOR_GUIDE.md](docs/SKILL_GENERATOR_GUIDE.md)：通用诊断profile与兼容旧SN profile的输入、审核和生成规则。
- [docs/TEST_LOGGING.md](docs/TEST_LOGGING.md)：生成核心包中的自动日志与证据规则。
- [templates/lin_diagnostic_case.py](templates/lin_diagnostic_case.py)、[templates/lin_diagnostic_input.example.json](templates/lin_diagnostic_input.example.json)：新通用模板与输入示例；与上述三份文档组成推荐生成核心包。
- [templates/lin_readonly_case.py](templates/lin_readonly_case.py)、[templates/lin_readonly_input.example.json](templates/lin_readonly_input.example.json)：保留的可选旧只读SN兼容模板，不自动转换为通用profile。
- [docs/LIN_SKILL_VALIDATION.md](docs/LIN_SKILL_VALIDATION.md)：历史mock与真机范围，不代表新通用路径已验证。
- [docs/ELECTRICAL_METER_SKILL.md](docs/ELECTRICAL_METER_SKILL.md)：通过平台参数传入电流计串口，使用 SUI-201 `>>GetVal` 只读瞬时值及区间统计；COM54 实机验证记录见文档。

通用公开入口为 `lin.exchange(lin_bus, request: bytes, *, nad=111, timeout_s=3.0, allow_state_change=True) -> bytes`、`asserts.assert_response(actual, expected, *, mode="exact", mask=None, length=None, label="UDS response") -> None`、`qa_skills.run_steps(lin_bus, steps: list, *, nad=111, timeout_s=3.0, allow_state_change=True) -> dict`。请求只含UDS、不含3C/3D/NAD/PCI，长度1..4095bytes；自动SF最多6bytes，MF首帧5bytes/后续每帧最多6bytes。标准协议路径与003专用旧路径独立，不替换旧业务格式。

`run_steps` 每步只接受name/request_hex/expect/save_as，expect只接受mode/value_hex/mask_hex/length（mode/value_hex必填）；执行器全组预检后才I/O，fixture可能已连接/清队列。每条独立预算、失败即停；返回保存的完整UDS bytes，无自动清理、回滚或变量替换。匹配支持exact/prefix/contains/masked，规则详见公共契约。

`allow_state_change` 保留 bool 兼容，默认 True 允许任意符合契约的 SID；显式 False 限制非0x22请求，用于只读限制而不是审批。通用模板及独立写SN示例不读取授权 CLI、不传该参数，使用默认值。JSON 不允许 `allow_state_change` 字段，schema 不变，不承担运行策略。默认允许不代替人工供电、接线、风险审核和单设备串行；格式、超时及断言预检仍保留。经审核可通过公开 `lin.exchange` 传任意UDS和匹配负响应字节；普通 LIN 单帧通过 `lin.send_frame` / `lin.read_frame` 操作，不直接调用 `lin_bus.device`。该接口不支持任意 raw-frame 注入、LIN break、电源/CAN/任意串口或完整刷机编排。

普通帧 API：`lin.send_frame(lin_bus, frame_id, data, enhanced_checksum=...)` 发送一个 1..8-byte payload，frame_id 为0..63（非 PID）；`lin.read_frame(lin_bus, frame_id, timeout_s=...)` 接收指定 ID 并返回 payload。领科协议用例启动时由 `lin_activation` 按 LDF `FM_Normal_LHZCU_LIN8` 循环调度，并将 `KickSnsrDetnEnb_l` 置 ON；完整帧表及生成脚本规则见 [docs/SKILL_GENERATOR_GUIDE.md](docs/SKILL_GENERATOR_GUIDE.md) 与 [SKILLS.md](SKILLS.md)。

通用接口默认原样返回负响应，NRC78不自动等待最终响应；长耗时 routine 可按批准规范显式启用 `wait_for_final_response=True`，该模式继续接收但不重发请求。SDK读取0字节仅轮询RX，其他SDK异常失败。cooperative预算包含drain/TX/RX，DLL不可抢占；旧五个业务LIN API才保留最多两次共享预算、每轮响应窗口至多1.2s的旧语义。失败不证明设备未执行。

独立用例 [examples/generated/test_lin_sn_write_negative.py](examples/generated/test_lin_sn_write_negative.py) 直接列出上电前置、读取、写入及匹配逻辑，不依赖外部JSON，不消费 `--lin-case-file`。需要JSON驱动时直接运行 [templates/lin_diagnostic_case.py](templates/lin_diagnostic_case.py)，用 `--lin-case-file` 选择数据。两种写法都读22F100匹配prefix62F1，写2EF100+00..16共23字节数据匹配contains7F22；均使用 API 默认值，执行前须审核写入风险，保留SID不匹配警告，不当作标准写入拒绝证明或只读demo。**真实模板与独立脚本已使用 fake 验证；生成完成和离线通过均不是通用路径真机通过结论。**

## 逐用例日志

[docs/TEST_LOGGING.md](docs/TEST_LOGGING.md) 提供完整格式规范、示意样例、真实离线失败解读、capture 限制和命令说明。[conftest.py](conftest.py) 已自动加载日志插件，每个执行中的 pytest item（含每组参数）各生成 UTF-8 日志；默认位于 [log/](log/)，文件名由本地时间、微秒和脚本 stem 组成，函数/参数区别看头部 Node ID。

可用 `-s` 实时观察原有控制台输出，用 `--case-log-dir` 指定目录（相对 pytest rootpath）；正常收尾从控制台 `[Case Log]` 或 JUnit `case_log` 属性定位文件。快照可能重复且不是原始事件时间，正文成功不覆盖teardown失败，SKIP不算通过。用例只记录已批准步骤，通用run_steps已输出Step与预期，exchange/断言提供actual；不初始化日志、不吞异常、不拼日志假冒硬件I/O，不为日志新增设备动作或重试，不打印敏感配置。日志已被Git忽略，Runner仍捕获console文本，**没有自动上传新增日志的接口**。测试结论以对应执行记录及完整phase结果为准。

Author: Kawhi.He.
