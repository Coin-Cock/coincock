# 在独立的虚拟桌面验证发布版 AppImage 的登录页、首次许可确认和主界面切换。
# 不连接交易服务器，不下单。
from collections import deque
from pathlib import Path
import subprocess
import sys
import time

import pyatspi


def wait_for(*labels, timeout=18, role=None, enabled=False):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        items = deque([pyatspi.Registry.getDesktop(0)])
        for _ in range(1500):
            if not items:
                break
            node = items.popleft()
            try:
                if (
                    node.name.strip() in labels
                    and (role is None or node.getRole() == role)
                    and (not enabled or node.getState().contains(pyatspi.STATE_ENABLED))
                ):
                    return node
                items.extend(child for child in node if child is not None)
            except (RuntimeError, TypeError, AttributeError):
                continue
        time.sleep(0.3)
    raise RuntimeError(f"找不到控件：{' / '.join(labels)}")


def click(node):
    bounds = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
    subprocess.run(
        ["xdotool", "mousemove", str(bounds.x + bounds.width // 2), str(bounds.y + bounds.height // 2), "click", "1"],
        check=True,
    )


appimage = Path(sys.argv[1]).resolve(strict=True)
app = subprocess.Popen([str(appimage), "--appimage-extract-and-run"])
try:
    button = wait_for("Continue Without Authorization", "不授权，直接进入")
    wait_for("Server address", "服务器地址")
    print("通过：AppImage 启动并渲染登录页", flush=True)
    click(button)
    wait_for("Risk Disclosure & License Agreement", "风险披露与许可协议")
    consent = wait_for(
        "I have read and understood this risk disclosure and the full license agreement. "
        "I confirm that I meet the eligibility requirements in Section 5.1 and agree to the terms of the license.",
        "我已阅读并理解上述风险披露及完整的许可协议，确认自己符合协议第 5.1 节的许可资格，并同意遵守协议条款。",
        role=pyatspi.ROLE_CHECK_BOX,
    )
    if not consent.queryAction().doAction(0):
        raise RuntimeError("无法勾选首次许可声明")
    click(wait_for("Confirm & Continue", "确认并继续", timeout=24, enabled=True))
    print("通过：首次风险披露和许可确认", flush=True)
    wait_for("Accounts & Communities", "关注与社群")
    click(wait_for("Close", "关闭", role=pyatspi.ROLE_PUSH_BUTTON))
    wait_for("Settings", "设置")
    print("通过：点击进入主界面，侧栏可见", flush=True)
finally:
    app.terminate()
    try:
        app.wait(5)
    except subprocess.TimeoutExpired:
        app.kill()
        app.wait()
