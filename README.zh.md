<p align="center">
  <img src="_misc/coincock-banner.png" width="480" alt="CoinCock 金色标志">
</p>

<h1 align="center">CoinCock</h1>

---

<p align="center">界面友好的 加密货币 + 预测市场 自动化交易机器人 及 策略组合器</p>

<p align="center">
  <a href="../../releases"><img alt="GitHub 发布附件总下载量" src="https://img.shields.io/github/downloads/Coin-Cock/coincock/total?label=%E4%B8%8B%E8%BD%BD%E9%87%8F&amp;logo=github&amp;color=2f81f7"></a>
  <a href="https://t.me/coincock_app"><img alt="Telegram 群组" src="https://img.shields.io/badge/Telegram-加入群组-2CA5E0?logo=telegram"></a>
  <a href="https://discord.gg/H3ZWZ7kBwy"><img alt="Discord 群组" src="https://img.shields.io/badge/Discord-加入群组-5865F2?logo=discord&amp;logoColor=white"></a>
  <a href="https://x.com/CoinCockApp"><img alt="X 官方账号" src="https://img.shields.io/badge/X-官方账号-171515?logo=x&amp;logoColor=white"></a>
  <a href="https://coincock.app/"><img alt="CoinCock 官网" src="https://img.shields.io/badge/CoinCock-官网-AF8848"></a>
  <a href="https://coincock.app/demo/?lang=zh"><img alt="在线体验 CoinCock 界面" src="https://img.shields.io/badge/CoinCock-体验界面-AF8848"></a>
</p>

<p align="center"><a href="README.en.md">English</a> · <kbd><strong>中文</strong></kbd></p>

<p align="center"><a href="_misc/SPONSOR.md">赞助 CoinCock</a></p>

CoinCock 是一款免费的，对新手十分友好的，开发者非常乐于接受意见交易系统。<br>
您可以在可视化、模块化的界面里，将信号、交易条件、执行动作等原子组件自由搭配，以搭建属于自己的交易策略。只需付出极低的心智负担，永远无需编写代码。<br>
CoinCock 支持多个平台的现货、永续合约和预测市场的交易，支持监控交易所原生行情 与 Webhook 信号，支持监控多个社交媒体的信息、新闻，并和交易任务无缝衔接。

**重要提示。** 本项目源码可见，仅限个人非商业使用。依据[许可证](LICENSE)下载、克隆、修改或使用本软件，即声明您符合第 5.1 节的全部许可资格条件，包括经常居所、实际所在地及访问或运行地点等限制。不符合条件时，本许可证不授予下载或使用许可。软件不提供投资建议，自动化交易可能造成财产损失。

## 入门指南

请根据您自己的个人电脑的系统，打开对应指南后，按说明完成安装和连接。

**[我是 Mac 用户](_misc/guide/GUIDE.mac.zh.md)**　·　**[我是 Windows 用户](_misc/guide/GUIDE.windows.zh.md)**　·　**[我是 Linux 用户](_misc/guide/GUIDE.linux.zh.md)**

**打算在 iPhone 或 iPad 上使用？** 桌面客户端连通后，请继续阅读[移动端配置说明](_misc/guide/GUIDE.iphone-ipad.zh.md)，绑定域名并把 CoinCock 添加到主屏幕。

> 熟悉 Linux / VPS 操作？可直接查看下方的 **[快速部署](#快速部署)**。

## 快速部署

如果您已有 Ubuntu VPS，并且熟悉命令行操作，可以用 `root` 登录 VPS，执行以下命令一键安装。

```bash
( set -e; if ! command -v curl >/dev/null; then apt-get update; apt-get install -y curl; fi; work=$(mktemp -d); cd "$work"; trap 'rm -f -- coincock-install-zh.sh coincock-install-zh.sh.sha256; cd /; rmdir -- "$work"' EXIT; url=https://github.com/Coin-Cock/coincock/releases/latest/download; curl -fsSL -O "$url/coincock-install-zh.sh" -O "$url/coincock-install-zh.sh.sha256"; sha256sum -c coincock-install-zh.sh.sha256; bash coincock-install-zh.sh )
```

第一次部署或还不熟悉 VPS 操作？请从[入门指南](#入门指南)开始，按步骤完成安装和连接。

## 许可证

完整的许可、地域和主体资格、风险及责任条款见 [LICENSE](LICENSE)。

## 参与贡献

欢迎提交 Pull Request，也欢迎报告 Bug、提出功能需求、分享使用经验和产品思路。

提交 Pull Request 时，请确保改动维护交易系统的安全性，保留改动范围之外的现有行为，并验证所涉及的模块能够可靠协作。涉及前端时，请沿用项目现有的交互模式和 UI 风格。请在说明中简要写明改动目的、影响范围和验证方式。如果有意改变现有行为，请说明用户会感受到哪些变化。

您也可以通过 [GitHub Issues](https://github.com/Coin-Cock/coincock/issues) 反馈问题或提出需求，也可以在 [GitHub Discussions](https://github.com/Coin-Cock/coincock/discussions) 或下方的社区群组交流想法。

## 社区与联系

- **Telegram 群组** [加入 CoinCock Telegram](https://t.me/coincock_app)
- **Discord 群组** [加入 CoinCock Discord](https://discord.gg/H3ZWZ7kBwy)
- **X 官方账号** [@CoinCockApp](https://x.com/CoinCockApp)
- **GitHub** [CoinCock 项目仓库](https://github.com/Coin-Cock/coincock)
- **请求帮助** [support@coincock.app](mailto:support@coincock.app)
- **商务合作与法律事务** [contact@coincock.app](mailto:contact@coincock.app)
- **安全与逻辑漏洞反馈** [security@coincock.app](mailto:security@coincock.app)

## 致谢

> <sub>🥔 **特别感谢 李哥 在交易思想、经验和产品需求上给予的鼎力支持。** <a href="https://x.com/hazenlee">@hazenlee</a></sub>>
>
> <sub>❤️ **特别感谢 拖拖 在宣传和推广上提供的鼎立支持。**</sub>
>
> <sub>🐓 感谢鸡友们的参与、支持、反馈。</sub>
>
> <sub>感谢 [LINUX DO](https://linux.do/) 为开源项目提供交流和推广的平台。</sub>

## 界面预览

<p align="center">
  <img src="_misc/Example%20image/01%20%E5%BC%BA%E5%A4%A7%E5%A5%BD%E7%94%A8%E7%9A%84%E7%A4%BE%E4%BA%A4%E5%AA%92%E4%BD%93%E7%9B%91%E6%8E%A7%20%E5%92%8C%20%E8%BD%BB%E6%9D%BE%E8%AE%B0%E5%BD%95%E4%BD%A0%E5%85%B3%E6%B3%A8%E7%9A%84KOL%E7%9A%84%E5%96%8A%E5%8D%95%E5%8E%86%E5%8F%B2.png" width="840" alt="强大好用的社交媒体监控，轻松记录你关注的 KOL 的喊单历史"><br>
  <strong>强大好用的社交媒体监控，轻松记录你关注的 KOL 的喊单历史</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/02%20%E8%87%AA%E5%8A%A8%E5%8C%96%E7%9A%84%E5%88%86%E4%BB%93%E7%AE%A1%E7%90%86%20%E5%92%8C%20%E8%AF%A6%E7%BB%86%E7%9A%84%E6%97%A5%E5%BF%97.png" width="840" alt="自动化的分仓管理 和 详细的日志"><br>
  <strong>自动化的分仓管理 和 详细的日志</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/03%20%E5%A4%9A%E5%AE%A2%E6%88%B7%E7%AB%AF%E5%90%8C%E6%97%B6%E5%9C%A8%E7%BA%BF%EF%BC%8C%E8%87%AA%E5%8A%A8%E5%90%8C%E6%AD%A5%EF%BC%8C%E5%88%86%E5%88%AB%E4%BF%9D%E7%95%99%E7%8B%AC%E7%AB%8B%E9%85%8D%E7%BD%AE.png" width="840" alt="多客户端同时在线，自动同步，分别保留独立配置"><br>
  <strong>多客户端同时在线，自动同步，分别保留独立配置</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/04%20%E5%A4%9A%E5%8A%9F%E8%83%BD%E5%BF%AB%E6%8D%B7%E9%94%AE%20%E5%92%8C%20%E5%9C%A8%E5%8E%9F%E4%B8%8D%E6%94%AF%E6%8C%81%E7%9A%84%E4%BA%A4%E6%98%93%E6%89%80%E5%AE%9E%E7%8E%B0%E8%BF%BD%E5%8D%95%20%E5%92%8C%20%E6%89%93%E7%A0%B4TWAP%E4%B8%8B%E5%8D%95%E9%87%8F%E8%A6%81%E6%B1%82%E9%99%90%E5%88%B6.png" width="840" alt="多功能快捷键 和 在原不支持的交易所实现追单 和 打破TWAP下单量要求限制"><br>
  <strong>多功能快捷键 和 在原不支持的交易所实现追单 和 打破TWAP下单量要求限制</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/05%20%E8%AF%A6%E7%BB%86%E7%9A%84%E5%8F%AF%E9%85%8D%E7%BD%AE%E5%81%8F%E5%A5%BD%E9%80%89%E9%A1%B9.png" width="500" alt="详细的可配置偏好选项"><br>
  <strong>详细的可配置偏好选项</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/06%20%E5%8F%AF%E8%81%94%E5%8A%A8%E8%AE%A1%E7%AE%97%E7%9A%84%E8%AD%A6%E6%8A%A5%E4%BB%BB%E5%8A%A1.png" width="500" alt="可联动计算的警报任务"><br>
  <strong>可联动计算的警报任务</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/07%20%E5%8F%AF%E8%B7%A8%E6%89%80%E5%90%88%E6%88%90%E7%9A%84%E4%BB%93%E4%BD%8D%E6%80%BB%E8%A7%88%E5%8F%8A%E5%8E%86%E5%8F%B2%E6%94%B6%E7%9B%8A%E6%9B%B2%E7%BA%BF.png" width="500" alt="可跨所合成的仓位总览及历史收益曲线"><br>
  <strong>可跨所合成的仓位总览及历史收益曲线</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/08%20%E9%9B%B6%E4%BB%A3%E7%A0%81%E7%BC%96%E7%BB%87%E7%9A%84%E4%BA%A4%E6%98%93%E9%80%BB%E8%BE%91%E6%A0%91.png" width="500" alt="零代码编织的交易逻辑树"><br>
  <strong>零代码编织的交易逻辑树</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/09%20%E5%A5%BD%E7%94%A8%E7%9A%84%E6%89%8B%E5%B7%A5%E8%AE%B0%E8%B4%A6%E5%92%8C%E8%87%AA%E5%8A%A8%E7%94%9F%E6%88%90%E8%B4%A6%E6%9C%AC.png" width="500" alt="好用的手工记账和自动生成账本"><br>
  <strong>好用的手工记账和自动生成账本</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/10%20%E5%A4%A7%E6%89%B9%E8%AE%A2%E5%8D%95%E7%9A%84%E5%BF%AB%E6%8D%B7%E7%AE%A1%E7%90%86%20%E5%92%8C%20%E9%A2%84%E6%B5%8B%E5%B8%82%E5%9C%BA%E4%B8%8B%E5%8D%95.png" width="500" alt="大批订单的快捷管理 和 预测市场下单"><br>
  <strong>大批订单的快捷管理 和 预测市场下单</strong>
</p>
