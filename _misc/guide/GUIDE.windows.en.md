# Getting Started with CoinCock on Windows

[Back to the English README](../../README.en.md#getting-started)

If you are new to CoinCock, use this guide to install and connect the desktop client first. Once it works, set up the client on your phone or tablet.

> [!TIP]
> If a step is unclear or you get an error, you can share the relevant passage with an AI assistant and ask it to explain what to do on your operating system. Leave out server passwords, private keys, and device auth codes.

## 1. Buy a VPS

A virtual private server (VPS) is a cloud server you can control remotely from your own computer. The CoinCock backend runs on the VPS.

Look for a VPS with at least the following specs.

| Resource | Minimum |
| --- | --- |
| CPU | **1 vCPU** |
| Memory | **1 GB** |
| Data transfer | **500 GB** |
| Storage | **5 GB** |

<details>
<summary>💡 <strong>Storage and CPU explained</strong> (click to expand or collapse)</summary>

For storage, prefer an NVMe SSD, followed by a standard SSD and then a mechanical hard drive (HDD).

On a shared CPU plan, the provider divides a physical server's processing power among several virtual machines. One standard share is one vCPU. Shared CPU plans cost less, but other virtual machines on the same host can compete for CPU time and slow yours down. The metric to watch is *Steal Time (`st`)*. It is typically very low with major providers.

Dedicated CPU plans cost more, and CoinCock runs comfortably on a shared CPU.

</details>

Under normal conditions, **CoinCock runs smoothly on a VPS that meets these minimum specs**. Upgrading the plan can raise the price considerably for little improvement.

<details>
<summary>🖥️ <strong>Budget plans and data center regions</strong> (click to expand or collapse)</summary>

If you're on a budget, start with the lower-priced plans from these providers.

- [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/). Under **Virtual servers – Linux/Unix**, look for the $7 plan (1 GB of RAM, 2 vCPUs, 2 TB of transfer, and a 40 GB SSD).
- [Akamai Cloud (Linode)](https://www.akamai.com/products/cloud-computing). Under **Shared CPU plans**, look for the $5 Nanode 1 GB plan (1 GB of RAM, 1 vCPU, 1 TB of transfer, and a 25 GB SSD).
- [DigitalOcean](https://www.digitalocean.com/pricing/droplets#basic-droplets). Under **Basic Droplets**, look for the $6 plan (1 GB of RAM, 1 vCPU, 1 TB of transfer, and a 25 GB SSD).
- [Vultr](https://www.vultr.com/pricing/compute/#cloud-compute). Under **Cloud Compute**, look for the $5 `vc2-1c-1gb` plan (1 GB of RAM, 1 vCPU, 1 TB of transfer, and a 25 GB SSD).
- [Kamatera](https://www.kamatera.com/pricing/). Under **Customized**, look for the $4 Type A Availability plan (1 GB of RAM, 1 vCPU, 5 TB of transfer, and 20 GB of NVMe storage). Kamatera does not guarantee resources on this plan, so performance may drop during peak hours.

> This list is unsponsored and roughly ordered by provider size. Each provider listed includes an IPv4 address by default. Some CoinCock features, including webhooks, require IPv4.
>
> Smaller providers may offer lower prices, though their resources are often more limited. An IPv4 address may be unavailable, and shared CPU plans may have higher steal time.
>
> Large providers may reject a signup or close an account if their checks flag the IP address, payment method, or phone number, or if those details point to different regions.

Weigh two factors when choosing a data center region.

1. How close it is to the servers of the exchanges you use most often.
2. How well it connects to your usual internet provider or proxy server.

Tokyo, Japan, is often a good option for users in Asia.

</details>

Choose one of these Ubuntu LTS releases for your VPS.

- Ubuntu 22.04 LTS (sometimes listed as Ubuntu 22)
- Ubuntu 24.04 LTS (sometimes listed as Ubuntu 24)
- Ubuntu 26.04 LTS (sometimes listed as Ubuntu 26)

CoinCock requires Ubuntu 22.04 or later. Do not select Windows or Debian for the VPS.

**If your provider lets you choose between a password and an SSH key for server login, choose Password.**

After paying, open your provider's VPS details page and save these two items somewhere safe.

| What to save | Where to find it |
| --- | --- |
| **Public IP address** | Find it on the VPS details page. It looks like `203.0.113.10`. |
| **Server password** | Use the one you set when buying the VPS or the one the provider generated for you. |

## 2. Log in to the VPS from your computer

Connect from your own computer. If the command shows an example address, use your VPS's public IP instead. Keep `root` as the username for the server's administrator account.

Open **Start**, search for **PowerShell**, and open it. Paste the command below, replace the IP address, and press Enter.

```powershell
ssh -o PreferredAuthentications=password root@203.0.113.10
```

> On your first connection, SSH may show a fingerprint and ask `Are you sure you want to continue connecting`. Check the IP address and compare the fingerprint if your provider supplies one. Once you've checked, type `yes` and press Enter.

When prompted, type your VPS password or copy it and right-click in the PowerShell window to paste it. Then press Enter.

> PowerShell stays blank while you enter a password. It won't even show asterisks. Finish typing or pasting, then press Enter as usual.

Once you see a prompt like `root@server-name:~#`, you are logged in. Commands you enter in that window now run on the VPS.

> If typing feels slow, your internet provider's route to the VPS may be the cause. If you need a proxy, try one in the same region as the VPS or nearby.
>
> To go back to your own computer, type `exit` and press Enter. You can also open a separate local PowerShell window.

## 3. Install the CoinCock backend

Return to the PowerShell window where you logged in to the VPS. Check that you see `root@server-name:~#`, then paste the entire line below and press Enter.

```bash
( set -e; if ! command -v curl >/dev/null; then apt-get update; apt-get install -y curl; fi; work=$(mktemp -d); cd "$work"; trap 'rm -f -- coincock-install-en.sh coincock-install-en.sh.sha256; cd /; rmdir -- "$work"' EXIT; url=https://github.com/Coin-Cock/coincock/releases/latest/download; curl -fsSL -O "$url/coincock-install-en.sh" -O "$url/coincock-install-en.sh.sha256"; sha256sum -c coincock-install-en.sh.sha256; bash coincock-install-en.sh )
```

Wait for installation to finish. This can take several minutes or longer.

> [!NOTE]
> The command downloads the installer from GitHub, verifies it, and installs the backend. If SSH is still asking `Are you sure you want to continue connecting`, follow step 2 first. Paste the install command once you see the `root@server-name:~#` prompt. See step 4 for prompts on your own computer.

After installation, find **First connection** near the bottom of the output. Use the three values shown there in the next step.

| Copy from the terminal | Enter in the client in step 4 |
| --- | --- |
| **Server IP address** | Server address |
| **Port**, `27841` by default | HTTPS port |
| **Auth code**, valid for 10 minutes | Auth Code |

> [!IMPORTANT]
> **Keep this window open and stay logged in.** You may need to return to this window to generate a new Auth Code. Step 5 also uses this `root` session if you choose to set up passwordless login.

### Sign in again for routine maintenance

When you need to check the logs, see whether the service is running, or generate a new Auth Code, open a fresh PowerShell window on your computer. If the command below still shows the example address, replace it with your VPS's public IP.

```powershell
ssh coincock-ops@203.0.113.10
```

When SSH asks for a password, enter the VPS password you used to sign in as `root` during installation, then press Enter. The terminal won't show characters or stars as you type or paste. After signing in, the prompt starts with `coincock-ops@`.

**We recommend setting up passwordless SSH in step 5.** Once set up, this computer can sign in with its SSH key, so you won't have to enter the VPS password each time. If your VPS requires an SSH key, proceed directly to step 5.

### Why would I need to sign in to the server again?

You can use the desktop app without keeping an SSH window open. Sign in to the server as `coincock-ops` when you need to generate an Auth Code for another device, troubleshoot a connection, check backend logs, or restart the service manually. After signing in, run `coincock help` to see the maintenance commands and what each one does.

## 4. Download and connect the desktop client

### Download and install

[Download the latest Windows desktop client (x64)](https://github.com/Coin-Cock/coincock/releases/latest/download/coincock-frontend-windows-x64.exe)

Double-click the downloaded `.exe` and follow the installer. Open CoinCock when it finishes.

### Enter your VPS connection details

On the CoinCock connection screen, enter the **server IP address** and **port** from step 3. Copy all lines below **Auth Code** together, paste them once into the Auth Code field, and click Connect. The code can span multiple lines in the terminal.

> [!TIP]
> If the code has expired, return to the VPS window you kept open and run `coincock get auth`. Paste the new code into the client and try again.

### What to do if asked for confirmation

- **Your computer asks whether to open the app or continue installing.** Check that you downloaded the CoinCock installer from the official link above, then follow the system prompt. If it asks for administrator approval, use an administrator account on your own computer.
- **The client asks whether to trust the server certificate.** Check that the HTTPS address and port match the connection details in the VPS terminal, then choose **Trust and connect**. CoinCock saves this trust for that address and port. Automatic renewal under the same root CA keeps your sign-in active. If the server replaces its root CA, get a new Auth Code and confirm again.

If you still can't connect, check the IP address, port, and auth code. Make sure the VPS firewall allows inbound TCP on port `27841`.

<details>
<summary><strong>Show firewall setup and connection checks</strong> (usually no check needed)</summary>

The CoinCock desktop app connects to **TCP 27841** by default. If step 3 shows a different port, use that port in the rules and commands below. Your provider's firewall and Ubuntu's firewall can both apply. Check each layer that is active.

**Layer 1. Check inbound rules in your VPS provider's dashboard**

1. Sign in to your VPS provider's dashboard and open the server's details. Look for **Firewall**, **Security groups**, or **Inbound rules** under **Networking**. If rules are on a separate page, make sure the firewall or security group is attached to this VPS.
2. Look for a rule that allows **inbound TCP 27841** from your computer's current public IP. If there is no matching rule, add one. Set the **direction to Inbound**, **action to Allow**, **protocol to TCP**, and **destination port to 27841**. If the form asks for a port range, enter the same port at both ends.
3. For **Source**, prefer your computer network's current public IP. Add `/32` for a single IPv4 address or `/128` for a single IPv6 address. Use the public IP of the device connecting to the VPS. If you need to connect from changing networks, you can allow any IPv4 source (`0.0.0.0/0`). Add a corresponding IPv6 rule only if you connect over IPv6. Save the rule and confirm it permits matching traffic. If the dashboard shows that no provider firewall is active for the VPS, proceed to the Ubuntu check.

**Layer 2. Check UFW in the Ubuntu terminal**

Return to the **VPS administrator terminal** from step 3 and run:

```bash
sudo ufw status verbose
```

If it shows `Status: active`, check for an applicable rule allowing `27841/tcp`. If it is missing, run the commands below and look for a matching `ALLOW IN` rule. To restrict the source, replace the first command with `sudo ufw allow from CLIENT_PUBLIC_IP to any port 27841 proto tcp` and substitute your actual public IP.

```bash
sudo ufw allow 27841/tcp
sudo ufw status verbose
```

If you see `Status: inactive` or `ufw` is unavailable, UFW is not running and you can leave it that way. If you use another firewall tool, check the inbound rules in that tool. Keep your existing SSH rule. Port `27941` is for use inside the VPS.

**Test the connection from your computer**

Open a new PowerShell window on your computer, outside the SSH session. Replace the example IP with the VPS's public IP.

```powershell
Test-NetConnection -ComputerName 203.0.113.10 -Port 27841
```

`TcpTestSucceeded : True` means your computer can reach the port. If the test fails, run `sudo ss -ltn 'sport = :27841'` on the VPS. The service should show a `LISTEN` entry on a public-facing interface. A listener on `127.0.0.1` or `::1` alone accepts local connections only. If the listener is present, recheck the public address, both sets of inbound rules, and the source IP in those rules. If the TCP test succeeds, check the connection details and Auth Code in the desktop app.

</details>

## 5. Set up passwordless login for day-to-day maintenance (optional)

If you plan to use a password every time you sign in to the server as `coincock-ops`, follow the command at the end of step 3, **Install the CoinCock backend**. The initial password is the same as the `root` password used during setup.\
You can then skip this step and close the `root` session you kept open.

If you want to sign in to your CoinCock server without a password, you can double-click a script or click its shortcut on the taskbar. Keep the `root` session open to register your SSH public key below.

| Account created by the installer | What it does |
| --- | --- |
| `coincock-ops` | Your login for checking status, restarting CoinCock, viewing logs, and generating device auth codes. |
| `coincock-app` | Runs the CoinCock backend and handles strategies and tasks. |
| `coincock-proxy` | Accepts HTTPS connections from the client and forwards them to the backend. |

Separate accounts give each service only the permissions it needs. The backend and HTTPS endpoint start with the VPS and keep running when you close PowerShell. Once setup is complete, use `coincock-ops` for day-to-day CoinCock maintenance.

**Generate an SSH key in a new local PowerShell window.** Keep the existing window open and open a new PowerShell window. Once you see a prompt starting with `PS`, run the two lines below. When asked for a key passphrase, press Enter twice to leave it empty. If a key with this name already exists, type `n` to keep it.

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.ssh" | Out-Null
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\coincock-ops-ed25519"
```

**Get the VPS ready to receive the public key.** Switch back to the VPS window and check that you see `root@server-name:~#`. Paste the entire line below, press Enter, and wait for `Paste the public key and press Enter`.

```bash
install -d -m 700 -o coincock-ops -g coincock-ops /home/coincock-ops/.ssh && runuser -u coincock-ops -- bash -c 'umask 077; read -r -p "Paste the public key and press Enter: " key && [[ $key == ssh-ed25519\ * ]] && { grep -qxF -- "$key" ~/.ssh/authorized_keys 2>/dev/null || printf "%s\n" "$key" >> ~/.ssh/authorized_keys; } && printf "Public key registered\n"'
```

**Copy the public key from your computer and paste it into the VPS window.** Switch back to the new local PowerShell window and run the line below. Right-click in the VPS window to paste the key, then press Enter. Continue once you see `Public key registered`.

```powershell
(Get-Content -Raw -Encoding utf8 "$env:USERPROFILE\.ssh\coincock-ops-ed25519.pub").Trim() | Set-Clipboard
```

**Create a script you can double-click to log in.** Create a plain text file on your desktop, paste the following lines, and replace the IP address with your own. Save the file as `CoinCock-ops.cmd`.

```bat
@echo off
ssh -o BatchMode=yes -o IdentitiesOnly=yes -i "%USERPROFILE%\.ssh\coincock-ops-ed25519" coincock-ops@203.0.113.10
if errorlevel 1 pause
```

Double-click `CoinCock-ops.cmd` on your desktop. Once you see `coincock-ops@server-name:~$`, run `coincock help` to list the available maintenance commands. Type `exit` and press Enter to disconnect.

> **Pin it to the taskbar or Start menu**
>
> Hold `Shift`, right-click `CoinCock-ops.cmd` on your desktop, and choose **Copy as path**. Right-click an empty spot on the desktop and choose **New** → **Shortcut**. In the location field, enter `cmd.exe /c` followed by a space. Paste the path, keeping the quotation marks around it. Click **Next**, name the shortcut `CoinCock Maintenance`, and click **Finish**.
>
> - **Taskbar.** Right-click the new shortcut and select **Pin to taskbar**. On Windows 11, you may need to select **Show more options** first.
> - **Start menu.** Press `Win + R`, enter `shell:programs`, and press Enter. Copy the shortcut into the folder that opens. You can now search for `CoinCock Maintenance` in Start and right-click the result to select **Pin to Start**.

## 6. Run your first task on a demo account

1. In the client, go to **Acct Management** and add a trading account. If the platform supports it, start with a demo or testnet account (remember to turn on the Demo toggle). Grant the API credentials only the permissions the task needs. Leave withdrawals disabled unless you need them.
2. Create a simple task. Check the exchange, account, market type, trading pair, and direction before running it.
3. After it runs, check the orders, fills, and positions on the trading platform. Get familiar with triggers, cancellations, and task results before deciding whether to use a live account.

### Set up your phone or tablet

Once the desktop app connects, follow [Set Up CoinCock on iPhone and iPad](GUIDE.iphone-ipad.en.md) to access the same server from your Apple device.
