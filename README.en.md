<p align="center">
  <img src="_misc/coincock-banner.png" width="480" alt="Gold CoinCock logo">
</p>

<h1 align="center">CoinCock</h1>

---

<p align="center">A user-friendly automated trading bot and strategy builder for crypto and prediction markets</p>

<p align="center">
  <a href="../../releases"><img alt="Total GitHub release asset downloads" src="https://img.shields.io/github/downloads/Coin-Cock/coincock/total?label=Downloads&amp;logo=github&amp;color=2f81f7"></a>
  <a href="https://t.me/coincock_app"><img alt="Telegram group" src="https://img.shields.io/badge/Telegram-Join%20the%20group-2CA5E0?logo=telegram"></a>
  <a href="https://discord.gg/H3ZWZ7kBwy"><img alt="Discord server" src="https://img.shields.io/badge/Discord-Join%20the%20server-5865F2?logo=discord&amp;logoColor=white"></a>
  <a href="https://x.com/CoinCockApp"><img alt="Official X account" src="https://img.shields.io/badge/X-Official%20account-171515?logo=x&amp;logoColor=white"></a>
  <a href="https://coincock.app/"><img alt="CoinCock website" src="https://img.shields.io/badge/CoinCock-Website-AF8848"></a>
  <a href="https://coincock.app/demo/?lang=en"><img alt="Explore the CoinCock interface" src="https://img.shields.io/badge/CoinCock-Interface%20demo-AF8848"></a>
</p>

<p align="center"><kbd><strong>English</strong></kbd> · <a href="README.zh.md">中文</a></p>

<p align="center"><a href="_misc/SPONSOR.md">Sponsor CoinCock</a></p>

CoinCock is a free, beginner-friendly trading system. The developer welcomes feedback.<br>
In its visual, modular interface, you can combine building blocks such as signals, trading conditions & execution actions to build a strategy of your own. It's easy to get started, and you'll never need to write code.<br>
CoinCock supports spot trading, perpetual futures & prediction markets across multiple platforms. It monitors native exchange market data, webhook signals & posts or news from multiple social media platforms, and connects those inputs directly to trading tasks.

**Important notice.** CoinCock's source code is available for personal, non-commercial use only. By downloading, cloning, modifying, or using the software under the [License](LICENSE), you represent that you meet all eligibility requirements in Section 5.1, including restrictions on your habitual residence, physical location, and where you access or run the software. If you do not meet those requirements, the License grants you no permission to download or use the software. CoinCock provides no investment advice. Automated trading can result in financial loss.

## Getting Started

Choose the operating system on your own computer, then follow the corresponding guide to install CoinCock and connect to it.

**[I use Mac](_misc/guide/GUIDE.mac.en.md)** · **[I use Windows](_misc/guide/GUIDE.windows.en.md)** · **[I use Linux](_misc/guide/GUIDE.linux.en.md)**

**Using an iPhone or iPad?** Once the desktop app connects, follow the [mobile setup guide](_misc/guide/GUIDE.iphone-ipad.en.md) to set up your domain and add CoinCock to your Home Screen.

> Comfortable with Linux and VPS administration? Jump to **[Quick Deployment](#quick-deployment)** below.

## Quick Deployment

If you already have an Ubuntu VPS and are comfortable using the command line, log in to the VPS as `root` and run the following command to install CoinCock.

```bash
( set -e; if ! command -v curl >/dev/null; then apt-get update; apt-get install -y curl; fi; work=$(mktemp -d); cd "$work"; trap 'rm -f -- coincock-install-en.sh coincock-install-en.sh.sha256; cd /; rmdir -- "$work"' EXIT; url=https://github.com/Coin-Cock/coincock/releases/latest/download; curl -fsSL -O "$url/coincock-install-en.sh" -O "$url/coincock-install-en.sh.sha256"; sha256sum -c coincock-install-en.sh.sha256; bash coincock-install-en.sh )
```

New to deploying software or using a VPS? Follow [Getting Started](#getting-started) to install and connect step by step.

## License

See the [LICENSE](LICENSE) for the full terms, including regional and user eligibility requirements, risks, and liability.

## Contributing

Pull requests, bug reports, feature requests & discussions are welcome.

When submitting a pull request, protect the security of the trading system, preserve existing behavior outside the scope of your change, and verify that the affected modules work together reliably. For frontend changes, follow the project's existing interaction patterns & UI style. Briefly describe the purpose, scope, and verification steps in the pull request. If you intentionally change existing behavior, explain what users will notice.

You also can use [GitHub Issues](https://github.com/Coin-Cock/coincock/issues) to report a bug or request a feature. Share ideas in [GitHub Discussions](https://github.com/Coin-Cock/coincock/discussions) or in one of the community groups below.

## Community & Contact

- **Telegram group** [Join CoinCock on Telegram](https://t.me/coincock_app)
- **Discord server** [Join CoinCock on Discord](https://discord.gg/H3ZWZ7kBwy)
- **Official X account** [@CoinCockApp](https://x.com/CoinCockApp)
- **GitHub** [CoinCock repository](https://github.com/Coin-Cock/coincock)
- **Help & support** [support@coincock.app](mailto:support@coincock.app)
- **Business partnerships & legal matters** [contact@coincock.app](mailto:contact@coincock.app)
- **Security & logic vulnerability reports** [security@coincock.app](mailto:security@coincock.app)

## Acknowledgments

> <sub>🥔 **Special thanks to Li Ge for his generous support with trading ideas, practical experience, and product requirements.** <a href="https://x.com/hazenlee">@hazenlee</a></sub>
>
> <sub>❤️ **Special thanks to Tuotuo for helping promote CoinCock and spread the word.**</sub>
>
> <sub>🐓 Thanks to the CoinCock community for taking part, offering support, and sharing feedback.</sub>
>
> <sub>Thanks to [LINUX DO](https://linux.do/) for giving open-source projects a place to connect and share their work.</sub>

## Interface Preview

<p align="center">
  <img src="_misc/Example%20image/01%20%E5%BC%BA%E5%A4%A7%E5%A5%BD%E7%94%A8%E7%9A%84%E7%A4%BE%E4%BA%A4%E5%AA%92%E4%BD%93%E7%9B%91%E6%8E%A7%20%E5%92%8C%20%E8%BD%BB%E6%9D%BE%E8%AE%B0%E5%BD%95%E4%BD%A0%E5%85%B3%E6%B3%A8%E7%9A%84KOL%E7%9A%84%E5%96%8A%E5%8D%95%E5%8E%86%E5%8F%B2.png" width="840" alt="Powerful, easy-to-use social media monitoring. Easily keep a record of trade calls from the KOLs you follow."><br>
  <strong>Powerful, easy-to-use social media monitoring. Easily keep a record of trade calls from the KOLs you follow.</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/02%20%E8%87%AA%E5%8A%A8%E5%8C%96%E7%9A%84%E5%88%86%E4%BB%93%E7%AE%A1%E7%90%86%20%E5%92%8C%20%E8%AF%A6%E7%BB%86%E7%9A%84%E6%97%A5%E5%BF%97.png" width="840" alt="Automated position management &amp; detailed logs"><br>
  <strong>Automated position management &amp; detailed logs</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/03%20%E5%A4%9A%E5%AE%A2%E6%88%B7%E7%AB%AF%E5%90%8C%E6%97%B6%E5%9C%A8%E7%BA%BF%EF%BC%8C%E8%87%AA%E5%8A%A8%E5%90%8C%E6%AD%A5%EF%BC%8C%E5%88%86%E5%88%AB%E4%BF%9D%E7%95%99%E7%8B%AC%E7%AB%8B%E9%85%8D%E7%BD%AE.png" width="840" alt="Automatic sync across connected clients &amp; separate settings for each client"><br>
  <strong>Automatic sync across connected clients &amp; separate settings for each client</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/04%20%E5%A4%9A%E5%8A%9F%E8%83%BD%E5%BF%AB%E6%8D%B7%E9%94%AE%20%E5%92%8C%20%E5%9C%A8%E5%8E%9F%E4%B8%8D%E6%94%AF%E6%8C%81%E7%9A%84%E4%BA%A4%E6%98%93%E6%89%80%E5%AE%9E%E7%8E%B0%E8%BF%BD%E5%8D%95%20%E5%92%8C%20%E6%89%93%E7%A0%B4TWAP%E4%B8%8B%E5%8D%95%E9%87%8F%E8%A6%81%E6%B1%82%E9%99%90%E5%88%B6.png" width="840" alt="Multifunction hotkeys &amp; chase orders on exchanges without native support &amp; TWAP below usual order-size limits"><br>
  <strong>Multifunction hotkeys &amp; chase orders on exchanges without native support &amp; TWAP below usual order-size limits</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/05%20%E8%AF%A6%E7%BB%86%E7%9A%84%E5%8F%AF%E9%85%8D%E7%BD%AE%E5%81%8F%E5%A5%BD%E9%80%89%E9%A1%B9.png" width="500" alt="Detailed, configurable preferences"><br>
  <strong>Detailed, configurable preferences</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/06%20%E5%8F%AF%E8%81%94%E5%8A%A8%E8%AE%A1%E7%AE%97%E7%9A%84%E8%AD%A6%E6%8A%A5%E4%BB%BB%E5%8A%A1.png" width="500" alt="Alert tasks with linked calculations"><br>
  <strong>Alert tasks with linked calculations</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/07%20%E5%8F%AF%E8%B7%A8%E6%89%80%E5%90%88%E6%88%90%E7%9A%84%E4%BB%93%E4%BD%8D%E6%80%BB%E8%A7%88%E5%8F%8A%E5%8E%86%E5%8F%B2%E6%94%B6%E7%9B%8A%E6%9B%B2%E7%BA%BF.png" width="500" alt="Cross-exchange position aggregation &amp; historical return charts"><br>
  <strong>Cross-exchange position aggregation &amp; historical return charts</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/08%20%E9%9B%B6%E4%BB%A3%E7%A0%81%E7%BC%96%E7%BB%87%E7%9A%84%E4%BA%A4%E6%98%93%E9%80%BB%E8%BE%91%E6%A0%91.png" width="500" alt="Build trading logic trees without code"><br>
  <strong>Build trading logic trees without code</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/09%20%E5%A5%BD%E7%94%A8%E7%9A%84%E6%89%8B%E5%B7%A5%E8%AE%B0%E8%B4%A6%E5%92%8C%E8%87%AA%E5%8A%A8%E7%94%9F%E6%88%90%E8%B4%A6%E6%9C%AC.png" width="500" alt="Easy manual bookkeeping &amp; automatically generated ledgers"><br>
  <strong>Easy manual bookkeeping &amp; automatically generated ledgers</strong>
</p>

<p align="center">
  <img src="_misc/Example%20image/10%20%E5%A4%A7%E6%89%B9%E8%AE%A2%E5%8D%95%E7%9A%84%E5%BF%AB%E6%8D%B7%E7%AE%A1%E7%90%86%20%E5%92%8C%20%E9%A2%84%E6%B5%8B%E5%B8%82%E5%9C%BA%E4%B8%8B%E5%8D%95.png" width="500" alt="Quick batch order management &amp; prediction market orders"><br>
  <strong>Quick batch order management &amp; prediction market orders</strong>
</p>
