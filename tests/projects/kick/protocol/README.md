# 脚踢项目协议测试

Author: Kawhi.He.

新编写的脚踢项目协议用例按工作模式放置：

- `fct/`：FCT 模式
- `darkbox/`：暗箱模式
- `eol/`：EOL 模式

每个模式目录用于放该模式下的 pytest 用例。建议文件名使用 `test_*.py` 或现有 `FCT_Mode-*.py` 形式，测试函数使用 `test_*` 或现有 `FCT_Mode_*` 形式，以匹配仓库的 pytest 收集规则。

运行单个用例时将其相对路径传给 pytest，例如：

`python -m pytest tests/projects/kick/protocol/fct/test_<case>.py -v -s`

其他项目可在 `tests/projects/` 下建立独立项目目录；协议以外的测试类型可在对应项目目录下建立同级分类目录。

根目录现有 Demo 与历史用例保持原位，不在本次调整范围内。不要对整个 `tests/` 目录做无差别硬件执行；按已审核的单文件运行。
