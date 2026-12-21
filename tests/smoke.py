#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FURIX 选片台 · 冒烟测试

不依赖 node。只用 python + 本机 Chrome/Edge：
  1. 起一个只监听 127.0.0.1 的静态服务（测试用）
  2. 用无头浏览器打开 tests/probe.html?case=xxx 跑真实界面
  3. 把结果收回来做断言

用法：
  python tests/smoke.py            # 全部用例
  python tests/smoke.py hub export # 只跑指定用例
  python tests/smoke.py --list     # 列出用例

退出码：0 全通，1 有失败。
"""

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
]

BROWSER_CASES = ["load", "hub", "exportModal", "watermark", "pngWatermark", "returnsUi", "pePreview", "wmPresets", "exportJobs", "projectJob"]


def find_browser():
    for path in BROWSER_CANDIDATES:
        if path and os.path.isfile(path):
            return path
    return None


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def serve(port):
    handler = lambda *a, **kw: QuietHandler(*a, directory=ROOT, **kw)  # noqa: E731
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd


# canvas.toBlob 之类的真实异步会消耗虚拟时间，个别用例需要更大的预算
CASE_BUDGET = {"pngWatermark": 150000, "wmPresets": 150000, "exportJobs": 150000, "projectJob": 150000}


def run_browser_case(browser, port, case, timeout=180):
    profile = tempfile.mkdtemp(prefix="furix-smoke-")
    url = "http://127.0.0.1:%d/tests/probe.html?case=%s" % (port, case)
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-first-run",
        "--window-size=1360,900",
        "--virtual-time-budget=%d" % CASE_BUDGET.get(case, 25000),
        "--user-data-dir=" + profile,
        "--dump-dom",
        url,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        dom = proc.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return {"case": case, "ok": False, "checks": [{"label": "浏览器超时", "pass": False}]}
    match = re.search(r'<pre id="out">PROBE:(\{.*?\})</pre>', dom, re.S)
    if not match:
        tail = re.sub(r"\s+", " ", dom[-400:])
        return {
            "case": case,
            "ok": False,
            "checks": [{"label": "探针没有输出结果", "pass": False, "extra": tail}],
        }
    return json.loads(match.group(1))


def static_checks():
    """不用浏览器的检查：HTML 合法性、版本号一致性、关键 id 不重复。"""
    checks = []

    def add(label, passed, extra=None):
        checks.append({"label": label, "pass": bool(passed), "extra": extra})

    index_path = os.path.join(ROOT, "index.html")
    html = open(index_path, encoding="utf-8").read()

    ids = re.findall(r'\bid="([^"]+)"', html)
    dup = sorted({i for i in ids if ids.count(i) > 1})
    add("index.html 无重复 id", not dup, dup)

    # 标签闭合（粗略但够用：div 计数 + 常见块级标签配对）
    opens = len(re.findall(r"<div\b", html))
    closes = len(re.findall(r"</div>", html))
    add("div 开合数量一致", opens == closes, [opens, closes])

    # 版本号三处一致
    footer = re.search(r"FURIX SELECTS · (v[\d.]+) ·", html)
    doc = open(os.path.join(ROOT, "使用说明.md"), encoding="utf-8").read()
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    doc_ver = re.search(r"当前版本：\*\*(v[\d.]+)\*\*", doc)
    readme_ver = re.search(r"当前 \*\*(v[\d.]+)\*\*", readme)
    add(
        "index / 使用说明 / README 版本一致",
        footer and doc_ver and readme_ver and footer.group(1) == doc_ver.group(1) == readme_ver.group(1),
        [footer and footer.group(1), doc_ver and doc_ver.group(1), readme_ver and readme_ver.group(1)],
    )

    # 版本号唯一出处：VERSION 文件（发版时 Actions 也会校验它和标签一致）
    try:
        version_file = open(os.path.join(ROOT, "VERSION"), encoding="utf-8").read().strip().lstrip("vV")
    except OSError:
        version_file = ""
    add(
        "VERSION 与首页页脚一致",
        bool(footer) and version_file == footer.group(1).lstrip("vV"),
        [version_file, footer and footer.group(1)],
    )

    # 一键更新脚本在位（v3.15）
    for name, label in [
        ("更新选片台.cmd", "Windows 一键更新入口在"),
        ("updater.ps1", "Windows 更新逻辑在"),
        ("更新选片台.command", "macOS 一键更新入口在"),
        ("updater.sh", "macOS 更新逻辑在"),
    ]:
        add(label, os.path.isfile(os.path.join(ROOT, name)))

    launcher = open(os.path.join(ROOT, "launcher.ps1"), encoding="utf-8-sig").read()
    add("Windows 启动器会检查更新", "Test-FurixUpdateAvailable" in launcher)
    mac_launcher = open(os.path.join(ROOT, "启动选片台.command"), encoding="utf-8").read()
    add("macOS 启动器会检查更新", "furix_version_newer" in mac_launcher)

    workflow = open(os.path.join(ROOT, ".github", "workflows", "release.yml"), encoding="utf-8").read()
    add("发布流程上传固定名 FURIX.zip 与 version.txt", "FURIX.zip" in workflow and "version.txt" in workflow)

    # 资源引用带版本号（避免缓存旧文件）
    add(
        "css/js 都带 ?v= 版本号",
        len(re.findall(r'(?:styles\.css|js/core\.js|js/app\.js)\?v=', html)) == 3,
    )

    # 品牌素材在位
    for name in ["icon.svg", "word.svg", "icon-circle.svg", "icon.ico"]:
        add("assets/%s 存在" % name, os.path.isfile(os.path.join(ROOT, "assets", name)))

    # 图标资源被 index 引用
    add("favicon 引用真实图标", 'href="assets/icon.svg"' in html)

    # 客户同步入口在位（v3.13）
    for marker, label in [
        ('id="clients-scan"', "客户管理里有「重新扫描」"),
        ('id="clients-new"', "客户管理里有「新增客户」输入框"),
        ('data-action="sync-clients"', "项目菜单有「同步客户文件夹」"),
        ('id="return-dup"', "回传弹窗有「重复项」策略"),
        ('id="collide-actions"', "冲突弹窗按钮由脚本渲染"),
        ('id="pe-format"', "按客户导出有输出格式"),
        ('id="pe-collision"', "按客户导出有同名策略"),
        ('id="wm-host-pe"', "按客户导出能挂水印面板"),
        ('data-mode="png"', "散片导出有 PNG 选项"),
        ('id="export-preview"', "导出预览栏可搬动"),
        ('id="wm-preset"', "水印面板有预设下拉"),
        ('id="preset-modal"', "水印预设命名弹窗在位"),
        ('id="pe-size"', "按客户导出有尺寸选项"),
        ('id="pe-quality"', "按客户导出有质量选项"),
        ('id="collage-options"', "散片导出有拼图选项"),
        ('id="collage-gap"', "拼图边距可拖动调节"),
        ('id="task-dock"', "后台导出任务面板在位"),
    ]:
        add(label, marker in html)

    # 脚本里必须有的关键能力（防误删）
    js = open(os.path.join(ROOT, "js", "app.js"), encoding="utf-8").read()
    for marker, label in [
        ("function removeClient", "客户移除逻辑在"),
        ("function scanProjectClientFolders", "客户扫描逻辑在"),
        ("function askConflictDialog", "通用冲突弹窗在"),
        ("client-edit-del", "客户行「移除」按钮在"),
        ("function undoReturnImport", "回传撤销逻辑在"),
        ("function wmApplyPreset", "水印预设应用逻辑在"),
        ("function wmCommitPreset", "水印预设保存逻辑在"),
        ("function placePreview", "预览栏可在导出弹窗间搬动"),
        ("function wmPreviewContext", "按客户导出预览取图逻辑在"),
        ("function peWatermarkOptions", "按客户导出独立尺寸/质量参数在"),
        ("function enqueueExportJob", "后台导出任务入队在"),
        ("function createExportWorkerPool", "导出 Worker 池在"),
        ("function runScatterJob", "散片后台任务在"),
        ("function runCollageJob", "拼图后台任务在"),
        ("function runProjectJob", "按客户导出后台任务在"),
    ]:
        add(label, marker in js)

    add("导出 Worker 脚本在位", os.path.isfile(os.path.join(ROOT, "js", "export-worker.js")))
    core_js = open(os.path.join(ROOT, "js", "core.js"), encoding="utf-8").read()
    add("core 里有拼图合成", "F.collageBlob = collageBlob" in core_js)

    return {"case": "static", "ok": all(c["pass"] for c in checks), "checks": checks}


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if "--list" in argv:
        print("浏览器用例：" + " ".join(BROWSER_CASES))
        print("静态用例：static")
        return 0

    wanted = [a for a in argv if not a.startswith("-")]
    browser = find_browser()
    if not browser:
        print("找不到 Chrome / Edge，无法跑浏览器用例。")
        return 2
    print("浏览器：" + browser)

    port = free_port()
    httpd = serve(port)
    time.sleep(0.3)

    results = []
    try:
        if not wanted or "static" in wanted:
            results.append(static_checks())
        for case in BROWSER_CASES:
            if wanted and case not in wanted and "static" not in wanted:
                if case not in wanted:
                    continue
            if wanted and "static" in wanted and case not in wanted:
                continue
            print("→ " + case + " … ", end="", flush=True)
            res = run_browser_case(browser, port, case)
            results.append(res)
            print("PASS" if res.get("ok") else "FAIL")
    finally:
        httpd.shutdown()

    total = 0
    failed = 0
    print("")
    for res in results:
        mark = "PASS" if res.get("ok") else "FAIL"
        print("[%s] %s" % (mark, res.get("case")))
        for check in res.get("checks", []):
            total += 1
            if not check.get("pass"):
                failed += 1
                extra = check.get("extra")
                extra_txt = "" if extra is None else "  →  " + json.dumps(extra, ensure_ascii=False)[:300]
                print("       × " + check.get("label", "?") + extra_txt)
    passed = total - failed
    print("")
    print("%d 项检查：%d 通过，%d 失败" % (total, passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
