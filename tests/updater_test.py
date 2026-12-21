#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FURIX 选片台 · 更新器测试（Windows）

用本地假 Release（version.txt + FURIX.zip）真的跑一遍 updater.ps1 / launcher.ps1：
  1. 直接更新：程序文件更新，项目文件 / .git 保留，.server.json 清掉
  2. 已是最新：什么都不动
  3. 旧版没有 VERSION：从首页页脚读版本号（比远端新时不更新，比远端旧时更新）
  4. 启动器自动检查：确认更新后继续启动本地服务

用法：
  python tests/updater_test.py

只在 Windows 上运行（需要 Windows PowerShell 5+）。退出码：0 全通，1 有失败。
"""

import functools
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POWERSHELL = "powershell"


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_bytes(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        return f.read()


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class ReleaseServer:
    def __init__(self, directory):
        handler = functools.partial(QuietHandler, directory=directory)
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


def build_release(release_dir, version):
    os.makedirs(release_dir, exist_ok=True)
    write_text(os.path.join(release_dir, "version.txt"), version + "\n")
    top = "FURIX-v" + version
    entries = {
        "index.html": (
            '<span class="foot-hint">FURIX SELECTS · v%s · 本地优先的选片工作流</span>\n'
            "<!-- UPDATED %s -->\n" % (version, version)
        ).encode("utf-8"),
        "js/app.js": ("// new %s\n" % version).encode("utf-8"),
        "styles.css": ("/* new %s */\n" % version).encode("utf-8"),
        "VERSION": (version + "\n").encode("utf-8"),
        "更新选片台.cmd": read_bytes("更新选片台.cmd"),
        "updater.ps1": read_bytes("updater.ps1"),
    }
    zip_path = os.path.join(release_dir, "FURIX.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(top + "/" + name, data)


def make_app(app_dir, version=None, footer_version="1.0"):
    os.makedirs(app_dir, exist_ok=True)
    for name in ("launcher.ps1", "updater.ps1", "stop.ps1"):
        shutil.copyfile(os.path.join(ROOT, name), os.path.join(app_dir, name))
    if version is not None:
        write_text(os.path.join(app_dir, "VERSION"), version + "\n")
    write_text(
        os.path.join(app_dir, "index.html"),
        '<span class="foot-hint">FURIX SELECTS · v%s · 本地优先的选片工作流</span>\n<!-- OLD -->\n'
        % footer_version,
    )
    write_text(os.path.join(app_dir, "js", "app.js"), "// old\n")
    write_text(os.path.join(app_dir, "styles.css"), "/* old */\n")
    write_text(os.path.join(app_dir, "项目A", "照片.txt"), "keep me\n")
    write_text(os.path.join(app_dir, ".git", "HEAD"), "ref: refs/heads/main\n")
    write_text(
        os.path.join(app_dir, ".server.json"),
        json.dumps({"pid": 999999, "port": 8799}),
    )


def run_script(script_name, app_dir, base_url, extra_env=None):
    env = os.environ.copy()
    env.update(
        {
            "FURIX_UPDATE_BASE": base_url,
            "FURIX_NO_UI": "1",
            "FURIX_UPDATE_YES": "1",
            "FURIX_NO_RESTART": "1",
        }
    )
    if extra_env:
        env.update(extra_env)
    # 用文件接输出而不是管道：启动器会拉起后台 Python 服务，
    # 它会继承句柄；管道会让 communicate() 一直等到服务退出。
    log_path = os.path.join(app_dir, ".test-output.log")
    with open(log_path, "wb") as log:
        try:
            proc = subprocess.run(
                [
                    POWERSHELL,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    os.path.join(app_dir, script_name),
                ],
                cwd=app_dir,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=90,
            )
            code = proc.returncode
        except subprocess.TimeoutExpired:
            code = -1
    try:
        out = read_bytes(os.path.join(app_dir, ".test-output.log")).decode("utf-8", "replace")
    except OSError:
        out = ""
    try:
        os.remove(log_path)
    except OSError:
        pass
    return code, out


def kill_server_in(app_dir):
    state = os.path.join(app_dir, ".server.json")
    if not os.path.exists(state):
        return
    try:
        info = json.loads(read_text(state))
        pid = int(info.get("pid") or 0)
        if pid:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass
    try:
        os.remove(state)
    except OSError:
        pass


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if os.name != "nt":
        print("更新器测试只在 Windows 上运行（macOS 脚本用 bash -n 做语法检查即可）。")
        return 0

    results = []

    def check(label, passed, extra=None):
        results.append(bool(passed))
        line = ("PASS  " if passed else "FAIL  ") + label
        if not passed and extra is not None:
            line += "  -> " + str(extra)
        print(line, flush=True)

    tmp = tempfile.mkdtemp(prefix="furix-update-test-")
    try:
        release = os.path.join(tmp, "release")
        build_release(release, "9.9")
        release_low = os.path.join(tmp, "release-low")
        build_release(release_low, "3.13")

        with ReleaseServer(release) as srv:
            base = "http://127.0.0.1:%d" % srv.port

            # 1. 直接更新
            app = os.path.join(tmp, "app1")
            make_app(app, "1.0")
            code, out = run_script("updater.ps1", app, base)
            check("直接更新：退出码 0", code == 0, out[-500:])
            check("直接更新：VERSION 变成 9.9", read_text(os.path.join(app, "VERSION")).strip() == "9.9")
            check("直接更新：index.html 已覆盖", "UPDATED 9.9" in read_text(os.path.join(app, "index.html")))
            check("直接更新：js/app.js 已覆盖", "new 9.9" in read_text(os.path.join(app, "js", "app.js")))
            check("直接更新：中文文件名脚本已覆盖", os.path.isfile(os.path.join(app, "更新选片台.cmd")))
            check(
                "直接更新：项目文件原样保留",
                read_text(os.path.join(app, "项目A", "照片.txt")) == "keep me\n",
            )
            check("直接更新：.git 保留", os.path.isfile(os.path.join(app, ".git", "HEAD")))
            check("直接更新：.server.json 已清理", not os.path.exists(os.path.join(app, ".server.json")))

            # 2. 已是最新
            app2 = os.path.join(tmp, "app2")
            make_app(app2, "9.9", "9.9")
            code, out = run_script("updater.ps1", app2, base)
            check("已是最新：退出码 0", code == 0, out[-300:])
            check("已是最新：文件没被覆盖", "OLD" in read_text(os.path.join(app2, "index.html")))
            check("已是最新：app.js 没被覆盖", read_text(os.path.join(app2, "js", "app.js")) == "// old\n")

            # 3. 旧版没有 VERSION：从页脚读版本号
            app3 = os.path.join(tmp, "app3")
            make_app(app3, None, "3.14")
            code, out = run_script("updater.ps1", app3, base)
            check("旧版读页脚：比远端旧会更新", code == 0 and "UPDATED 9.9" in read_text(os.path.join(app3, "index.html")))

            # 4. 启动器自动检查 + 更新
            app4 = os.path.join(tmp, "app4")
            make_app(app4, "1.0")
            try:
                code, out = run_script(
                    "launcher.ps1",
                    app4,
                    base,
                    extra_env={"FURIX_NO_BROWSER": "1"},
                )
                check("启动器检查：退出码 0", code == 0, out[-500:])
                check("启动器检查：VERSION 变成 9.9", read_text(os.path.join(app4, "VERSION")).strip() == "9.9")
                check("启动器检查：index.html 已覆盖", "UPDATED 9.9" in read_text(os.path.join(app4, "index.html")))
                check("启动器检查：项目文件保留", os.path.isfile(os.path.join(app4, "项目A", "照片.txt")))
            finally:
                kill_server_in(app4)

        with ReleaseServer(release_low) as srv2:
            base_low = "http://127.0.0.1:%d" % srv2.port
            app5 = os.path.join(tmp, "app5")
            make_app(app5, None, "3.14")
            code, out = run_script("updater.ps1", app5, base_low)
            check(
                "旧版读页脚：比远端新时不更新",
                code == 0 and "OLD" in read_text(os.path.join(app5, "index.html")),
                out[-300:],
            )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for ok in results if ok)
    print()
    print("%d/%d 项通过" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
