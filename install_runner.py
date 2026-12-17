"""雷达测试台 —— 自动化执行机（runner）首次安装 / 手动升级引导

从应用服务端拉取最新 runner 脚本写到本目录，然后启动。
同目录没有 runner-config.json 时会自动生成一份配置模板，填完重新运行即可。
装好之后 runner 会在每次轮询时自动比对 sha256 并自更新，不需要再跑本脚本。

用法
    python install_runner.py                 读取同目录 runner-config.json 并启动
    python install_runner.py --no-start      只下载最新脚本，不启动
    python install_runner.py other.json      指定配置文件

依赖：仅 Python 3 标准库。
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

RUNNER_FILE_NAME = "automation_runner.py"
RUNNER_SCRIPT_PATH = "/openapi/automation/runner-script"
CONFIG_FILE_NAME = "runner-config.json"

DEFAULT_CONFIG = {
    "_comment": (
        "两种执行模式：任务带 gitRepo/gitBranch/script（用例已配置自动化脚本）时，"
        "runner 把该仓库缓存到 repo_cache_dir 下并按 script 在该仓库目录执行；"
        "任务未带 gitRepo 时回退本地模式，在 workdir 里 git pull 后执行 command。"
        "projects 支持多项目：一个进程按顺序轮询各项目、任务串行执行。"
    ),
    "_params": (
        "系统参数三种用法：① 命令占位符 {project_key} {project_name} {project_code} "
        "{version} {platform} {customer} {variant} {category} {priority} {cat} {area} "
        "{run_id} {params_file}；② 环境变量 QA_PROJECT_KEY / QA_VERSION / "
        "QA_VERSION_PLATFORM / QA_CASE_PLATFORMS …；③ 执行前自动写到工作目录的 "
        "qa_runtime_params.json（路径见 QA_PARAMS_FILE）。"
    ),
    "base_url": "https://<应用域名>/app/<appId>",
    "api_key": "",
    "projects": ["fall", "linkeda"],
    "name": "雷达测试机-01",
    "git_repo": "",
    "git_branch": "main",
    "workdir": "D:/workspace/Radar_AutoTest",
    "command": (
        "python -m pytest \"tests/FCT_Mode-01-001.py\" -v -s"
    ),
    "repo_cache_dir": "./repo-cache",
    "poll_interval": 3,
    "max_log_chars": 2000000,
    "task_timeout_seconds": 900,
}


def reconfigure_output_streams():
    """Windows Python 3.8 输出被重定向时默认 cp1252，打印中文会 UnicodeEncodeError。

    只对非交互流（重定向 / 管道）改 utf-8，交互终端保持原样。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            if not stream.isatty():
                reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass


def write_default_config(path):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(DEFAULT_CONFIG, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def load_config(path):
    with open(path, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    if not config.get("base_url") or "example.com" in str(config["base_url"]):
        raise SystemExit(
            "请把 %s 的 base_url 改成应用线上地址（形如 https://xxx.feishuapp.com/app/app_xxx）"
            % path
        )
    config["base_url"] = str(config["base_url"]).rstrip("/")
    return config


def fetch_script(config):
    url = config["base_url"] + RUNNER_SCRIPT_PATH
    headers = {}
    if config.get("api_key"):
        headers["Authorization"] = "Bearer %s" % config["api_key"]
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace").strip()[:500]
        raise SystemExit("下载 runner 脚本失败：HTTP %s %s" % (error.code, detail))
    except urllib.error.URLError as error:
        raise SystemExit("下载 runner 脚本失败：%s" % error)
    payload = json.loads(raw) if raw else {}
    content = payload.get("content")
    if not isinstance(content, str) or not content.strip():
        raise SystemExit("服务端未返回 runner 脚本内容")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if payload.get("sha256") != digest:
        raise SystemExit("runner 脚本校验不通过，已放弃写入")
    return content, digest


def write_runner(target, content, digest):
    temp_path = target + ".new"
    with open(temp_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    os.replace(temp_path, target)
    print("已写入 %s（sha256 %s…）" % (target, digest[:12]))


def main():
    reconfigure_output_streams()
    parser = argparse.ArgumentParser(description="安装 / 升级雷达测试台 runner")
    parser.add_argument("config", nargs="?", default=CONFIG_FILE_NAME)
    parser.add_argument("--no-start", action="store_true", help="只下载，不启动")
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    target = os.path.join(base_dir, RUNNER_FILE_NAME)
    config_path = os.path.join(base_dir, args.config)
    if not os.path.isfile(config_path):
        write_default_config(config_path)
        print("未找到配置文件，已生成模板：%s" % config_path)
        print(
            "请填写 base_url / api_key / projects / name / workdir / command，"
            "然后重新运行 python install_runner.py"
        )
        return

    config = load_config(config_path)
    content, digest = fetch_script(config)
    write_runner(target, content, digest)

    if args.no_start:
        print("已下载最新 runner，稍后用 python %s %s 启动" % (RUNNER_FILE_NAME, args.config))
        return

    print("启动 runner：%s %s" % (RUNNER_FILE_NAME, args.config))
    code = subprocess.call([sys.executable, target, config_path])
    raise SystemExit(code)


if __name__ == "__main__":
    main()
