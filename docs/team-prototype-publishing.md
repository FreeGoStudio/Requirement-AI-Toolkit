# 团队成员安装技能与发布原型

服务器已由管理员准备完毕。本说明帮助你在 Windows 上安装技能并配置发布账号，随后通过 Codex 制作和发布原型。全程使用 `prd-publisher`，无需 root、sudo、安装 Nginx 或初始化服务器。

当前是临时原型环境，文件目录和网址均带 `_tmp` 标识，不作为后续正式系统的部署路径。这里的“临时”表示用途隔离，不表示自动过期或自动删除。

已使用旧版安装包的同事：重新安装新版技能，再按第 3 节配置新的 RemoteRoot 和 BaseUrl。账号密码不变，无需初始化服务器。旧的无前缀原型链接已停用，请改发包含 `/_tmp/prototypes/` 的新链接。

## 1 准备条件

发布历史 HTML 时，旧的 localhost、回环地址或私网 IP 静态链接会按所选资源根目录转换为相对路径，保留查询参数和锚点。例如旧地址 `/pages/detail.html#success` 需要根目录内存在 `pages/detail.html`。转换仅影响发布副本，公网链接和本地源文件保持不变。缺少对应文件会报告路径并停止发布；动态拼接的 JavaScript 地址需要单独检查。

准备好 Codex、**PowerShell 7**、**Python 3.10+**、管理员提供的工具包，以及单独提供的发布密码。所有命令在 PowerShell 7（`pwsh`）中执行，不使用 Windows PowerShell 5.1。电脑需要连接内网或 VPN，安装 Python 依赖时还需要访问软件包源。

```powershell
$PSVersionTable.PSVersion
python --version
Test-NetConnection 10.94.164.176 -Port 22
Test-NetConnection 10.94.164.176 -Port 8081
```

两个端口的 `TcpTestSucceeded` 应为 `True`。22 用于 SSH 发布，8081 用于访问网页，8080 是其他服务。

## 2 安装三个技能

管理员将最新版本推送到 GitHub 的 `codex/html-prototype-output` 分支后，可在 PowerShell 中执行一条命令安装或更新，无需 Git：

```powershell
& { $ErrorActionPreference = 'Stop'; $f = Join-Path $env:TEMP ('update-requirement-toolkit-' + [guid]::NewGuid().ToString('N') + '.ps1'); Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/FreeGoStudio/Requirement-AI-Toolkit/codex/html-prototype-output/scripts/update-from-github.ps1' -OutFile $f; & (Get-Process -Id $PID).Path -NoProfile -ExecutionPolicy Bypass -File $f -Branch 'codex/html-prototype-output' }
```

会更新 prd、prd-setup 和 prototype-publish，保留本机服务器配置。更新后新开 Codex 聊天。若提示 404，联系管理员确认分支是否已推送；无需因此初始化服务器。也可使用下面的离线工具包安装方式。

解压管理员提供的工具包，在包含 `scripts`、`skills` 和 `README.md` 的目录打开 PowerShell 7，执行：

```powershell
./scripts/install-skill.ps1 -SkillName prd
./scripts/install-skill.ps1 -SkillName prd-setup
```

默认安装到 `%USERPROFILE%/.codex/skills`；设置了 `CODEX_HOME` 时安装到其 `skills` 子目录。旧版会自动备份。安装后在 Codex 新开聊天。

第一条命令安装或更新 prd 时会自动安装或更新 prototype-publish，因此两条命令即可装好三个技能。依赖沿用相同安装目录和备份设置；原有服务器配置与密码不变，不会自动初始化服务器。只发布历史 HTML 的用户可单独安装：`./scripts/install-skill.ps1 -SkillName prototype-publish`。

解压包安装无需 Git。请使用管理员提供的包含 Linux 发布功能的版本，不用旧仓库版本替代；远程安装须等待管理员确认对应分支已更新。

## 3 配置发布账号

| 项目 | 值 |
| --- | --- |
| 服务器 | `10.94.164.176` |
| SSH 端口 | `22` |
| 用户名 | `prd-publisher` |
| 密码 | 向管理员单独获取 |
| 网页端口 | `8081` |
| 发布根目录 | `/var/www/_tmp/prototypes` |
| 基础地址 | `http://10.94.164.176:8081/_tmp/prototypes` |

在 PowerShell 7 依次执行；出现 `SSH 密码` 提示时输入密码，不要把密码写进命令行、文档或聊天。

```powershell
$skillHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$publisher = Join-Path $skillHome 'skills/prototype-publish/scripts/Invoke-PrototypePublish.ps1'
if (-not (Test-Path -LiteralPath $publisher)) { throw '请先安装管理员提供的prototype-publish 技能。' }

& $publisher -Action Configure `
  -ServerAddress '10.94.164.176' `
  -SshPort 22 `
  -Username 'prd-publisher' `
  -WebPort 8081 `
  -RemoteRoot '/var/www/_tmp/prototypes' `
  -BaseUrl 'http://10.94.164.176:8081/_tmp/prototypes'

& $publisher -Action InstallRuntime
& $publisher -Action Check
```

`InstallRuntime` 仅在本机安装独立 Python 发布环境，不修改服务器。首次 Check 显示待确认的主机指纹并停止，属于预期行为。管理员已核对的 ED25519 指纹为：

```text
SHA256:/lJj80ZMRVCc9KHy0U8ywEhowA4xDtb2NlrxBqgJ0KU
```

确认显示的指纹与管理员提供的值完全一致后，执行：

```powershell
& $publisher -Action Check -TrustFingerprint 'SHA256:/lJj80ZMRVCc9KHy0U8ywEhowA4xDtb2NlrxBqgJ0KU'
```

成功输出包含 `"status": "connected"` 和 `prd-publisher` 用户信息。后续检查直接使用 `-Action Check`。指纹不一致时联系管理员，不删除已有主机记录绕过检查。

**配置至此完成，不要执行 `-Action Initialize`，不要申请 sudo 权限。**

配置和当前 Windows 用户加密的密码保存在 `%LOCALAPPDATA%/Requirement-AI-Toolkit/`，技能更新不会覆盖。每人需在自己的电脑输入密码，不复制其他人的 `server.json`。修改密码时重新运行上面的完整 Configure 命令，保留 `-WebPort 8081`，避免恢复默认端口。

## 4 使用 Codex

新开聊天，复制下面的请求并替换业务需求：

```text
$prd 帮我制作一个订单查询的交互原型，先澄清需求，再按阶段生成和评审。
本机已配置发布服务器 10.94.164.176，网页端口 8081，账号 prd-publisher。
服务器已经初始化，不执行 Initialize，不使用 root 或 sudo，不修改 Nginx。
原型更新并通过静态检查后，使用本机保存的发布配置上传，返回可分享的链接。
```

检查本机环境时可用：

```text
$prd-setup 检查本机技能和发布连接，使用本机配置的 prd-publisher 账号。
服务器已由管理员准备好，只检查本机环境和 SSH，不初始化服务器，不使用 root 或 sudo，不修改 Nginx。
```

分享返回的完整链接 `http://10.94.164.176:8081/_tmp/prototypes/<发布ID>/`。查看者不需要账号，但需能访问内网。[团队资源中心](http://10.94.164.176:8081/_tmp/prototypes/) 按更新时间分组列出[产品原型](http://10.94.164.176:8081/_tmp/prototypes/#prototypes)和[开发文档](http://10.94.164.176:8081/_tmp/prototypes/#docs)。可直接分享分类链接。

在搜索框输入原型标题、目录名、文档文件名、路径或发布 ID，结果会覆盖两个分类。可用空格组合关键词，例如 `订单 API`，再点分类缩小范围。命中文件时可直接点击文件路径打开。搜索不包含正文。新内容发布后点击“刷新列表”即可看到。

PRD 模式只发布原型及其依赖资源，需求文档、评审记录和截图不会随原型上传。开发文档可用下方独立的 Docs 模式发布。同一输出目录更新沿用同一链接；复制到另一目录或电脑会生成新发布 ID，不能用于接管原链接。

PRD 文档中的原型链接共用一个基础地址变量：发布成功后指向服务器并保留页面/状态锚点，未发布或失败时使用本地链接并显示“待发布”。分享整套本地文档时带上根目录的 prototype-links.js；无需在每个页面重复修改服务器地址。仅更新文档时可让 prd 同步链接，不必重复上传原型。

## 5 手动发布已有产物

### 开发文档目录

把可共享的 HTML 和 Markdown 放入专用文件夹，可使用子目录。更新技能后，首次使用 Markdown 时执行一次 `& $publisher -Action InstallRuntime`，然后在 Codex 中输入：

```text
$prototype-publish 把 D:\开发文档\订单 发布成网页文档目录，返回目录和单篇链接。
```

也可执行 `& $publisher -Action Publish -Mode Docs -OutputDirectory 'D:\开发文档\订单'`。不需要指定入口，未互相链接的文档也会发布。只放可信、允许站点读者访问的文档。保留本机 `.docs-publication.json`，增删文件后重发即可更新原链接。[查看文件范围和链接规则](../skills/prototype-publish/references/remote-publishing.md#上传开发文档文件夹)。

### 历史 HTML 和 PRD 原型

历史原型不必进入 PRD 流程，直接在 Codex 中使用：

```text
$prototype-publish 发布 D:\历史原型\订单，入口是 index.html。
使用本机已配置的 prd-publisher 账号和 /_tmp/prototypes 临时路径，不初始化服务器。
```

或在 PowerShell 7 中调用：

```powershell
& $publisher -Action Publish -Mode Html -OutputDirectory 'D:\历史原型\订单' -EntryPath 'index.html'
```

历史模式无需清单，只发布入口可达的页面和资源，不修改源文件。先核对入口是否链接了不应分享的其他文档。

通常由 `$prd` 自动执行。需要手动操作时，在已定义 `$publisher` 的 PowerShell 7 窗口运行：

```powershell
$outputDirectory = Read-Host '请输入本机交付目录的绝对路径'
& $publisher -Action Publish -OutputDirectory $outputDirectory
```

上述默认 Auto 命令在有 PRD 清单时发布清单产物；没有清单时按历史 HTML 处理，优先选择 index.html，否则仅在根目录有一个 HTML 时自动选取入口。发布成功后用浏览器检查中文、样式、按钮及更新内容。`published` 表示上传和 HTTP 内容检查通过，不代表交互或业务验收通过。

## 6 常见问题

| 情况 | 处理方式 |
| --- | --- |
| 找不到 Python | 安装 Python 3.10+，确认 `python --version` 可用，再 InstallRuntime。 |
| PowerShell 解析错误或乱码 | 使用 PowerShell 7，不是 Windows PowerShell 5.1。 |
| 22 或 8081 不通 | 检查内网/VPN，联系管理员核对网络，不要重新初始化服务器。 |
| 密码认证失败或无法解密配置 | 核对密码，在当前 Windows 用户下按第 3 节重新 Configure，不复制他人的配置。 |
| 要求 sudo 或初始化 | 停止该步骤，检查是否误执行 Initialize 或使用了旧技能。 |
| 发布脚本不存在 | 重新安装配套工具包中的三个技能。 |
| 依赖缺失或链接指向文档 | 让 `$prd` 修复具体引用后重试，不上传整个交付目录。 |
| 发布锁冲突 | 同一原型或汇总页更新最多等待 60 秒；不同原型上传不互斥。新版 flock 在进程退出或心跳超时后释放，不以锁文件是否存在判断占用，不自行删除 `.locks/` 文件。升级前结束旧版进程并统一更新客户端；遗留 `.publish-lock` 不再阻塞新版。 |
| 发布失败但旧链接能打开 | 可能仍是上次成功版本，不能当作本次更新成功。 |

共享账号可以修改同一发布目录内其他人的文件。只通过发布脚本维护自己的项目；需要权限隔离时由管理员分配独立账号和目录。
