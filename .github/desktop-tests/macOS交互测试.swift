// 验证真实 macOS 安装包的窗口、登录表单、语言、首次许可确认和主要页面。
// 仅操作当前测试应用，不连接交易服务器，也不下单。
import AppKit
import ApplicationServices
import Foundation

struct TestFailure: Error, CustomStringConvertible {
    let description: String
}

func attribute<T>(_ node: AXUIElement, _ name: String) -> T? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(node, name as CFString, &result) == .success else {
        return nil
    }
    return result as? T
}

func matches(_ value: String, labels: [String]) -> Bool {
    let normalized = value.trimmingCharacters(in: .whitespacesAndNewlines)
    return labels.contains { normalized == $0 || normalized == "\($0) ✓" }
}

func find(_ root: AXUIElement, labels: [String], role: String? = nil) -> AXUIElement? {
    var pending = [root]
    var visited = 0
    while let node = pending.popLast(), visited < 2000 {
        visited += 1
        let currentRole: String = attribute(node, kAXRoleAttribute) ?? ""
        let labelsHere: [String] = [kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute]
            .compactMap { attribute(node, $0) }
        if (role == nil || role == currentRole) && labelsHere.contains(where: { matches($0, labels: labels) }) {
            return node
        }
        if let children: [AXUIElement] = attribute(node, kAXChildrenAttribute) {
            pending.append(contentsOf: children.reversed())
        }
    }
    return nil
}

func wait<T>(_ description: String, timeout: TimeInterval = 12, _ predicate: () -> T?) throws -> T {
    let deadline = Date().addingTimeInterval(timeout)
    repeat {
        if let result = predicate() { return result }
        RunLoop.current.run(until: Date().addingTimeInterval(0.2))
    } while Date() < deadline
    throw TestFailure(description: "等待超时：\(description)")
}

func capture(_ directory: URL, _ name: String) {
    let task = Process()
    task.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
    task.arguments = ["-x", "-t", "png", directory.appendingPathComponent("\(name).png").path]
    do {
        try task.run()
        task.waitUntilExit()
    } catch {
        print("截图不可用：\(name)")
    }
}

func press(_ root: AXUIElement, _ labels: [String]) throws {
    let node = try wait(labels.joined(separator: " / ")) {
        find(root, labels: labels, role: kAXButtonRole)
            ?? find(root, labels: labels, role: "AXLink")
            ?? find(root, labels: labels, role: kAXMenuItemRole)
    }
    guard AXUIElementPerformAction(node, kAXPressAction as CFString) == .success else {
        throw TestFailure(description: "控件无法点击：\(labels.joined(separator: " / "))")
    }
}

func field(_ root: AXUIElement, _ labels: [String], value: String) throws {
    let node = try wait(labels.joined(separator: " / ")) {
        find(root, labels: labels, role: kAXTextFieldRole)
    }
    guard AXUIElementSetAttributeValue(node, kAXFocusedAttribute as CFString, kCFBooleanTrue) == .success,
          let down = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: true),
          let up = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: false) else {
        throw TestFailure(description: "无法聚焦文本框：\(labels.joined(separator: " / "))")
    }
    Array(value.utf16).withUnsafeBufferPointer { text in
        down.keyboardSetUnicodeString(stringLength: text.count, unicodeString: text.baseAddress)
        up.keyboardSetUnicodeString(stringLength: text.count, unicodeString: text.baseAddress)
    }
    down.post(tap: .cghidEventTap)
    up.post(tap: .cghidEventTap)
    _ = try wait("输入 \(labels.joined(separator: " / "))") {
        let actual: String? = attribute(node, kAXValueAttribute)
        return actual == value ? true : nil
    }
}

func visible(_ root: AXUIElement, _ labels: [String]) throws {
    _ = try wait(labels.joined(separator: " / ")) { find(root, labels: labels) }
}

let appURL = URL(fileURLWithPath: CommandLine.arguments[1])
let screenshots = URL(fileURLWithPath: CommandLine.arguments[2], isDirectory: true)

do {
    var launched: NSRunningApplication?
    var launchError: Error?
    NSWorkspace.shared.openApplication(at: appURL, configuration: .init()) { app, error in
        launched = app
        launchError = error
    }
    _ = try wait("启动 Coincock", timeout: 30) { launched != nil || launchError != nil ? true : nil }
    guard let app = launched else {
        throw TestFailure(description: "应用启动失败：\(String(describing: launchError))")
    }
    defer { app.terminate() }
    capture(screenshots, "01-launch")
    guard AXIsProcessTrusted() else {
        throw TestFailure(description: "运行器未授予辅助功能权限，桌面交互无法验证")
    }

    let desktop = AXUIElementCreateApplication(app.processIdentifier)
    let continueLabels = ["Continue Without Authorization", "不授权，直接进入"]
    let hostLabels = ["Server address", "服务器地址"]
    let codeLabels = ["Auth Code", "授权码"]
    let languageLabels = ["Language", "语言"]
    try visible(desktop, continueLabels)
    try visible(desktop, hostLabels)
    try visible(desktop, codeLabels)
    print("通过：应用启动，登录页和输入框已显示")

    try field(desktop, hostLabels, value: "invalid/address")
    try field(desktop, codeLabels, value: "000000")
    try press(desktop, ["Connect", "鉴权登录"])
    try visible(desktop, ["Enter a valid server address and HTTPS port.", "请输入有效的服务器地址和 HTTPS 监听端口。"])
    print("通过：本地输入、表单提交及错误反馈")
    capture(screenshots, "02-input-validation")

    try press(desktop, languageLabels)
    try press(desktop, ["English"])
    try visible(desktop, ["Server address"])
    try press(desktop, languageLabels)
    try press(desktop, ["简体中文"])
    try visible(desktop, ["服务器地址"])
    try press(desktop, languageLabels)
    try press(desktop, ["English"])
    try visible(desktop, ["Server address"])
    print("通过：中英文往返切换")

    try press(desktop, ["Maximize"])
    try visible(desktop, ["Restore"])
    try press(desktop, ["Restore"])
    try visible(desktop, ["Maximize"])
    print("通过：窗口最大化和还原")

    try press(desktop, continueLabels)
    try visible(desktop, ["Risk Disclosure & License Agreement", "风险披露与许可协议"])
    let consentLabels = [
        "I have read and understood this risk disclosure and the full license agreement. I confirm that I meet the eligibility requirements in Section 5.1 and agree to the terms of the license.",
        "我已阅读并理解上述风险披露及完整的许可协议，确认自己符合协议第 5.1 节的许可资格，并同意遵守协议条款。"
    ]
    let consent = try wait("首次许可勾选框") {
        find(desktop, labels: consentLabels, role: kAXCheckBoxRole)
    }
    guard AXUIElementPerformAction(consent, kAXPressAction as CFString) == .success else {
        throw TestFailure(description: "无法勾选首次许可声明")
    }
    let confirm = try wait("首次许可 10 秒倒计时", timeout: 24) { () -> AXUIElement? in
        guard let button = find(desktop, labels: ["Confirm & Continue", "确认并继续"], role: kAXButtonRole),
              attribute(button, kAXEnabledAttribute) == true else { return nil }
        return button
    }
    guard AXUIElementPerformAction(confirm, kAXPressAction as CFString) == .success else {
        throw TestFailure(description: "无法完成首次许可确认")
    }
    print("通过：首次风险披露和许可确认")
    try visible(desktop, ["Accounts & Communities", "关注与社群"])
    try press(desktop, ["Close", "关闭"])
    try visible(desktop, ["Trading Panel"])
    try press(desktop, ["User Center"])
    try visible(desktop, ["Auth Status", "Go to Sign-in"])
    capture(screenshots, "03-user-center")
    try press(desktop, ["Settings"])
    try visible(desktop, ["General Settings"])
    capture(screenshots, "04-settings")
    try press(desktop, ["User Guide"])
    try visible(desktop, ["Changelog"])
    capture(screenshots, "05-user-guide")
    print("通过：进入主界面并切换用户中心、设置、使用说明")
} catch {
    capture(screenshots, "99-failure")
    fputs("\(error)\n", stderr)
    exit(1)
}
