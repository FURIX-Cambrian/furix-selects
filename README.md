# FURIX SELECTS · 选片台

一个跑在本机浏览器里的照片选片工作台：从 SD 卡分拣到按客户交付，全流程本地完成，不上传照片。

- **项目模式**：项目 + 客户文件夹、场次与客户、JPG+RAW 配对、框选、按客户导出（含水印预览、尺寸 / 质量）
- **客户回传**：客户发来的编号（完整名 / 纯数字 / 后几位）匹配成 RAW，写进 `选图集/`
- **交付与台账**：成品集对账、扁平 zip、年度单号、台账统计
- **省空间**：交付包批量清理、按客户归档（校验后删原图、可恢复）
- **散片 / 直出**：不建项目直接选片导出，可叠文字或 logo 水印；支持拼图导出（并列 / 序列，边距可调）
- **后台导出**：导出变成有序后台任务（任务 #1、#2…），进度条 + 随时停止，期间可继续选片；解码 / 水印 / 编码在 Web Worker 池并行
- **水印预设**：文字、logo 原图与位置等整套水印可存成多套预设，散片导出和按客户导出共用
- **大图库**：虚拟滚动 + 缩略图按视口生成 + 磁盘缓存
- **其它**：重复照片隐藏、旧项目接入、旋转翻转、EXIF 筛选

## 启动

需要 Chrome / Edge（项目模式、写文件夹、读系统字体都依赖它们）和 Python 3。

**Windows**：双击 `启动选片台.cmd`，停止用 `停止选片台.cmd`。

**macOS**：双击 `启动选片台.command`，停止用 `停止选片台.command`。
如果双击提示没有权限，在终端里执行一次：

```bash
chmod +x 启动选片台.command 停止选片台.command
```

两个平台都是：起一个只监听 `127.0.0.1` 的静态服务（端口 8731–8799 里挑一个空闲的），再用浏览器的应用窗口打开。服务信息记在 `.server.json`，再次启动会复用。

## 更新

- 双击 `更新选片台.cmd`（macOS：`更新选片台.command`）：从 GitHub 最新 Release 下载 `FURIX.zip` 并覆盖程序文件，然后重启
- 每次启动也会自动检查新版本，发现更新的会弹窗询问
- 只覆盖程序文件，不删除安装目录里的其他东西；没网 / 检查失败直接跳过，不影响启动

## 目录

```
index.html            界面
styles.css            样式
js/core.js            标记、筛选、XMP、ZIP、EXIF/RAW、图像与水印合成、拼图
js/app.js             图库、项目、回传、交付、台账、归档等交互
js/export-worker.js   后台导出 Worker（解码 / 水印 / 拼图 / 编码）
demo/                 示例图库
launcher.ps1 / stop.ps1           Windows 启动器
updater.ps1 / updater.sh          更新器（下载 FURIX.zip 并覆盖程序文件）
VERSION                           当前版本号（发版时与标签、页脚一致）
启动选片台.cmd / 停止选片台.cmd / 更新选片台.cmd     Windows 双击入口
启动选片台.command / 停止选片台.command / 更新选片台.command  macOS 双击入口
push.ps1 / 推送更新.cmd           一键提交并推送到 GitHub（Windows 双击）
使用说明.md            完整文档（含版本历史）
```

## 自检（冒烟测试）

改完代码跑一遍，30 秒左右，覆盖启动、首页、导出弹窗布局、水印比例、回传控件、HTML 与版本号一致性：

```bash
python tests/smoke.py          # 全部
python tests/smoke.py hub      # 单个用例
python tests/smoke.py --list   # 列出用例
```

只依赖本机 Chrome/Edge 和 Python，不需要 node。

## 更新到 GitHub

改完文件后双击 `推送更新.cmd`：它会列出改动、问一句说明、提交并推送，认证已经存在系统凭据里，不用再登录。

命令行等价写法：

```bash
git add -A && git commit -m "改了什么" && git push
```

## 版本

当前 **v3.18**。完整历史见 `使用说明.md` 末尾。

## 说明

照片不会离开本机；工具只读取素材，标记与项目状态写在项目目录的 `.furix-project.json` 里。
仓库默认不含许可证，如需公开分发请自行补充 LICENSE。
## 发布

打标签即触发 GitHub Actions，自动打包并挂到 Release：

```bash
git tag v3.18 && git push --tags
```

产物是 `FURIX-v3.18.zip`（不含 `.github/`、`tests/`、`.server.*`），同时附带固定名字的 `FURIX.zip` 和 `version.txt` 供自动更新使用。打标签前先确认根目录 `VERSION` 文件与标签一致（Actions 会校验，不一致直接失败）。
