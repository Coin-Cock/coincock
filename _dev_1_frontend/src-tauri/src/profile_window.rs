use tauri::{image::Image, Window};

#[tauri::command]
pub async fn set_profile_window_icon(
    window: Window,
    rgba: Vec<u8>,
    width: u32,
    height: u32,
) -> Result<(), String> {
    if !(1..=128).contains(&width)
        || !(1..=128).contains(&height)
        || rgba.len() != (width * height * 4) as usize
    {
        return Err("invalid_window_icon".into());
    }

    let (sender, receiver) = tokio::sync::oneshot::channel();
    let target = window.clone();
    window
        .run_on_main_thread(move || {
            let result = apply_icon(&target, Image::new_owned(rgba, width, height));
            let _ = sender.send(result);
        })
        .map_err(|error| error.to_string())?;
    receiver.await.map_err(|error| error.to_string())?
}

fn apply_icon(window: &Window, icon: Image<'_>) -> Result<(), String> {
    #[cfg(windows)]
    let hwnd = window.hwnd().map_err(|error| error.to_string())?;

    window.set_icon(icon).map_err(|error| error.to_string())?;

    #[cfg(windows)]
    {
        use windows::Win32::{
            Foundation::{LPARAM, WPARAM},
            UI::WindowsAndMessaging::{SendMessageW, ICON_BIG, ICON_SMALL, WM_GETICON, WM_SETICON},
        };

        // Tauri 持有小图标的句柄。任务栏读取大图标，因此在同一主线程操作中同步设置。
        unsafe {
            let icon = SendMessageW(hwnd, WM_GETICON, Some(WPARAM(ICON_SMALL as usize)), None);
            if icon.0 == 0 {
                return Err("window_icon_handle_unavailable".into());
            }
            SendMessageW(
                hwnd,
                WM_SETICON,
                Some(WPARAM(ICON_BIG as usize)),
                Some(LPARAM(icon.0)),
            );
        }
    }
    Ok(())
}
