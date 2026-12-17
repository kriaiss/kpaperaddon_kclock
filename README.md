<div align="center">
    <pre>
    __         .__                 __    
    |  | __ ____ |  |   ____  ____ |  | __
    |  |/ // ___\|  |  /  _ \/ ___\|  |/ /
    |    <\  \___|  |_(  <_> )  \__|    < 
    |__|_ \\___  >____/\____/ \___  >__|_ \
        \/    \/                 \/     \/
    </pre>
</div>
<p align="center">
    Minimalist desktop clock, date, weather, and Now Playing widget for kpaper.
</p>
<p align="center">
    <img src="https://img.shields.io/badge/python-3.9+-blue?style=flat-square" alt="Python">
    <img src="https://img.shields.io/badge/platform-macOS-lightgrey?style=flat-square" alt="Platform">
    <img src="https://img.shields.io/badge/ktools-2.0.0+-brightgreen?style=flat-square" alt="ktools">
</p>

⠀

## What is kclock?

`kclock` (`kpaperaddon_kclock`) is a desktop widget for `kpaper` that displays time, date, local weather, and the currently playing media track directly on your wallpaper without blocking mouse clicks.

## Screenshots section

<div align="center">
<table>
  <tr>
    <td align="center"><b>Light Mode</b><br><img src="kclock_light.png" alt="Light Mode" width="420"></td>
    <td align="center"><b>Dark Mode</b><br><img src="kclock_dark.png" alt="Dark Mode" width="420"></td>
  </tr>
</table>
</div>

## Features
* **Click-Through Desktop Widget**: Renders on top of your wallpaper while ignoring all mouse clicks.
* **Four Independent Elements**: Toggle **clock** (`24h` or `12h AM/PM`), **date**, **weather**, and **now playing** independently.
* **Appearance & City Settings**: Set text color, clock font, secondary font, and weather location from Plugin Manager settings.
* **Sleep/Wake Awareness**: Pauses background refreshes while your Mac sleeps and resumes on wake.

⠀

## How to Use (For Users)

1. Install and enable **kpaper** first via **repository manager** (or **import plugins**).
2. Install **kpaperaddon_kclock** from **repository manager** (or `kpaperaddon_kclock.zip`).
3. *(Optional, for Now Playing track display)* Install `nowplaying-cli` via Homebrew:
   ```bash
   brew install nowplaying-cli
   ```
4. Open **ktools Plugin Manager → plugins manager → kpaperaddon kclock** to configure the widget:
   * **toggle clock** / **toggle date** / **toggle weather** / **toggle now playing**
   * **toggle time format** (`24h` / `12h AM/PM`)
   * **change city** (leave empty for automatic IP-based location)
   * **change color** / **change clock font** / **change other font**

⠀

---

## For Developers

### 1. Architecture & Implementation
* **Host Integration (`kpaper`)**: Waits `2000 ms` via `QTimer.singleShot` and calls `kp.spawn_widget(lambda kt: ClockWidget(kt, self.config), interactive=False)` (desktop overlay level `-2147483622`, `setIgnoresMouseEvents_(True)`). Because `Plugin` holds the instance on `self.widget` (not `.shell`/`.window`/`.monitor`), `ktools.request_show()` never hides it when modal overlays open. When all four visibility toggles are disabled, `check_widget_state()` destroys `self.widget` cleanly.
* **`ClockWidget` (`800x500`)**: Uses `WA_TranslucentBackground`, `WA_TransparentForMouseEvents`, and `WA_DeleteOnClose`. Runs three `QTimer`s: clock/date (`1000 ms`), media (`5000 ms`), and weather (`900000 ms` / 15 min, initial fetch delayed `3000 ms`).
* **Background Workers (`QThread`)**:
  * `WeatherThread`: Requests `https://wttr.in/<city>?format=%c%t` (`timeout=5`, `User-Agent: curl/7.68.0`) and emits `data_ready(str)` (or `"Weather N/A"` on failure).
  * `NowPlayingThread`: Resolves `/opt/homebrew/bin/nowplaying-cli` (falling back to `shutil.which("nowplaying-cli")`), runs `nowplaying-cli get artist title` (`timeout=5`), formats `"♪ artist - title"` truncated at `60` characters.
* **Sleep / Wake Lifecycle**: Subscribes to `NSWorkspaceWillSleepNotification` (`handleSleep_`) to stop all three timers and `.stop()` running workers cleanly, and `NSWorkspaceDidWakeNotification` (`handleWake_`) to restart timers or respawn `self.widget`.

### 2. Configuration, Dependencies & Hooks
* **Config (`kpaperaddon_kclock.json`, listed in `preserve`)**: Registered on `self.config_path`. Defaults:
  ```json
  {
      "color": "rgba(255, 255, 255, 200)",
      "clock_font": "Menlo",
      "other_font": "Menlo",
      "clock_enabled": true,
      "date_enabled": false,
      "weather_enabled": false,
      "now_playing_enabled": false,
      "weather_city": "",
      "is_24h": true
  }
  ```
* **Dependencies**: None (`dependencies: []`; `nowplaying-cli` binary optional when `now_playing_enabled` is `true`).
* **Settings Callbacks (`inf.json["settings"]`)**:
  * `"toggle clock"` → `Plugin.toggle_clock()`
  * `"toggle date"` → `Plugin.toggle_date()`
  * `"toggle weather"` → `Plugin.toggle_weather()`
  * `"toggle now playing"` → `Plugin.toggle_now_playing()`
  * `"toggle time format"` → `Plugin.toggle_time_format()`
  * `"change city"` → `Plugin.change_city()` (`QInputDialog`)
  * `"change color"` → `Plugin.change_color()` (`QColorDialog`, saves `rgba(r, g, b, 255)`)
  * `"change clock font"` → `Plugin.change_clock_font()` (`QFontDialog`)
  * `"change other font"` → `Plugin.change_other_font()` (`QFontDialog`)
* **Hotkeys & Tray Actions**: `hotkeys: {}`, `get_actions()` returns `[]`.
* **Lifecycle Hooks**:
  * `on_screen_changed()` resolves `kp.get_target_screen_geometry()` (or primary screen) and forwards it to `ClockWidget.on_screen_changed(target_geom)` to re-center on monitor changes.
  * `update_theme()` is a no-op (user-configured color stays constant over wallpaper).
  * `unload()` unregisters the `NSWorkspace` observer and calls `_safe_destroy_widget()` (`ClockWidget.closeEvent` stops all timers, disconnects signals, stops `weather_worker` / `music_worker`, and deletes them).

### 3. Reference Pattern: Sleep-Safe `kpaper` Widget
```python
def handleSleep_(self, notification):
    if self.widget:
        self.widget.timer.stop()
        self.widget.music_timer.stop()
        self.widget.weather_timer.stop()
        if self.widget.weather_worker and self.widget.weather_worker.isRunning():
            self.widget.weather_worker.stop()
        if self.widget.music_worker and self.widget.music_worker.isRunning():
            self.widget.music_worker.stop()
```
