# Set Up CoinCock on iPhone and iPad

### Why is there an extra step for iPhone and iPad?

**On Android, you can install the app directly.** Download the APK from our website, follow Android's installation prompts, and open CoinCock. Like the desktop app, it connects to your VPS by public IP. For your first connection, enter the public IP address, port, and pairing code, then tap **Connect**. If CoinCock asks you to trust the server certificate, check the address and port in the prompt, then tap **Trust and Connect**.

**Apple has tighter rules for signing and distributing native apps.** On iPhone and iPad, users generally can't install an app by downloading a package from a project website, as they can on Android.
Releasing through the App Store requires joining the Apple Developer Program, which costs **about US$100 per year**. The developer currently has no plans to join, so CoinCock is unavailable as a native iPhone or iPad app through the App Store.

<small><em>My wallet saw Apple's roughly $100 annual admission fee and quietly went to the back of the line. If you'd like to help it move up a spot, you can [sponsor CoinCock](../SPONSOR.md). Once sponsorship covers the fee, I'll consider building a native iPhone and iPad app.</em></small>

> **A detail you can skip.** The developer considered offering an IPA for users to sign and install themselves. Free signing typically needs to be renewed every seven days, sometimes using a computer again. If you're setting up CoinCock for the first time, buying a domain and configuring it once is simpler than renewing an app signature regularly.

**That's why CoinCock uses a PWA on iPhone and iPad (a web app you can add to your Home Screen).**
Desktop and Android installers put the client on your computer or Android device. With the PWA, the files for the CoinCock interface are deployed on your own VPS, on the same server as the trading backend.

On your iPhone or iPad, Safari visits the domain you've pointed at your VPS's IP address and displays the CoinCock interface served by the VPS.
When you view a task or place an order, the webpage sends the request to the trading backend on your VPS. The VPS also runs your strategies and tasks. Adding the page to the Home Screen saves a shortcut to it. Tap the icon to open CoinCock in its own window, much like a regular app.

CoinCock's PWA is free to use and needs no periodic re-signing. You'll need your own domain. You can reuse one you already own or pay a registrar for a new one.

Your domain lets Safari verify that it's connecting to your server.
The desktop and Android apps let you trust the server certificate within CoinCock. Safari follows the device's system certificate trust rules.
The setup below automatically obtains a trusted HTTPS certificate for your domain so you can connect securely and get Lock Screen notifications. Follow these steps to point your domain at the VPS, then add the web app at that address to your Home Screen.

First, follow the [Windows](GUIDE.windows.en.md), [macOS](GUIDE.mac.en.md), or [Linux](GUIDE.linux.en.md) guide and make sure the desktop client connects. Have the public IP from your VPS setup handy, and make sure you can still sign in to the VPS from your computer. Use iOS 17 or iPadOS 17 or later.

## 1. Register a domain

A domain is the name you'll type into Safari. We'll use `example.com` and give CoinCock the full domain name `trade.example.com`. Use your own full domain name in the commands and URLs below. If you already own a domain, skip to step 2 and set aside a subdomain for CoinCock.

Choose a registrar and search for a name that is available. A common ending like `.com` or `.net` works well. Check the first-year and renewal prices, then choose a standard-priced name. You can skip optional add-ons.

<details>
<summary>🌐 <strong>Registrars with budget options</strong> (click to expand or collapse)</summary>

These three established international registrars offer budget options. The list is unsponsored and the links carry no referral fees. Registrars are listed by the number of domains they manage, largest first, using DomainState's August 2026 figures. Any of the three will work.

- **[Namecheap](https://www.namecheap.com/domains/)** manages about 16.95 million domains and has its own DNS dashboard. [Registrar statistics](https://www.domainstate.com/registrar/namecheap.html)
- **[Cloudflare Registrar](https://www.cloudflare.com/products/registrar/)** manages about 5.23 million domains and uses the Cloudflare DNS dashboard. [Registrar statistics](https://www.domainstate.com/registrar/cloudflare.html)
- **[Porkbun](https://porkbun.com/)** manages about 2.74 million domains and has its own DNS dashboard. [Registrar statistics](https://www.domainstate.com/registrar/porkbun.html)

</details>

<details>
<summary>💡 <strong>Choosing a domain ending</strong> (click to expand or collapse)</summary>

- **`.com` and `.net`** are common general-purpose endings. Choose a name that's easy to remember and affordable to renew.
- **`.app` and `.dev`** are common for apps and development projects. Both require HTTPS and work once the certificate in this guide is ready.
- **`.ai`** is Anguilla's country-code domain and also works for CoinCock. It usually costs more, so check the minimum registration term and the total renewal price.

</details>

After checkout, follow any email verification instructions from the registrar. If you plan to keep using the Home Screen entry, you can turn on auto-renew and check your payment method.

**How to tell it worked.** Your domain appears as active in the registrar's dashboard, and you can open its DNS settings.

## 2. Point the domain to the VPS

**What does the registrar do, and what does the VPS do?** Entering the public IP in your registrar's DNS settings tells your device where to connect when it opens that domain. Whoever manages the domain can set that record. The VPS doesn't have to approve it.

(DNS gives your device the server's address. The web server on your VPS also needs to be set up to answer requests for that domain and get an HTTPS certificate Safari trusts. The frontend installer takes care of this in the next step.)

Start by opening the DNS settings and looking for **Add record** or **Host Records**. Use the settings below.

| Setting | What to enter |
| --- | --- |
| Type | If the public IP used during setup looks like `203.0.113.10`, choose `A`. If it is an IPv6 address with colons, choose `AAAA`. Add only the record corresponding to the public IP used during installation. |
| Name or Host | If you're using the registered domain itself, usually enter `@`. For a subdomain, enter the part you added before the domain, such as `trade`. If the form asks for the full name, enter `trade.example.com`. |
| Value or Content | Enter the same public VPS IP you used in the desktop setup. Enter IPv6 without brackets. |
| TTL | Choose **Auto** or leave the default. |
| Proxy status | In Cloudflare, choose **DNS only**. The cloud icon should be gray. |

Save the record, then run this command in Terminal or PowerShell on your own computer to check the DNS record.

```text
nslookup trade.example.com
```

**How to tell it worked.** The last part of the output shows your domain and the public VPS IP. This confirms that DNS points to your VPS. You can skip the DNS server address at the top. If the result is empty or shows a different IP, check the record and try again in a few minutes. Some networks take longer to pick up the change. Once DNS points to the right IP, continue to step 3 to deploy the web app and check the connection in Safari.

## 3. Install the iPhone and iPad frontend on your VPS

First, follow your desktop guide to run the CoinCock backend installer on your VPS and confirm you can connect. Then install the iOS web frontend separately on your VPS. It includes layouts for both iPhone and iPad.

In your VPS provider's firewall or security group, allow inbound **TCP 62443** and **TCP 80**. If you enabled the Ubuntu firewall on the VPS, allow both ports there as well.

- **62443** is the HTTPS port for CoinCock on iPhone and iPad. Include `:62443` in the Safari address.
- **80** lets the certificate authority verify your domain. Keep it open so the server can issue and renew the certificate automatically.

<details>
<summary><strong>Show firewall setup and connection checks</strong> (usually no check needed)</summary>

**Layer 1. Check inbound rules in your VPS provider's dashboard**

1. Sign in to your VPS provider's dashboard and open the server details. Look for **Firewall**, **Security groups**, or **Inbound rules** under **Networking**. Make sure you are looking at rules attached to this VPS.
2. Add any missing rules. Use one rule for **80** and another for **62443**. Set each to **Inbound**, **Allow**, and **TCP**, enter its destination port, and save. For a port range, enter the same number at both ends.
3. For **80**, allow any public IPv4 source (`0.0.0.0/0`) so the certificate authority can reach the VPS. If the domain also has an `AAAA` record, allow inbound IPv6 on **80** at both firewall layers. The dashboard usually uses `::/0` for any IPv6 source. For **62443**, allow the public IP of the network your iPhone or iPad uses. Add `/32` for a single IPv4 address or `/128` for a single IPv6 address. If you switch between Wi-Fi and cellular, you can allow any source for the address families you use. If your dashboard shows that no provider firewall is active, proceed to the Ubuntu check.

**Layer 2. Check UFW in the Ubuntu terminal**

Run this in the VPS administrator terminal:

```bash
sudo ufw status verbose
```

If you see `Status: active`, check for rules that allow `80/tcp` and `62443/tcp` from the required sources. Run the allow command for each missing port, then check for the matching `ALLOW IN` rules. To restrict **62443** to a fixed source, use `sudo ufw allow from CLIENT_PUBLIC_IP to any port 62443 proto tcp` and substitute the actual public IP.

```bash
sudo ufw allow 80/tcp
sudo ufw allow 62443/tcp
sudo ufw status verbose
```

If you see `Status: inactive` or `ufw` is unavailable, you can leave UFW off. If you use a different firewall tool, check both ports there. Keep your existing SSH rule.

**Test and troubleshoot from outside the VPS**

If verification times out, check which step the installer reports. The first certificate may take a few minutes. Once the web service is running, test **80** from your own computer. Run the command below in a macOS or Linux terminal. In Windows PowerShell, use `curl.exe` in place of `curl`. Replace the example with your domain.

```bash
curl -I --connect-timeout 5 http://trade.example.com/
```

An HTTP response, including a redirect or a 404, means your network can reach port **80** on that domain. On your iPhone or iPad, open the full HTTPS address from the installer in Safari and check that the pairing page loads on **62443**. If only one network fails, try switching between Wi-Fi and cellular data.

If the connection times out or is refused, verify DNS in step 2 and run the command below in the VPS administrator terminal. Look for `LISTEN` on each required port on an interface that accepts public connections. A service listening only on `127.0.0.1` or `::1` can only be reached from the VPS itself. If the listeners are present, recheck the inbound rules, allowed sources, and IPv4 or IPv6 settings at both firewall layers. Then run the same installation command again.

```bash
sudo ss -ltn 'sport = :80 or sport = :62443'
```

</details>


Sign in to the VPS from your computer. You can use the `root` session from the desktop guide or sign in as `coincock-ops`. Run the following command **in the VPS terminal**. When prompted, enter your full domain and press Enter.

```bash
coincock ios install
```

<details>
<summary><strong>Include the domain in the command</strong> (click to expand or collapse)</summary>

You can pass the domain at the end of the command to start the installation directly.

```bash
coincock ios install trade.example.com
```

</details>

This command downloads and verifies `coincock-frontend-apple-web.tar.gz` from the [public CoinCock GitHub releases](https://github.com/Coin-Cock/coincock/releases), choosing the package that matches the installed backend. It then installs the web frontend on the VPS. Open it as a web page on your iPhone or iPad.

**How to tell it worked.** Setup waits for the domain to resolve to your VPS. After the web service starts, setup checks the HTTPS certificate, the CoinCock web page, and the connection to the trading backend. The terminal prints an address like `https://trade.example.com:62443/app/` once all checks pass. Open the full address in **Safari** on your iPhone or iPad. You should see the CoinCock pairing page without a certificate warning.

If verification times out, the terminal shows which check is still pending. A first certificate may take a few minutes. Follow the prompt to check DNS, the web service, or access to TCP ports 80 and 62443, then run the same installation command again.

## 4. Add CoinCock to the Home Screen

1. Keep your CoinCock page open in Safari. Tap **Share**, the square with an upward arrow. If the toolbar is collapsed, tap the address bar or the top of the page.
2. Scroll down in the Share menu and tap **Add to Home Screen**. If your device shows **Open as Web App**, leave it on. Tap **Add**.
3. Go to the Home Screen and tap the new **CoinCock** icon. Open the app this way before pairing in the next step.

**How to tell it worked.** The CoinCock icon opens the pairing page in its own window. If it opens a regular Safari tab, remove the new icon and add it again with **Open as Web App** turned on.

## 5. Pair the device and check the connection

1. On a CoinCock client already signed in to the same server, open **User Center** and choose **Get Auth Code**. Get a separate code for each new iOS device. Each code is valid for ten minutes.
2. Open CoinCock from the Home Screen on your iOS device. The page fills in the domain you opened in Safari and port `62443`. Check both against the web address from step 3.
3. Copy the full Auth Code and send it to your iPhone or iPad using a private method. Paste it into the **Auth Code** field, then tap the **Connect** button. If the code expires, get a new one.

If you don't have a client that's already signed in, you can also run `coincock get auth` in the VPS terminal.

**How to tell it worked.** You can see the trading workspace and the same server's tasks. After closing the app, the Home Screen icon takes you back to that server. If you've already created a demo task, compare its status on both devices.

> If the code does not match the server address, check the domain and port of the app opened from the Home Screen and make sure the code came from the same server. For Lock Screen alerts, open CoinCock from the Home Screen, go to **Notification Center**, choose **Enable Alert Push**, and allow notifications.

For future updates, open CoinCock from the Home Screen and check **User Center**. Tap **Download Update**, then **Install Update**, and confirm. An update to the shared iPhone and iPad interface appears as **Frontend Update** and keeps trading tasks running. An update to both the interface and trading backend appears as **Combined Update**. Wait for your server processes to finish before installing it. The current page reloads when the update completes. Your other iPhones and iPads load the new version the next time they open the web app.
