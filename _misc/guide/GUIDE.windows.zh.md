# CoinCock Windows 入门指南

[返回中文 README](../../README.zh.md#入门指南)

第一次使用 CoinCock，建议先按本指南安装并连接桌面客户端，确认能正常使用后，再设置手机或平板客户端。

> [!TIP]
> 看不懂某一步或遇到报错时，可以把那一小段发给您习惯使用的 AI，请它按您的电脑系统一步一步解释。注意不要直接发送服务器密码、密钥和设备授权码等。

## 1. 买一台 VPS

VPS 是一台可以从您自己的电脑上远程操作的云电脑/服务器。CoinCock 的主体必须安装在 VPS 上。

您购买的 VPS 的配置至少是：<br>

| 配置项 | 至少需要 |
| --- | --- |
| CPU | **1 vCPU** |
| 内存 | **1 GB** |
| 数据传输流量 | **500 GB** |
| 硬盘 | **5 GB** |

<details>
<summary>💡 <strong>硬盘和 CPU 说明</strong>（点击展开／收起）</summary>

其中，NVMe固态硬盘 > SSD固态硬盘 > HDD机械硬盘

1 vCPU 也称为1个共享CPU。服务商将一台物理服务器的 CPU 算力按份切分后，分配给各个虚拟机，一份标准份额即是 1 vCPU。
共享 CPU 的优点是价格低，缺点是同一台宿主机上的其他虚拟机"邻居"可能和你抢夺 CPU 算力，导致你的 CPU 性能下滑，执行卡顿。关键的指标是 "Steal Time (st)" ( 大厂商的 vCPU 通常 st 极低 )
与 共享CPU 并列的概念是 独占CPU / 专用CPU，价格更高，本项目也用不着这么高的性能。<br>

</details>

Coincock并不需要很高的配置。正常情况下，**在上述的最低配置的 VPS 上运行已经足够流畅**。升级配置带来的效果并不明显，还会显著增加预算。

<details>
<summary>🖥️ <strong>查看低价套餐和机房地区</strong>（点击展开／收起）</summary>

低预算用户可以从下列服务商的低价套餐看起。

- [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/) - 滑到下方 "虚拟服务器 - Linux/Unix" 区
—— 可选 7 美元 套餐 ( 1 GB 内存 + 2 vCPUs + 2 TB 数据传输 + 40 GB SSD )
- [Akamai Cloud（Linode）](https://www.akamai.com/products/cloud-computing) - 滑到下方 "Shared CPU plans" 区
—— 可选 5 美元 Nanode 1 GB 套餐 (  1 GB 内存 + 1 vCPUs + 1 TB 数据传输 + 25 GB SSD )
- [DigitalOcean](https://www.digitalocean.com/pricing/droplets#basic-droplets) - 滑到下方 "Basic Droplets" 区
—— 可选 6 美元 套餐 (  1 GB 内存 + 1 vCPUs + 1 TB 数据传输 + 25 GB SSD )
- [Vultr](https://www.vultr.com/pricing/compute/#cloud-compute) - 选择 "Cloud Compute" 区
—— 可选 5 美元 vc2-1c-1gb 套餐 (  1 GB 内存 + 1 vCPUs + 1 TB 数据传输 + 25 GB SSD )
- [Kamatera](https://www.kamatera.com/pricing/) - 滑到下方选择 "Customized" 区
—— 可选 4 美元 Type A Availability 套餐 ( 1GB 内存 + 1vCPUs + 5 TB 数据传输 + 20 GB NVMe )
( 注 : 官方专门标注该套餐"没有任何资源保证"，因此高峰期性能可能受限 )

> 以上列出的大型云服务器厂商**并非广告**，而是在按服务商体量大致排序，它们每个都默认提供一个IPv4地址。
> （ 如果不是IPv4地址，Coincock 的 Webhook 等部分功能无法使用 ）
>
> 中小型厂商的资源通常更加紧张，虽然价格可能更低，但可能无法提供 IPv4 地址，共享CPU的 Steal Time 问题可能也更严重。
>
> 但大型厂商也有一个问题：如果您注册的资料不够 "可信" ( 例如 IP 的质量，付款方式的质量，手机号码的质量，以及这些资料的地理一致性 )，可能会无法成功注册，即便注册成功也可能被关户 ( 这是大型厂商的行业惯例 )

选择机房所在地区时，应该在下面两个因素之间权衡：

1. 距离您经常使用的交易所的服务器机房的所在地区是否更近
2. 对于您经常使用的宽带网络或代理节点的网络优化是否更好

( 如果您是亚洲用户，"日本-东京"通常是不错的选择 )

</details>

选择您购买的 VPS 的系统时，需要在以下选择中任选一个：

- Ubuntu 22.04 LTS ( 一些服务商简称 "Ubuntu 22" )
- Ubuntu 24.04 LTS ( 一些服务商简称 "Ubuntu 24" )
- Ubuntu 26.04 LTS ( 一些服务商简称 "Ubuntu 26" )

请注意，必须选择 Ubuntu 22 及以上的版本，不要错误选择 Windows 或 Debian 服务器。

**如果服务商让您在「密码」和「SSH 密钥」之间选择服务器的登录方式，请选择「密码」**

完成付款后，请在服务商的 VPS 详情页找到以下两项信息，并把它们保存在安全的地方。

| 需要保存 | 在哪里找 |
| --- | --- |
| **公网 IP 地址** | 在 VPS 详情页查看，样子类似 `203.0.113.10`。 |
| **服务器密码** | 使用您购买时设置的密码，或服务商为您生成的密码。 |

## 2. 在您的电脑上登录 VPS

接下来用您自己电脑上，远程连接 VPS。\
如果命令中显示的是示例地址，请先换成您自己的 VPS 公网 IP。`root` 是 VPS 上的管理员用户名，主流 VPS 通常会提供这个账号。

点击任务栏上的「开始」，搜索 `PowerShell`，点击打开。把下面这行命令粘贴到 PowerShell 里，替换 IP 地址，再按回车。

```powershell
ssh -o PreferredAuthentications=password root@203.0.113.10
```

> 首次连接可能会显示服务器的 SSH 指纹，并询问 `Are you sure you want to continue connecting`。检查连接的 IP 地址，服务商提供了 SSH 指纹时也一起核对。确认后输入 `yes`，按回车。)

看到密码提示后，可以手动逐字符输入您设置的服务器密码，再按回车。\
也可以在复制密码后，右键单击输入密码的区域，然后回车。

> 鼠标右键单击在 PowerShell 里具有「粘贴」的功能。\
> PowerShell 在输入密码时，通常连星号都不显示，完全是一片空白，什么也看不到，这是正常的，照常完成输入或粘贴，然后回车即可

看到类似 `root@服务器名称:~#` 的提示符，就已经登录成功。\
从这时起，您在这个窗口里输入的命令会在 VPS 上运行。

> 如果输入命令时很卡顿，这是正常的，因为您电脑的网络提供商可能并没有对 VPS 的网络提供专项优化。必要时，使用和您的 VPS 选择的机房位于 **相同或相近的地区** 的代理节点。
> 要回到自己电脑的 PowerShell，输入 `exit` 并按回车，也可以另外打开一个 PowerShell 窗口，两个窗口彼此独立。

## 3. 一键安装 CoinCock 后端

回到刚才登录 VPS 的 PowerShell 窗口。确认看到 `root@服务器名称:~#`，然后粘贴下面整行命令并按回车。

```bash
( set -e; if ! command -v curl >/dev/null; then apt-get update; apt-get install -y curl; fi; work=$(mktemp -d); cd "$work"; trap 'rm -f -- coincock-install-zh.sh coincock-install-zh.sh.sha256; cd /; rmdir -- "$work"' EXIT; url=https://github.com/Coin-Cock/coincock/releases/latest/download; curl -fsSL -O "$url/coincock-install-zh.sh" -O "$url/coincock-install-zh.sh.sha256"; sha256sum -c coincock-install-zh.sh.sha256; bash coincock-install-zh.sh )
```

按回车后，耐心等待进度走完，这个过程可能长达数十分钟。\

> [!NOTE]
> 一键安装会自动从 GitHub 下载、校验并安装后端，正常执行时只需等它完成。如果还停在 SSH 的 `Are you sure you want to continue connecting` 提示，请先按第 2 步核对并输入 `yes`。看到 `root@服务器名称:~#` 后，再粘贴安装命令。客户端需要的确认见第 4 步。

安装完成后，翻到窗口底部的「首次连接」，在下一步使用终端显示的这三项信息。

| 从终端复制 | 第 4 步填到客户端 |
| --- | --- |
| **服务器 IP 地址** | 服务器地址 |
| **监听端口**，默认 `27841` | 端口 |
| **设备授权码**，有效期 10 分钟 | 授权码 |

> [!IMPORTANT]
> **先别关闭这个窗口，也先别输入 `exit`！** 接下来可能需要回到这个窗口生成新授权码。如果您打算做第 5 步，也会继续用这个已经登录 `root` 的窗口。

### 以后怎样登录服务器做日常运维

以后要查看日志、检查服务状态或生成新的授权码，在自己的电脑上新开一个 PowerShell 窗口，运行下面的命令。如果命令中还是示例地址，请换成您自己的 VPS 公网 IP。

```powershell
ssh coincock-ops@203.0.113.10
```

看到密码提示后，输入安装时登录 `root` 所用的 VPS 密码，再按回车。输入或粘贴密码时，终端不会显示字符或星号。登录成功后，提示符会以 `coincock-ops@` 开头。

**更推荐按第 5 步配置 SSH 免密登录。** 配置一次后，从这台电脑登录就可以用 SSH 密钥，省去每次输入 VPS 密码。如果您的 VPS 只允许用 SSH 密钥登录，请直接按第 5 步操作。

### 为什么以后需要登录服务器？

平时使用桌面客户端时，您不用一直开着 SSH 窗口。需要为新设备生成授权码、排查连接问题、查看后端日志，或者手动重启服务时，再用 `coincock-ops` 登录服务器。登录后输入 `coincock help` 并按回车，即可查看可用的运维指令及各自的用途。

## 4. 下载桌面客户端并连接

### 下载并安装

[下载最新版 Windows 桌面客户端（x64）](https://github.com/Coin-Cock/coincock/releases/latest/download/coincock-frontend-windows-x64.exe)

双击下载的 `.exe`，跟着安装向导走，装好后打开 CoinCock。

### 把 VPS 的连接信息填进去

打开 CoinCock 的连接页面，填写第 3 步显示的 **服务器 IP 地址**和**监听端口**。将「授权码」下方的所有行一次复制并粘贴到授权码栏，再点击连接。授权码换行属于正常显示。

> [!TIP]
> 授权码的有效期为 10 分钟。
> 回到刚才保留的 VPS 窗口，输入 `coincock get auth` 并按回车。把新生成的授权码粘贴进客户端，再试一次。

### 遇到确认或授权提示

- **电脑询问是否允许打开应用或继续安装**：先确认打开的是上面官方链接下载的 CoinCock 安装包，再按系统提示允许。系统如果要求管理员确认，请使用您自己电脑的管理员账号。
- **客户端询问是否信任服务器证书**：核对弹窗显示的 HTTPS 地址和端口，与 VPS 终端中的连接信息一致时，点击「信任并连接」。证书信任仅在 CoinCock 中对这个地址和端口生效。同一根 CA 自动续签时，客户端会继续使用原有授权。更换根 CA 后，请获取新的授权码并重新确认。

如果还是连不上，请核对 IP、端口和授权码，并确认 VPS 防火墙已放行客户端使用的 TCP `27841` 端口。

<details>
<summary><strong>查看防火墙放行和验证步骤</strong> (通常无需检查)</summary>

CoinCock 桌面客户端默认连接 **TCP 27841**。如果第 3 步显示了其他端口，下面的规则和命令都换成实际端口。VPS 服务商的公网防火墙和 Ubuntu 内的防火墙可能同时生效。启用了哪一层，就检查哪一层；两层都启用时，两层都要允许连接。

**第一层：在 VPS 服务商后台检查入站规则**

1. 登录购买 VPS 的网站，打开这台 VPS 的详情页，找到「防火墙」「安全组」或「网络」里的「入站规则」。如果规则列表在单独的页面，先确认您查看的是已经绑定到这台 VPS 的防火墙或安全组。
2. 查看是否已有一条允许 **入站 TCP 27841** 的规则，并且「来源」包含您电脑当前网络的公网 IP。没有符合的规则时，新增一条：**方向选入站，操作选允许，协议选 TCP，目标端口填 27841**。如果有「端口起始／结束」，两项都填同一个端口。
3. 「来源」优先填电脑当前网络的公网 IP，单个 IPv4 后加 `/32`，单个 IPv6 后加 `/128`。来源是发起连接的设备的公网 IP，不是 VPS 的 IP。如果来源会变且您需要从不同网络接入，可以选择允许任意 IPv4（`0.0.0.0/0`）；只有使用 IPv6 接入时才需要配置对应的 IPv6 来源。保存规则，确认它允许匹配的连接通过。如果服务商后台明确显示这台 VPS 未启用公网防火墙，直接检查 Ubuntu。

**第二层：在 Ubuntu 终端检查 UFW**

回到第 3 步保留的 **VPS 管理员终端**，运行：

```bash
sudo ufw status verbose
```

如果显示 `Status: active`，查看是否已有适用的 `27841/tcp` 放行规则。没有就运行下面的命令，再核对输出中有对应的 `ALLOW IN` 规则。如果想限制来源，可将第一行换成 `sudo ufw allow from 客户端公网IP to any port 27841 proto tcp`，并填入真实公网 IP。

```bash
sudo ufw allow 27841/tcp
sudo ufw status verbose
```

如果显示 `Status: inactive` 或找不到 `ufw`，说明 UFW 未在运行，无需为了此步骤开启它。若您另有防火墙管理工具，也要在实际生效的工具里核对入站规则。保留现有的 SSH 放行规则，服务器内部使用的 `27941` 无需对公网开放。

**在自己的电脑上验证连接**

另开一个 PowerShell 窗口，不要在 SSH 会话里运行下面的命令。把示例 IP 换成 VPS 的公网 IP。

```powershell
Test-NetConnection -ComputerName 203.0.113.10 -Port 27841
```

看到 `TcpTestSucceeded : True`，说明这台电脑能连到该端口。如果测试失败，先回 VPS 运行 `sudo ss -ltn 'sport = :27841'`。没有 `LISTEN` 表示服务还没在该端口监听；只监听 `127.0.0.1` 或 `::1` 也无法从公网直连。若监听正常，重新核对公网地址、两层入站规则和规则里的来源 IP。TCP 测试通过后，如果客户端仍然连不上，再核对连接信息和授权码。

</details>

## 5. 配置日常运维的免密登录（可选）

如果您打算以后每次远程登录后端服务器上的运维账号 `coincock-ops` 时都使用密码，请按照「第 3 步：一键安装 CoinCock 后端」末尾的命令登录。默认初始密码与安装时的 `root` 密码相同。\
此时，可以直接跳过本步，并关闭先前保留的 `root` 窗口。

如果您希望以后更便捷地免密登录 CoinCock 服务器，只需双击一个脚本，或者单击固定到任务栏的快捷方式，请保留 `root` 窗口，下面会用它登记 SSH 公钥。

| 安装器创建的账号 | 用途 |
| --- | --- |
| `coincock-ops` | 供您登录，查看状态、重启 CoinCock、查看日志或领取设备授权码。 |
| `coincock-app` | 在后台运行 CoinCock，处理策略和任务。 |
| `coincock-proxy` | 接收客户端的 HTTPS 连接，再转发给后端。 |

把账号分开，可以让每个服务只拿到自己需要的权限。后端和连接入口会随 VPS 启动，关闭终端后仍会继续运行。设置好后，日常管理 CoinCock 只需登录 `coincock-ops`。

**在新开的本机 PowerShell 里生成密钥。** 保留之前的窗口，打开一个新的 PowerShell 窗口，看到以 `PS` 开头的提示符后，运行下面两行。问您要不要设置密钥口令时，直接按两次回车。若提示同名文件已存在，输入 `n` 保留原密钥。

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.ssh" | Out-Null
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\coincock-ops-ed25519"
```

**让 VPS 准备接收公钥。** 回到之前保留的 VPS 窗口，确认看到 `root@服务器名称:~#`。把下面整行粘贴进去，按回车，等它提示「请粘贴公钥并按回车」。

```bash
install -d -m 700 -o coincock-ops -g coincock-ops /home/coincock-ops/.ssh && runuser -u coincock-ops -- bash -c 'umask 077; read -r -p "请粘贴公钥并按回车：" key && [[ $key == ssh-ed25519\ * ]] && { grep -qxF -- "$key" ~/.ssh/authorized_keys 2>/dev/null || printf "%s\n" "$key" >> ~/.ssh/authorized_keys; } && printf "公钥登记成功\n"'
```

**从本机复制公钥，再粘贴到 VPS。** 切回刚才新开的本机 PowerShell 窗口，运行下面一行，把公钥复制到剪贴板。回到正在等公钥的 VPS 窗口，单击鼠标右键粘贴，按回车。看到「公钥登记成功」就可以继续。

```powershell
(Get-Content -Raw -Encoding utf8 "$env:USERPROFILE\.ssh\coincock-ops-ed25519.pub").Trim() | Set-Clipboard
```

**保存双击登录脚本。** 新建一个文本文档，粘贴下面三行 ( 把 IP 地址改成您自己的 )。随后文件名改为 `CoinCock-ops.cmd`。

```bat
@echo off
ssh -o BatchMode=yes -o IdentitiesOnly=yes -i "%USERPROFILE%\.ssh\coincock-ops-ed25519" coincock-ops@203.0.113.10
if errorlevel 1 pause
```

双击桌面上的 `CoinCock-ops.cmd`。看到 `coincock-ops@服务器名称:~$` 后，输入 `coincock help` 并按回车，就可以获得 `coincock` 指令列表。退出时输入 `exit` 并按回车。

> **固定到任务栏或开始菜单**
>
> 按住 `Shift` 右键单击桌面上的 `CoinCock-ops.cmd`，选择「复制文件地址」（有些版本显示为「复制为路径」）。再右键单击桌面空白处，选择「新建」→「快捷方式」。在位置栏先输入 `cmd.exe /c` 和一个空格，再粘贴刚才复制的文件地址，保留地址两边的双引号。点「下一步」，将快捷方式命名为 `CoinCock 运维`，点「完成」。
>
> - **任务栏**：右键单击新建的快捷方式，选择「固定到任务栏」。Windows 11 上如果没看到这个选项，先点「显示更多选项」。
> - **开始菜单**：按 `Win + R`，输入 `shell:programs` 并按回车。把新建的快捷方式复制到打开的文件夹。以后可以在「开始」菜单搜索 `CoinCock 运维`，也可以右键单击搜索结果，选择「固定到开始屏幕」。

## 6. 用模拟盘跑第一条任务

1. 在客户端进入「账号管理」，添加交易账号。平台支持时，先添加一个模拟盘或测试网账号 (记得激活 Demo 按钮)。API 凭据只授予该任务需要的权限，无需提币时关闭提币权限。
2. 先创建一个简单的任务，确认交易所、账号、市场类型、交易对和方向都选对了。
3. 运行后到交易平台核对订单、成交和仓位。先熟悉触发、取消和结果反馈，再决定要不要接入实盘。

### 继续设置手机或平板

桌面客户端连通后，如果还要用苹果手机或平板操作同一台服务器，请继续阅读 [iPhone 与 iPad 移动端配置](GUIDE.iphone-ipad.zh.md)。
