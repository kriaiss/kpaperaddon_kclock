import os
import json
import subprocess
import urllib.request
import objc
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QColorDialog, QFontDialog, QInputDialog
from PyQt6.QtCore import Qt, QTimer, QTime, QDate, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QColor
from PyQt6.sip import isdeleted
from AppKit import NSWorkspace, NSProcessInfo

class WeatherThread(QThread):
    data_ready = pyqtSignal(str)
    
    def __init__(self, city):
        super().__init__()
        self.city = city
        self._alive = True

    def run(self):
        try:
            city_path = f"/{self.city}" if self.city else ""
            url = f"https://wttr.in{city_path}?format=%c%t"
            req = urllib.request.Request(url, headers={'User-Agent': 'curl/7.68.0'})
            
            if not self._alive: 
                return
                
            with urllib.request.urlopen(req, timeout=5) as response:
                res = response.read().decode('utf-8').strip()
                if self._alive and res and "Unknown" not in res:
                    self.data_ready.emit(res)
        except:
            if self._alive: 
                self.data_ready.emit("Weather N/A")

    def stop(self):
        self._alive = False
        self.wait()

class NowPlayingThread(QThread):
    data_ready = pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        self._alive = True
        self.proc = None

    def run(self):
        try:
            cli = "/opt/homebrew/bin/nowplaying-cli"
            if not os.path.exists(cli):
                import shutil
                cli = shutil.which("nowplaying-cli") or "nowplaying-cli"
            cmd = [cli, "get", "artist", "title"]
            if not self._alive:
                return
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                stdout_data, _ = self.proc.communicate(timeout=5)
            except Exception:
                if self.proc:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
                stdout_data = b""
            if not self._alive:
                return
            output = stdout_data.decode("utf-8").splitlines()
            if self._alive and len(output) >= 2:
                artist, title = output[0].strip(), output[1].strip()
                artist_val = artist if artist != "null" and artist else ""
                title_val = title if title != "null" and title else ""
                if artist_val and title_val:
                    text = f"♪ {artist_val} - {title_val}"
                elif title_val:
                    text = f"♪ {title_val}"
                elif artist_val:
                    text = f"♪ {artist_val}"
                else:
                    text = ""
                if text:
                    self.data_ready.emit((text[:57] + '..') if len(text) > 60 else text)
                    return
            elif self._alive and len(output) == 1:
                val = output[0].strip()
                if val and val != "null":
                    text = f"♪ {val}"
                    self.data_ready.emit((text[:57] + '..') if len(text) > 60 else text)
                    return
            if self._alive: 
                self.data_ready.emit("")
        except: 
            if self._alive: 
                self.data_ready.emit("")
        finally:
            self.proc = None

    def stop(self):
        self._alive = False
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.kill()
            except Exception:
                pass
        self.wait()

class ClockWidget(QWidget):
    def __init__(self, ktools, config):
        super().__init__()
        self.ktools = ktools
        self.config = config
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        
        self.date_label = QLabel()
        self.label = QLabel()
        self.weather_label = QLabel()
        self.music_label = QLabel()
        
        for lbl in [self.date_label, self.label, self.weather_label, self.music_label]:
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.layout.addWidget(lbl)
            
        self.weather_worker = None
        self.music_worker = NowPlayingThread()
        self.music_worker.data_ready.connect(self.music_label.setText)
        
        self.refresh_visibility()
        self.update_styles()
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_info)
        self.timer.start(1000)
        
        self.music_timer = QTimer(self)
        self.music_timer.timeout.connect(self.fetch_music)
        self.music_timer.start(5000)
        
        self.weather_timer = QTimer(self)
        self.weather_timer.timeout.connect(self.fetch_weather)
        self.weather_timer.start(900000)
        
        QTimer.singleShot(3000, self.fetch_weather)
        self.update_info()
        self.resize(800, 500)

    def on_screen_changed(self, target_geom):
        self.move(target_geom.x() + (target_geom.width() - self.width()) // 2,
                  target_geom.y() + (target_geom.height() - self.height()) // 2)

    def update_styles(self):
        c = self.config.get("color", "rgba(255, 255, 255, 200)")
        cf = self.config.get("clock_font", "Menlo")
        of = self.config.get("other_font", "Menlo")
        
        self.date_label.setStyleSheet(f"color: {c}; font-family: '{of}'; font-size: 28px; margin-bottom: -15px; background: transparent;")
        font_size = "100px" if not self.config.get("is_24h", True) else "120px"
        self.label.setStyleSheet(f"color: {c}; font-family: '{cf}'; font-size: {font_size}; font-weight: bold; background: transparent;")
        self.weather_label.setStyleSheet(f"color: {c}; font-family: '{of}'; font-size: 24px; margin-top: -10px; background: transparent;")
        self.music_label.setStyleSheet(f"color: {c}; font-family: '{of}'; font-size: 18px; margin-top: 10px; background: transparent;")

    def refresh_visibility(self):
        self.date_label.setVisible(self.config.get("date_enabled", False))
        self.label.setVisible(self.config.get("clock_enabled", True))
        self.weather_label.setVisible(self.config.get("weather_enabled", False))
        self.music_label.setVisible(self.config.get("now_playing_enabled", False))

    def closeEvent(self, event):
        self.timer.stop()
        self.music_timer.stop()
        self.weather_timer.stop()

        if self.weather_worker:
            try: 
                self.weather_worker.data_ready.disconnect()
            except: 
                pass
            self.weather_worker.stop()
            self.weather_worker.deleteLater()
        
        if self.music_worker:
            try: 
                self.music_worker.data_ready.disconnect()
            except: 
                pass
            self.music_worker.stop()
            self.music_worker.deleteLater()
            
        super().closeEvent(event)

    def update_info(self):
        if self.label.isVisible():
            fmt = "HH:mm" if self.config.get("is_24h", True) else "hh:mm AP"
            self.label.setText(QTime.currentTime().toString(fmt))
        
        if self.date_label.isVisible():
            self.date_label.setText(QDate.currentDate().toString("dd.MM.yyyy"))

    def refresh_layout(self):
        self.refresh_visibility()
        self.update_styles()

    def fetch_weather(self):
        if self.weather_label.isVisible():
            if self.weather_worker and self.weather_worker.isRunning():
                return
            if self.weather_worker:
                self.weather_worker.deleteLater()
            worker = WeatherThread(self.config.get("weather_city", ""))
            self.weather_worker = worker
            worker.data_ready.connect(self.weather_label.setText)
            def _clear_weather_worker(w=worker):
                if self.weather_worker is w:
                    self.weather_worker = None
                w.deleteLater()
            worker.finished.connect(_clear_weather_worker)
            worker.start()

    def fetch_music(self):
        if self.music_label.isVisible() and not self.music_worker.isRunning(): 
            self.music_worker.start()

class Plugin:
    def __init__(self, ktools):
        self.ktools = ktools
        self.path = os.path.dirname(os.path.abspath(__file__))
        self.config_path = os.path.join(self.path, "kpaperaddon_kclock.json")
        self.config = {}
        self.widget = None
        self._load_config()

        self.workspace_center = NSWorkspace.sharedWorkspace().notificationCenter()
        self.workspace_center.addObserver_selector_name_object_(
            self, "handleSleep:", "NSWorkspaceWillSleepNotification", None
        )
        self.workspace_center.addObserver_selector_name_object_(
            self, "handleWake:", "NSWorkspaceDidWakeNotification", None
        )

        # macos takes an eternity to wake up
        QTimer.singleShot(2000, self.check_widget_state)

    def get_actions(self):
        return []

    def on_screen_changed(self):
        if self.widget is not None:
            try:
                from PyQt6.sip import isdeleted
                if isdeleted(self.widget):
                    self.widget = None
                    return
                kp = self.ktools.plugins.get('kpaper')
                if kp and hasattr(kp, 'get_target_screen_geometry'):
                    screen = kp.get_target_screen_geometry()
                else:
                    screen = self.ktools.app.primaryScreen().geometry()
                self.widget.on_screen_changed(screen)
            except Exception:
                pass

    def update_theme(self):
        pass

    def unload(self):
        try:
            self.workspace_center.removeObserver_(self)
        except Exception: 
            pass
        
        self._safe_destroy_widget()

    def _load_config(self):
        default_config = {
            "color": "rgba(255, 255, 255, 200)", "clock_font": "Menlo", "other_font": "Menlo",
            "clock_enabled": True, "date_enabled": False, "weather_enabled": False,
            "now_playing_enabled": False, "weather_city": "", "is_24h": True
        }
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding='utf-8') as f: 
                    self.config = json.load(f)
            except Exception: 
                self.config = default_config
        else:
            self.config = default_config
            self._save_config()

    def _save_config(self):
        try:
            with open(self.config_path, "w", encoding='utf-8') as f: 
                json.dump(self.config, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"kclock: failed to save config {e}")
            
        self.check_widget_state()
        if self.widget is not None and not isdeleted(self.widget):
            self.widget.refresh_visibility()
            self.widget.update_styles()
            self.widget.update_info()

    def _safe_destroy_widget(self):
        if self.widget is not None:
            if not isdeleted(self.widget):
                self.widget.close()
                self.widget.deleteLater()
            self.widget = None

    # just pause timers
    def handleSleep_(self, notification):
        if self.widget:
            self.widget.timer.stop()
            self.widget.music_timer.stop()
            self.widget.weather_timer.stop()
            if self.widget.weather_worker and self.widget.weather_worker.isRunning():
                self.widget.weather_worker.stop()
            if self.widget.music_worker and self.widget.music_worker.isRunning():
                self.widget.music_worker.stop()

    # restart timers
    def handleWake_(self, notification):
        if self.widget:
            self.widget.update_info()
            self.widget.timer.start(1000)
            self.widget.music_timer.start(5000)
            self.widget.weather_timer.start(900000)
        else:
            self.check_widget_state()

    def check_widget_state(self):
        active = any([
            self.config.get("clock_enabled"), 
            self.config.get("date_enabled"), 
            self.config.get("weather_enabled"), 
            self.config.get("now_playing_enabled")
        ])

        if active:
            if self.widget is not None:
                try:
                    self.widget.update_info()
                    self.widget.refresh_visibility()
                    self.widget.update_styles()
                    self.widget.show()
                except:
                    self.widget = None
            
            if self.widget is None:
                kp = self.ktools.plugins.get('kpaper')

                if kp and hasattr(kp, 'spawn_widget'):
                    self.widget = kp.spawn_widget(lambda kt: ClockWidget(kt, self.config), interactive=False)
                    if self.widget:
                        kp = self.ktools.plugins.get('kpaper')
                        if kp and hasattr(kp, 'get_target_screen_geometry'):
                            screen = kp.get_target_screen_geometry()
                        else:
                            screen = self.ktools.app.primaryScreen().geometry()
                        
                        self.widget.move(screen.x() + (screen.width() - self.widget.width()) // 2, 
                                    screen.y() + (screen.height() - self.widget.height()) // 2)
        else:
            self._safe_destroy_widget()

    def toggle_clock(self): 
        self.config["clock_enabled"] = not self.config.get("clock_enabled", True)
        self._save_config()
        
    def toggle_date(self): 
        self.config["date_enabled"] = not self.config.get("date_enabled", False)
        self._save_config()
        
    def toggle_weather(self): 
        self.config["weather_enabled"] = not self.config.get("weather_enabled", False)
        self._save_config()
        
    def toggle_now_playing(self): 
        self.config["now_playing_enabled"] = not self.config.get("now_playing_enabled", False)
        self._save_config()
        
    def toggle_time_format(self): 
        self.config["is_24h"] = not self.config.get("is_24h", True)
        self._save_config()

    def change_city(self):
        city, ok = QInputDialog.getText(None, "Weather Settings", "Enter City Name (English):", text=self.config.get("weather_city", ""))
        if ok: 
            self.config["weather_city"] = city.strip()
            self._save_config()
        if self.widget: 
            self.widget.fetch_weather()

    def change_color(self):
        color = QColorDialog.getColor(QColor(self.config.get("color", "#ffffff")))
        if color.isValid(): 
            self.config["color"] = f"rgba({color.red()}, {color.green()}, {color.blue()}, 255)"
            self._save_config()

    def change_clock_font(self):
        font, ok = QFontDialog.getFont(QFont(self.config.get("clock_font", "Menlo")))
        if ok: 
            self.config["clock_font"] = font.family()
            self._save_config()

    def change_other_font(self):
        font, ok = QFontDialog.getFont(QFont(self.config.get("other_font", "Menlo")))
        if ok: 
            self.config["other_font"] = font.family()
            self._save_config()

    def hard_refresh_widget(self):
        self._safe_destroy_widget()
        self.check_widget_state()
