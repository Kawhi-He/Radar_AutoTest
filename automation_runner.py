#!/usr/bin/env python3
"""雷达测试台 —— 自动化测试执行机（runner）

用途
    本脚本部署在测试电脑上，持续轮询应用服务端领取自动化任务，
    在本地拉取最新测试脚本、执行命令，并把结果回传给服务端。

执行模式（两种，按任务内容自动选择）
    1. 用例已配置 git/脚本（按任务配置拉取执行）
       任务携带非空 gitRepo（以及 gitBranch / script）时进入该模式：
       runner 把该用例的脚本仓库缓存到 repo_cache_dir/<仓库+分支哈希>，
       复用缓存时执行 git fetch + git reset --hard origin/<branch>，
       缓存缺失或 remote 不匹配时删除后重新 git clone；
       随后在**该仓库目录**内执行任务携带的 script（占位符同下）。
       gitCommit 取该仓库目录的 git rev-parse HEAD。
    2. 未配置 per-case（回退本地工作目录模式）
       任务没有 gitRepo 时保持原有行为：
       在本地 workdir 里 git fetch + reset，按配置项 command 执行。

使用步骤
    1. 首次安装时若同目录没有 runner-config.json，install_runner.py 会自动生成一份
       配置模板；按实际环境填写：
         base_url    应用对外访问地址（线上域名，不带结尾斜杠），如 https://qa.example.com
         api_key     线上开放接口 API Key（以 Authorization: Bearer 头发送）；如网关未开启鉴权可留空字符串
         projects    项目标识列表，如 ["fall", "linkeda"]；按顺序轮流轮询，任务串行执行
                    （单项目仍可只写 project 字符串，二者取其一；项目名限
                    fall / linkeda / am / vital / door，写错会本地直接报错）
                    注意 project 只能写单个字符串，多项目请用 projects 数组
         name        执行机名称，如 雷达测试机-01；服务端按此名称派发定向任务
         git_repo    测试脚本仓库（仅作说明保留，仓库地址由 workdir 的 remote 决定）
         git_branch  回退模式下拉取的分支；用例未填 gitBranch 时也用此值兜底
         workdir     回退模式的本地工作目录，必须已经是该仓库的 git 工作副本
         command     回退模式的执行命令模板，可用占位符 {case_no} {case_name} {base_id}
                     用例已配置 git 但 script 为空时，也用它在本用例仓库目录里执行
         repo_cache_dir  按用例拉取脚本时的仓库缓存根目录，默认 ./repo-cache（不存在自动创建）
         poll_interval 轮询间隔秒数，默认 3
         max_log_chars 单次回传日志的最大字符数，默认 2000000；超长时保留头尾并在中间标注截断
         task_timeout_seconds 执行机缺省超时秒数（用例未配置时使用），默认 900；
                     用例在用例库「自动化」页签配置的超时时间优先
    2. API Key 来源：妙搭应用后台 → 开放能力 / OpenAPI → API Key 管理，创建后复制。
    3. 运行：python3 automation_runner.py runner-config.json
       脚本的 stdout / stderr 会同时打印在本终端，并回传服务端
       （用例执行页「查看日志」可预览完整日志、下载 .txt）。
    4. 常驻：
         Linux   nohup python3 automation_runner.py runner-config.json >> runner.log 2>&1 &
         Windows 用「任务计划程序」创建开机启动任务，程序填 python，参数填脚本与配置路径。

自动更新（无需手动换脚本）
    每次领任务时服务端会在响应里带上 runnerUpdate（脚本 sha256）；本地脚本
    sha256 与它不一致时，runner 自动向下拉取最新脚本、校验摘要、覆盖自身
    并重启。因此修改服务端 `server/assets/automation_runner.py` 后，各执行机
    在下一次轮询就会自动升级，不用再去手动机器上的文件。

    只更新本脚本；runner-config.json 与同目录的 runner_hooks.py 不会被覆盖。
    首次安装可用同仓库的 install_runner.py（从服务端拉取脚本并启动），
    也可以手动跑 `python automation_runner.py --self-update` 强制拉一次最新版。

设备钩子（runner_hooks.py，可选，本机自维护）
    runner 只负责轮询 / 拉脚本 / 执行命令 / 回传，设备挂载与复位交给同目录
    的 runner_hooks.py，改钩子不影响自更新：
        def before_task(ctx):   # 执行前：上电、挂载 LIN/CAN、打开程控电源等
        def after_task(ctx):    # 执行后：复位、断电、清理
    ctx 包含 runId / projectKey / version / caseNo / baseId / workdir / command /
    paramsFile / config；钩子抛异常只记日志，不阻断任务。

系统参数（项目 / 平台 / 版本）
    服务端领任务时会一并下发 params（projectKey / projectName / projectCode /
    profile / version / versionPlatform / versionCustomer / variant /
    versionCategory / casePriority / caseCat / caseArea），runner 用三种方式交给脚本：
      1. 环境变量：QA_PROJECT_KEY、QA_PROJECT_NAME、QA_PROJECT_CODE、QA_PROFILE、
         QA_VERSION、QA_VERSION_PLATFORM、QA_VERSION_CUSTOMER、QA_VARIANT、
         QA_VERSION_CATEGORY、QA_CASE_PRIORITY、QA_CASE_CAT、QA_CASE_AREA、
         QA_CASE_PLATFORMS、QA_CASE_CUSTOMERS，
         以及 QA_RUN_ID / QA_CASE_NO / QA_CASE_NAME / QA_BASE_ID / QA_GIT_COMMIT；
         QA_PARAMS 为完整 params 的 JSON 字符串。
      2. 参数文件：执行前在工作目录写入 qa_runtime_params.json
         （含 runId / caseNo / caseName / baseId / gitRepo / gitBranch /
         gitCommit / params），路径同时给到环境变量 QA_PARAMS_FILE。
         该文件不覆盖仓库里的 config.json，属于临时文件，不要提交到 git。
         另：执行前会把项目 / 平台 / 测试版本号合并写入工作目录 config.json
         的顶层字段（project / project_name / platform / test_version），保留其余
         字段与嵌套结构；文件不存在时按最小配置创建；hardware_version 由脚本
         仓库自己维护，runner 不改。写入结果写在回传日志开头，便于核对。
      3. 命令占位符：{project_key} {project_name} {project_code} {profile}
         {version} {platform} {customer} {variant} {category} {priority}
         {cat} {area} {case_platforms} {case_customers} {run_id} {params_file}
         （原有 {case_no} {case_name} {base_id} 不变）。

判定规则
    子进程输出（stdout / stderr）出现 QA_RESULT: BLOCK（大小写不敏感，冒号或
    等号均可）→ block（平台把该用例判读写为 BLOCK，脚本用于主动判定阻塞，
    如硬件未就绪）；否则命令返回码 0 → pass；非 0 → fail；
    git 拉取（fetch / reset / clone）失败或执行异常、超时 → error。

依赖
    仅使用 Python 3 标准库，无需 pip 安装。
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

DEFAULT_MAX_LOG_CHARS = 2000000
DEFAULT_TASK_TIMEOUT_SECONDS = 900
LOG_HEAD_RATIO = 0.3
PARAMS_FILE_NAME = "qa_runtime_params.json"
REPO_CONFIG_FILE_NAME = "config.json"
RUNNER_SCRIPT_PATH = "/openapi/automation/runner-script"
HOOKS_FILE_NAME = "runner_hooks.py"
BLOCK_MARKER = re.compile(r"QA_RESULT\s*[:=]\s*BLOCK", re.IGNORECASE)
SUPPORTED_PROJECTS = (
    "fall",
    "linkeda",
    "am",
    "vital",
    "door",
    "gesture",
    "cpd",
)

# 服务端 params 字段 → 脚本可读的环境变量
PARAM_ENV_KEYS = (
    ("projectKey", "QA_PROJECT_KEY"),
    ("projectName", "QA_PROJECT_NAME"),
    ("projectCode", "QA_PROJECT_CODE"),
    ("profile", "QA_PROFILE"),
    ("version", "QA_VERSION"),
    ("meterComPort", "QA_METER_COM_PORT"),
    ("versionPlatform", "QA_VERSION_PLATFORM"),
    ("versionCustomer", "QA_VERSION_CUSTOMER"),
    ("variant", "QA_VARIANT"),
    ("versionCategory", "QA_VERSION_CATEGORY"),
    ("casePriority", "QA_CASE_PRIORITY"),
    ("caseCat", "QA_CASE_CAT"),
    ("caseArea", "QA_CASE_AREA"),
    ("casePlatforms", "QA_CASE_PLATFORMS"),
    ("caseCustomers", "QA_CASE_CUSTOMERS"),
)

# 命令占位符 → params 字段
PARAM_PLACEHOLDERS = (
    ("project_key", "projectKey"),
    ("project_name", "projectName"),
    ("project_code", "projectCode"),
    ("profile", "profile"),
    ("version", "version"),
    ("meter_com_port", "meterComPort"),
    ("platform", "versionPlatform"),
    ("customer", "versionCustomer"),
    ("variant", "variant"),
    ("category", "versionCategory"),
    ("priority", "casePriority"),
    ("cat", "caseCat"),
    ("area", "caseArea"),
    ("case_platforms", "casePlatforms"),
    ("case_customers", "caseCustomers"),
)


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


def log(message):
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print("[%s] %s" % (stamp, message), flush=True)


def positive_int(value, default):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def limit_log(text, max_chars):
    """超长日志保留头部与尾部，中间插入截断说明。"""
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    head = int(max_chars * LOG_HEAD_RATIO)
    tail = max_chars - head
    omitted = len(text) - max_chars
    return "%s\n...[日志过长，已截断 %d 字符]...\n%s" % (
        text[:head],
        omitted,
        text[-tail:],
    )


def load_config(path):
    with open(path, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    required = ["base_url", "name", "workdir", "command"]
    for key in required:
        if not config.get(key):
            raise SystemExit("配置缺少必填项：%s" % key)
    raw_projects = config.get("projects")
    if isinstance(raw_projects, list):
        candidates = [str(item or "").strip() for item in raw_projects]
    else:
        raw_project = config.get("project")
        if isinstance(raw_project, list):
            candidates = [str(item or "").strip() for item in raw_project]
        else:
            candidates = [str(raw_project or raw_projects or "").strip()]
    projects = []
    for name in candidates:
        if name and name not in projects:
            projects.append(name)
    if not projects:
        raise SystemExit("配置缺少必填项：project 或 projects")
    unsupported = [name for name in projects if name not in SUPPORTED_PROJECTS]
    if unsupported:
        raise SystemExit(
            "配置含不支持的项目：%s（可选 %s）"
            % ("、".join(unsupported), " / ".join(SUPPORTED_PROJECTS))
        )
    config["projects"] = projects
    config["base_url"] = config["base_url"].rstrip("/")
    config.setdefault("api_key", "")
    config.setdefault("git_branch", "main")
    config.setdefault("git_repo", "")
    config.setdefault("poll_interval", 3)
    config.setdefault("repo_cache_dir", "./repo-cache")
    try:
        os.makedirs(config["repo_cache_dir"], exist_ok=True)
    except OSError as error:
        raise SystemExit("仓库缓存目录创建失败：%s（%s）" % (config["repo_cache_dir"], error))
    return config


def post_json(config, path, payload):
    url = config["base_url"] + path
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if config.get("api_key"):
        # 妙搭开放接口网关只认 Authorization: Bearer <API Key>，X-Api-Key 会被忽略
        headers["Authorization"] = "Bearer %s" % config["api_key"]
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace").strip()[:500]
        message = "HTTP %s %s" % (error.code, path)
        if detail:
            message += "：%s" % detail
        raise RuntimeError(message)
    return json.loads(raw) if raw else {}


def get_json(config, path):
    url = config["base_url"] + path
    headers = {}
    if config.get("api_key"):
        headers["Authorization"] = "Bearer %s" % config["api_key"]
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace").strip()[:500]
        message = "HTTP %s %s" % (error.code, path)
        if detail:
            message += "：%s" % detail
        raise RuntimeError(message)
    return json.loads(raw) if raw else {}


def local_ip():
    """取本机局域网 IP；失败返回空串，由服务端回退请求来源 IP。"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            address = sock.getsockname()[0]
            if address and not address.startswith("127."):
                return address
        finally:
            sock.close()
    except OSError:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return ""


def runner_self_path():
    return os.path.abspath(__file__)


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def apply_runner_update(config, update):
    """按服务端下发的 sha256 拉取并原子替换自身脚本，返回是否需要重启。"""
    if not isinstance(update, dict):
        return False
    target = str(update.get("sha256") or "").strip()
    if not target:
        return False
    self_path = runner_self_path()
    try:
        current = file_sha256(self_path)
    except OSError as error:
        log("自更新跳过：读取本地脚本失败（%s）" % error)
        return False
    if current == target:
        return False
    log("发现 runner 新版本（本地 %s… → 服务端 %s…）" % (current[:12], target[:12]))
    try:
        payload = get_json(config, str(update.get("path") or RUNNER_SCRIPT_PATH))
    except (urllib.error.URLError, OSError, RuntimeError, ValueError) as error:
        log("自更新跳过：拉取新脚本失败（%s）" % error)
        return False
    content = payload.get("content")
    if not isinstance(content, str) or not content.strip():
        log("自更新跳过：服务端未返回脚本内容")
        return False
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if payload.get("sha256") != digest or digest != target:
        log("自更新跳过：脚本校验不通过（下载 %s / 下发 %s）" % (digest[:12], target[:12]))
        return False
    temp_path = self_path + ".new"
    try:
        with open(temp_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temp_path, self_path)
    except OSError as error:
        log("自更新失败（%s），继续使用当前版本" % error)
        try:
            os.remove(temp_path)
        except OSError:
            pass
        return False
    log("runner 脚本已更新，准备重启")
    return True


def restart_self(config_path):
    args = [sys.executable, runner_self_path(), config_path]
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        os.execv(sys.executable, args)
    except OSError as error:
        log("自动重启失败（%s），新版本已就位，请手动重启 runner" % error)


def load_hooks():
    """加载同目录 runner_hooks.py；不存在或加载失败时按无钩子运行。"""
    path = os.path.join(os.path.dirname(runner_self_path()), HOOKS_FILE_NAME)
    if not os.path.isfile(path):
        return None
    try:
        spec = importlib.util.spec_from_file_location("runner_hooks", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as error:  # 钩子文件异常不影响主流程
        log("设备钩子加载失败，按无钩子运行：%s" % error)
        return None
    return module


def call_hook(hooks, name, context):
    if hooks is None:
        return
    func = getattr(hooks, name, None)
    if not callable(func):
        return
    try:
        func(context)
    except Exception as error:  # 钩子异常只记日志，不阻断任务
        log("设备钩子 %s 执行异常（已忽略）：%s" % (name, error))


def poll_payload(config, project):
    return post_json(
        config,
        "/openapi/automation/poll",
        {
            "projectKey": project,
            "runnerName": config["name"],
            "ip": local_ip(),
        },
    )


def poll_task(config, project):
    return poll_payload(config, project).get("task")


def report_result(config, run_id, status, text, git_commit):
    max_chars = positive_int(
        config.get("max_log_chars"), DEFAULT_MAX_LOG_CHARS
    )
    try:
        post_json(
            config,
            "/openapi/automation/report",
            {
                "runId": run_id,
                "status": status,
                "log": limit_log(text, max_chars),
                "gitCommit": git_commit,
            },
        )
    except (urllib.error.URLError, OSError, ValueError) as error:
        log("结果回传失败：%s" % error)


def run_git(repo_dir, args):
    return subprocess.run(
        ["git", "-C", repo_dir] + args,
        capture_output=True,
        text=True,
        timeout=600,
    )


def sync_repo(config):
    fetch = run_git(config["workdir"], ["fetch", "origin"])
    if fetch.returncode != 0:
        return "git fetch 失败：\n%s\n%s" % (fetch.stdout, fetch.stderr)
    reset = run_git(
        config["workdir"], ["reset", "--hard", "origin/%s" % config["git_branch"]]
    )
    if reset.returncode != 0:
        return "git reset 失败：\n%s\n%s" % (reset.stdout, reset.stderr)
    return None


def head_commit(repo_dir):
    result = run_git(repo_dir, ["rev-parse", "HEAD"])
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def repo_slug(repo, branch):
    """按仓库地址 + 分支生成稳定的缓存目录名（sha1 十六进制前 16 位）。"""
    key = "%s@%s" % (repo, branch)
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def remote_url(repo_dir):
    result = run_git(repo_dir, ["remote", "get-url", "origin"])
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def clone_repo(repo, branch, repo_dir):
    return subprocess.run(
        ["git", "clone", "--branch", branch, repo, repo_dir],
        capture_output=True,
        text=True,
        timeout=1800,
    )


def prepare_case_repo(config, repo, branch):
    """准备 per-case 脚本仓库，返回 (仓库目录, 失败说明)；成功时失败说明为 None。"""
    repo_dir = os.path.join(config["repo_cache_dir"], repo_slug(repo, branch))
    if os.path.isdir(os.path.join(repo_dir, ".git")) and remote_url(repo_dir) == repo:
        fetch = run_git(repo_dir, ["fetch", "origin"])
        if fetch.returncode != 0:
            return repo_dir, "git fetch 失败：\n%s\n%s" % (fetch.stdout, fetch.stderr)
        reset = run_git(repo_dir, ["reset", "--hard", "origin/%s" % branch])
        if reset.returncode != 0:
            return repo_dir, "git reset 失败：\n%s\n%s" % (reset.stdout, reset.stderr)
        return repo_dir, None

    # 缓存不可复用（不存在、不是仓库、或 remote 不是本用例配置的仓库）：删除后重新克隆
    if os.path.isdir(repo_dir):
        log("缓存目录不可复用，删除后重新克隆：%s" % repo_dir)
        shutil.rmtree(repo_dir, ignore_errors=True)
    log("克隆用例脚本仓库：%s（分支 %s）" % (repo, branch))
    clone = clone_repo(repo, branch, repo_dir)
    if clone.returncode != 0:
        return repo_dir, "git clone 失败：\n%s\n%s" % (clone.stdout, clone.stderr)
    return repo_dir, None


def task_params(task):
    """取服务端下发的 params，统一转成字符串，缺值给空串。"""
    raw = task.get("params")
    if not isinstance(raw, dict):
        return {}
    return {
        str(key): "" if value is None else str(value)
        for key, value in raw.items()
    }


def write_params_file(workdir, task, commit):
    """把系统参数写到工作目录的 qa_runtime_params.json，返回文件路径。"""
    payload = {
        "runId": str(task.get("runId") or ""),
        "caseNo": str(task.get("caseNo") or ""),
        "caseName": str(task.get("caseName") or ""),
        "baseId": str(task.get("baseId") or ""),
        "gitRepo": str(task.get("gitRepo") or ""),
        "gitBranch": str(task.get("gitBranch") or ""),
        "gitCommit": commit,
        "params": task_params(task),
    }
    path = os.path.join(workdir, PARAMS_FILE_NAME)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
    except OSError as error:
        log("系统参数文件写入失败（脚本仍可通过环境变量读取）：%s" % error)
        return ""
    return path


def write_repo_config(workdir, task):
    """把项目 / 平台 / 测试版本号合并写入脚本仓库 config.json，返回一行摘要。

    写入字段：project（项目型号 qa_project.code）、project_name（产品线名）、
    platform（版本平台）、test_version（测试版本号）；其余字段与嵌套结构原样
    保留，文件不存在时按最小配置创建。hardware_version 由脚本仓库自己维护，
    这里不覆盖。读取 / 写入失败不阻断执行，摘要里写明原因并随日志回传。
    """
    params = task_params(task)
    updates = {
        "test_version": params.get("version", ""),
        "project": params.get("projectCode", ""),
        "project_name": params.get("projectName", ""),
        "platform": params.get("versionPlatform", ""),
    }
    if not any(updates.values()):
        return "config.json 未写入：任务未带项目 / 平台 / 版本信息"
    path = os.path.join(workdir, REPO_CONFIG_FILE_NAME)
    data = {}
    created = not os.path.isfile(path)
    if not created:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as error:
            return "config.json 读取失败，未写入：%s" % error
        if not isinstance(data, dict):
            return "config.json 不是 JSON 对象，未写入"
    changed = False
    for key, value in updates.items():
        if value and str(data.get(key) or "") != value:
            data[key] = value
            changed = True
    if not changed and not created:
        return "config.json 已是当前项目 / 平台 / 版本：test_version=%s project=%s platform=%s" % (
            updates["test_version"],
            updates["project"],
            updates["platform"],
        )
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
    except OSError as error:
        return "config.json 写入失败（脚本可改用 QA_VERSION 等环境变量）：%s" % error
    return "%sconfig.json：test_version=%s project=%s platform=%s" % (
        "已创建 " if created else "已写入 ",
        updates["test_version"],
        updates["project"],
        updates["platform"],
    )


def verdict_of(returncode, text):
    """按脚本输出里的 QA_RESULT 标记与退出码判定结论。"""
    if BLOCK_MARKER.search(text or ""):
        return "block"
    return "pass" if returncode == 0 else "fail"


def task_env(task, params_file, commit):
    """执行子进程的环境变量：系统参数 + 用例信息。"""
    env = os.environ.copy()
    basics = {
        "QA_RUN_ID": task.get("runId"),
        "QA_CASE_NO": task.get("caseNo"),
        "QA_CASE_NAME": task.get("caseName"),
        "QA_BASE_ID": task.get("baseId"),
        "QA_GIT_COMMIT": commit,
        "QA_PARAMS_FILE": params_file,
    }
    for key, value in basics.items():
        env[key] = str(value or "")
    params = task_params(task)
    for key, env_key in PARAM_ENV_KEYS:
        env[env_key] = params.get(key, "")
    env["QA_PARAMS"] = json.dumps(params, ensure_ascii=False)
    return env


def fill_placeholders(template, task, params_file=""):
    """替换占位符，缺字段时替换为空串、不抛异常。"""
    text = template.replace("{case_no}", str(task.get("caseNo") or ""))
    text = text.replace("{case_name}", str(task.get("caseName") or ""))
    text = text.replace("{base_id}", str(task.get("baseId") or ""))
    text = text.replace("{run_id}", str(task.get("runId") or ""))
    text = text.replace("{params_file}", params_file or "")
    params = task_params(task)
    for placeholder, key in PARAM_PLACEHOLDERS:
        text = text.replace("{%s}" % placeholder, params.get(key, ""))
    return text


def build_command(config, task, params_file=""):
    return fill_placeholders(config["command"], task, params_file)


def build_case_command(config, task, params_file=""):
    """per-case 模式命令：优先用任务携带的 script，为空时回退配置里的 command。"""
    script = str(task.get("script") or "").strip() or config["command"]
    return fill_placeholders(script, task, params_file)


def execute_task(config, run_id, command, workdir, commit, task, params_file, note=""):
    case_timeout = positive_int(task.get("timeoutSeconds"), 0)
    task_timeout = case_timeout or positive_int(
        config.get("task_timeout_seconds"), DEFAULT_TASK_TIMEOUT_SECONDS
    )
    log(
        "执行命令：%s（超时 %ss，%s）"
        % (command, task_timeout, "用例配置" if case_timeout else "执行机默认")
    )
    env = task_env(task, params_file, commit)
    log(
        "系统参数：项目 %s · 版本 %s · 平台 %s"
        % (
            env.get("QA_PROJECT_KEY", ""),
            env.get("QA_VERSION", ""),
            env.get("QA_VERSION_PLATFORM", ""),
        )
    )
    hooks = load_hooks()
    hook_context = {
        "run_id": run_id,
        "project_key": env.get("QA_PROJECT_KEY", ""),
        "version": env.get("QA_VERSION", ""),
        "case_no": env.get("QA_CASE_NO", ""),
        "base_id": env.get("QA_BASE_ID", ""),
        "workdir": workdir,
        "command": command,
        "params_file": params_file,
        "config": config,
    }
    call_hook(hooks, "before_task", hook_context)
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=workdir,
            env={**env, "PYTHONIOENCODING": "utf-8"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=task_timeout,
        )
        if result.stdout:
            print(result.stdout.rstrip(), flush=True)
        if result.stderr:
            print(result.stderr.rstrip(), file=sys.stderr, flush=True)
        output = "[stdout]\n%s\n[stderr]\n%s" % (result.stdout or "", result.stderr or "")
        status = verdict_of(
            result.returncode, "%s\n%s" % (result.stdout or "", result.stderr or "")
        )
        output = "exit=%s\n%s" % (result.returncode, output)
    except subprocess.TimeoutExpired as error:
        status = "error"
        parts = []
        partial = error.output or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", "replace")
        if partial:
            parts.append(partial)
        stderr_text = error.stderr or ""
        if isinstance(stderr_text, bytes):
            stderr_text = stderr_text.decode("utf-8", "replace")
        if stderr_text:
            parts.append("[stderr]\n%s" % stderr_text)
        output = "执行超时（%ss）\n%s" % (task_timeout, "\n".join(parts))
    except OSError as error:
        status = "error"
        output = "执行异常：%s" % error

    call_hook(hooks, "after_task", hook_context)
    if note:
        output = "%s\n%s" % (note, output)
    log("执行结束，结论 %s" % status)
    report_result(config, run_id, status, output, commit)


def handle_case_task(config, task, run_id, repo):
    """per-case 模式：按任务携带的仓库/分支拉取脚本，并在该仓库目录内执行。"""
    branch = str(task.get("gitBranch") or "").strip() or config["git_branch"]
    log("用例已配置自动化脚本：%s@%s" % (repo, branch))

    repo_dir, git_error = prepare_case_repo(config, repo, branch)
    commit = head_commit(repo_dir) if os.path.isdir(repo_dir) else ""
    if git_error:
        log("脚本拉取失败，回传 error")
        report_result(config, run_id, "error", git_error, commit)
        return

    params_file = write_params_file(repo_dir, task, commit)
    config_note = write_repo_config(repo_dir, task)
    execute_task(
        config,
        run_id,
        build_case_command(config, task, params_file),
        repo_dir,
        commit,
        task,
        params_file,
        config_note,
    )


def handle_task(config, task, project):
    run_id = task.get("runId", "")
    log(
        "[%s] 领取任务 %s（%s %s）"
        % (project, run_id, task.get("caseNo", ""), task.get("caseName", ""))
    )

    repo = str(task.get("gitRepo") or "").strip()
    if repo:
        handle_case_task(config, task, run_id, repo)
        return

    git_error = sync_repo(config)
    commit = head_commit(config["workdir"])
    if git_error:
        log("脚本拉取失败，回传 error")
        report_result(config, run_id, "error", git_error, commit)
        return

    params_file = write_params_file(config["workdir"], task, commit)
    config_note = write_repo_config(config["workdir"], task)
    execute_task(
        config,
        run_id,
        build_command(config, task, params_file),
        config["workdir"],
        commit,
        task,
        params_file,
        config_note,
    )


def main():
    reconfigure_output_streams()
    force_update = "--self-update" in sys.argv[1:]
    args = [item for item in sys.argv[1:] if item != "--self-update"]
    config_path = args[0] if args else "runner-config.json"
    if not os.path.isfile(config_path):
        raise SystemExit("配置文件不存在：%s" % config_path)
    config = load_config(config_path)
    if force_update:
        try:
            payload = get_json(config, RUNNER_SCRIPT_PATH)
        except (urllib.error.URLError, OSError, RuntimeError, ValueError) as error:
            raise SystemExit("拉取最新 runner 脚本失败：%s" % error)
        update = {"sha256": payload.get("sha256"), "path": RUNNER_SCRIPT_PATH}
        if apply_runner_update(config, update):
            log("已更新到最新 runner 脚本，重新运行即可使用")
        else:
            log("当前已是服务端上的最新 runner 脚本")
        return
    log(
        "执行机 %s 启动，服务端 %s，项目 %s"
        % (config["name"], config["base_url"], "、".join(config["projects"]))
    )

    try:
        while True:
            handled = False
            for project in config["projects"]:
                try:
                    payload = poll_payload(config, project)
                except (urllib.error.URLError, OSError, RuntimeError, ValueError) as error:
                    log("[%s] 轮询失败：%s" % (project, error))
                    continue
                task = payload.get("task") if isinstance(payload, dict) else None
                if task:
                    handle_task(config, task, project)
                    handled = True
                    continue
                update = payload.get("runnerUpdate") if isinstance(payload, dict) else None
                if update and apply_runner_update(config, update):
                    log("脚本已更新，重启 runner")
                    restart_self(config_path)
                    return
            if not handled:
                time.sleep(float(config["poll_interval"]))
    except KeyboardInterrupt:
        log("已停止")


if __name__ == "__main__":
    main()
