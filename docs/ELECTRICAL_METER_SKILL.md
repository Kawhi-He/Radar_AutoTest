# SUI-201 Electrical Meter Skill（串口电流/电压）

Author: Kawhi.He。更新日期：2026-12-21。

## 能力与公开 API

导入：

```python
from qa_skills import (
  average_current,
  average_voltage,
  current_extrema,
  MeterSnapshot,
  read_current,
  read_voltage,
  voltage_extrema,
)
```

测试函数使用独立的 `electrical_meter` fixture；它只连接仪表串口，不依赖/创建 UTA0504 或 LIN fixture。

| 需求 | API | 返回值 |
|---|---|---|
| 瞬时电流 | `read_current(electrical_meter)` | `MeterReading(value, unit="A")` |
| 时间区间平均电流 | `average_current(electrical_meter, duration_s, sample_interval_s=0.1)` | `MeterStatistics` |
| 瞬时电压 | `read_voltage(electrical_meter)` | `MeterReading(value, unit="V")` |
| 时间区间平均电压 | `average_voltage(electrical_meter, duration_s, sample_interval_s=0.1)` | `MeterStatistics` |
| 区间电流最大/最小 | `current_extrema(electrical_meter, duration_s, sample_interval_s=0.1)` | `MeterStatistics.minimum/maximum` |
| 区间电压最大/最小 | `voltage_extrema(electrical_meter, duration_s, sample_interval_s=0.1)` | `MeterStatistics.minimum/maximum` |

`MeterStatistics` 同时返回 `average`、`minimum`、`maximum`、`sample_count`、请求的 `duration_s` 和单位。区间统计由脚本以固定间隔反复查询仪表并在本机计算；它不是仪表内部的高速连续采样/硬件统计。每个有效区间至少查询一次；串口查询耗时、调度抖动会影响样本数和实际墙钟时长。失败或无效响应会抛 `QaSkillError`，不以 0、None 或部分统计冒充有效结果。

示例：

```python
import pytest
from qa_skills import average_current, read_current

@pytest.mark.electrical_meter
def test_meter_current(electrical_meter):
    instant = read_current(electrical_meter)
    window = average_current(electrical_meter, 2.0, sample_interval_s=0.1)
    assert instant.unit == "A"
    assert window.sample_count > 0
```

## 已按附件确认的协议及实测结果

正确的调试读取命令为 ASCII 字节 **`>>GetVal`**（8 bytes），**后面不追加 LF/CRLF**。一次回复包含 `V`（电压，V）、`I`（电流，A）、`P`（功率，W）、`W`（累计电量，Wh），例如：

```text
 | V:    11.9849V | I:     0.0717A | P:    0.8590W | W:       0.80Wh  |
```

图片明确说明通过串口向 SUI-201 发送 `>>GetVal`，返回当前测量值；此命令是明文调试命令，解析格式应取决于标签和单位，而不是 Modbus RTU 帧。文档未明确该调试命令的波特率；实机用 **9600 baud、8-N-1** 成功收到完整回复（本次工作区已有的实现默认 9600；不是由图片的 Modbus 设置推断）。

**2026-12-21 COM54 实机验证通过：** 以 9600/8-N-1 发送恰好 `>>GetVal`（8 bytes），收到 75-byte ASCII 行并解析到电压 **11.9849 V**、电流 **0.0717 A**、功率 **0.8590 W**、累计电量 **0.80 Wh**。修正 Skill 后又通过六个公开操作进行实测：瞬时电流 **0.0708 A**、瞬时电压 **11.9854 V**；1 秒窗口、250 ms 间隔下，平均电流 **0.07205 A**（4样本）、平均电压 **11.985475 V**（4样本）；电流极值窗口 **0.0708–0.0710 A**（4样本）、电压极值窗口 **11.9854–11.9857 V**（4样本）。这些是本次测试台当时负载下的观测，不是校准精度结论。先前 `*IDN?`、`MEAS:CURR?`、`MEAS:VOLT?` 是错误的 SCPI 猜测；不再使用。

附件其余部分提供了另一种自定义帧协议和 Modbus-RTU 从机寄存器协议。它们是不同的接口，寄存器项包含写支持；当前 Skill 不会使用它们，也不会发送任何写寄存器/改波特率/改地址/清累计电量命令。六个测量功能共用只读 `>>GetVal` 快照。区间统计是脚本重复调用此命令后计算，采样速度受串口往返与设备刷新速度限制；这不是仪表内部高速连续统计。

可选参数示例（仅配置串口读取超时，不覆盖协议命令）：

```json
{
  "electrical_meter": {
    "baudrate": 9600,
    "timeout_s": 1.0
  }
}
```

串口设置由本地 `lab_config` 的 `electrical_meter` 小节提供；串口号只从当前平台任务读取，不从本地配置回退。端口缺失/格式错误时 fixture 失败，不猜 COM 号。

## 平台如何下发 COM 口

在平台任务参数（`params`）增加字符串键值：

```json
{"meterComPort": "COM54"}
```

参数键名大小写敏感，必须是 `meterComPort`；值是测试机上 Windows 看到的串口名称（例如 `COM54`），不是 `COM54:`，也不是路径。Runner 已把任务 `params` 写到 `QA_PARAMS_FILE` / `QA_PARAMS`，本工程同时将其映射到环境变量 `QA_METER_COM_PORT`。Skill 依次读取显式环境变量、`QA_PARAMS_FILE.params.meterComPort`、`QA_PARAMS.meterComPort`。每台执行机的 COM 编号应由平台针对执行机/测试台正确配置；不能在生成用例中硬编码端口。若平台任务编辑界面有独立参数字段，将字段名设为 `meterComPort`、值设为 `COM54`；Runner 所执行仓库需含本次参数映射实现。

可选命令占位符 `{meter_com_port}` 也已映射到同一参数，便于平台命令行使用。推荐仍让 Skill 通过参数读取，避免把串口值写进测试代码或命令文本。

## 执行和验证边界

- 测试仅请求测量数据；仍须确认仪表已连接、串口未被其他进程占用、量程及接线正确。
- `--offline` 会跳过此硬件 fixture；离线 fake 单测验证协议行解析、统计逻辑和参数转发；COM54 实机验证结果见上文。硬件读取不验证仪表测量准确度。
- 当前 Skill 不提供 raw serial、任意串口写入、通用串口协议、仪表配置或输出控制。
- Runner 首先需要运行器代码中包含 `meterComPort -> QA_METER_COM_PORT` 映射，并部署本仓库的 `qa_skills/electrical_meter.py`、`qa_skills/__init__.py`、`conftest.py` 与 pyserial 依赖。
- 当前验证覆盖 SUI-201 的 `>>GetVal` 调试读取；自定义帧协议及 Modbus-RTU 功能仍未封装/验证。不得把本 Skill 的只读能力扩大成寄存器写入或仪表控制。
