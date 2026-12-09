# Records real Windows screen clips for the Flutter Snax "Install Flutter on Windows" video.
# Runs on a GitHub Actions windows runner. Each clip -> out/<name>.mkv (+ a debug .png at the end).
import os, sys, time, subprocess, traceback, glob, json
from PIL import ImageGrab
from pywinauto import Desktop, Application, mouse, keyboard

OUT = os.path.abspath("out"); os.makedirs(OUT, exist_ok=True)
FF = os.environ["FFMPEG"]; ZIP = os.environ["FLUTTER_ZIP"]
HOME = os.environ["USERPROFILE"]; DEV = os.path.join(HOME, "develop"); FBIN = os.path.join(DEV, "flutter", "bin")
LOG = open(os.path.join(OUT, "record.log"), "a", encoding="utf-8")
def log(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); LOG.write(s + "\n"); LOG.flush()

class Rec:
    def __init__(self, name):
        self.name = name
        self.p = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "gdigrab", "-framerate", "30", "-draw_mouse", "1", "-i", "desktop",
                                   "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p", os.path.join(OUT, name + ".mkv")],
                                  stdin=subprocess.PIPE)
        time.sleep(1.5)
    def stop(self):
        time.sleep(1.0)
        try: ImageGrab.grab().save(os.path.join(OUT, self.name + ".png"))
        except Exception as e: log("grab fail", e)
        try: self.p.stdin.write(b"q"); self.p.stdin.flush(); self.p.wait(20)
        except Exception: self.p.kill()

def esc(t):
    return "".join("{" + c + "}" if c in "+^%~(){}[]" else c for c in t)

def base_env(with_flutter):
    env = dict(os.environ)
    parts = [p for p in env["PATH"].split(";") if "flutter" not in p.lower()]
    if with_flutter: parts = [FBIN] + parts
    env["PATH"] = ";".join(parts); return env

PS_INIT = "Set-Location $env:USERPROFILE; Clear-Host"
def open_ps(with_flutter=True, cwd=None):
    env = base_env(with_flutter)
    init = PS_INIT if not cwd else f"Set-Location '{cwd}'; Clear-Host"
    p = subprocess.Popen(["powershell.exe", "-NoLogo", "-NoExit", "-Command", init], creationflags=subprocess.CREATE_NEW_CONSOLE, env=env)
    for _ in range(40):
        time.sleep(0.5)
        ws = [w for w in Desktop(backend="win32").windows() if w.process_id() == p.pid or "PowerShell" in w.window_text()]
        if ws: break
    w = ws[0]; w.maximize(); w.set_focus(); time.sleep(1.0)
    return p, w

def typ(w, text, pause=0.045, enter=True):
    w.set_focus(); keyboard.send_keys(esc(text), with_spaces=True, pause=pause)
    if enter: time.sleep(0.4); keyboard.send_keys("{ENTER}")

def close_ps(p):
    try: subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    except Exception: pass
    time.sleep(1)

def minimize_all():
    keyboard.send_keys("{VK_LWIN down}d{VK_LWIN up}"); time.sleep(1.5)

# ---------------------------------------------------------------- clips
def clip_not_recognized():
    p, w = open_ps(with_flutter=False); r = Rec("not_recognized")
    typ(w, "flutter --version"); time.sleep(4); r.stop(); close_ps(p)

def clip_git():
    p, w = open_ps(with_flutter=False); r = Rec("git_version")
    typ(w, "git --version"); time.sleep(3); r.stop(); close_ps(p)

def clip_extract():
    os.makedirs(DEV, exist_ok=True)
    p, w = open_ps(with_flutter=False); r = Rec("extract")
    leaf = os.path.basename(ZIP)
    typ(w, f'Expand-Archive -Path "$env:USERPROFILE\\Downloads\\{leaf}" -DestinationPath "$env:USERPROFILE\\develop"', pause=0.03)
    time.sleep(12); r.stop(); close_ps(p)
    # Expand-Archive is very slow on the runner: finish the job with tar (the docs' Command Prompt option), off camera
    import shutil; shutil.rmtree(os.path.join(DEV, "flutter"), ignore_errors=True)
    t0 = time.time(); res = subprocess.run(["tar", "-xf", ZIP, "-C", DEV], capture_output=True, text=True); log("tar", round(time.time() - t0), res.returncode, res.stderr[-500:])
    p, w = open_ps(with_flutter=False); r = Rec("extract_done")
    typ(w, "ls $env:USERPROFILE\\develop\\flutter\\bin"); time.sleep(4); r.stop(); close_ps(p)
    env = base_env(True)
    for cmd in (["flutter", "--version"], ["flutter", "config", "--no-analytics"], ["flutter", "precache", "--windows"], ["flutter", "doctor"]):
        t = time.time(); res = subprocess.run(["cmd", "/c"] + cmd, env=env, capture_output=True, text=True, timeout=1200)
        log("warm", cmd, round(time.time() - t), res.stdout[-1500:], res.stderr[-800:])

def clip_settings_path():
    """Win+Pause -> About -> Advanced system settings -> Environment Variables -> edit Path."""
    # pre-open System Properties off camera to clear the one-time paging-file warning
    pp = subprocess.Popen(["SystemPropertiesAdvanced.exe"]); time.sleep(4)
    for _ in range(3): keyboard.send_keys("{ENTER}"); time.sleep(1.5)
    subprocess.run(["taskkill", "/F", "/IM", "SystemPropertiesAdvanced.exe"], capture_output=True); time.sleep(1)
    minimize_all(); r = Rec("env_vars")
    keyboard.send_keys("{VK_LWIN down}{VK_PAUSE}{VK_LWIN up}"); time.sleep(4)
    try:
        st = Desktop(backend="uia").window(title_re=".*Settings.*"); st.wait("visible", 10); st.maximize(); time.sleep(1.5)
        link = st.child_window(title_re="Advanced system settings", found_index=0); link.click_input(); time.sleep(3)
    except Exception as e:
        log("settings route failed", e); subprocess.Popen(["SystemPropertiesAdvanced.exe"]); time.sleep(3)
    time.sleep(2.0)
    try:
        sp = Desktop(backend="win32").window(title="System Properties"); sp.wait("visible", 15); sp.set_focus(); time.sleep(1.2)
        r_ = sp.child_window(title_re=".*nvironment Variables.*", class_name="Button").rectangle(); mouse.click(coords=((r_.left + r_.right) // 2, (r_.top + r_.bottom) // 2))
    except Exception as e:
        log("env button fallback", e); keyboard.send_keys("%n")
        time.sleep(2.5)
        if not [w for w in Desktop(backend="win32").windows() if w.window_text() == "Environment Variables"]:
            keyboard.send_keys("{ENTER}"); time.sleep(1.5); keyboard.send_keys("%n")
    time.sleep(2.5)
    time.sleep(2.5)
    # keyboard only: Path is the selected row under User variables
    keyboard.send_keys("%e"); time.sleep(2.5)            # Edit...
    keyboard.send_keys("%n"); time.sleep(1.0)            # New
    keyboard.send_keys(esc("%USERPROFILE%\\develop\\flutter\\bin"), with_spaces=True, pause=0.06); time.sleep(0.6)
    keyboard.send_keys("{ENTER}"); time.sleep(1.2)
    for _ in range(8): keyboard.send_keys("%u"); time.sleep(0.45)   # Move Up
    time.sleep(1.5); keyboard.send_keys("{ENTER}"); time.sleep(1.5)  # OK (edit)
    keyboard.send_keys("{ENTER}"); time.sleep(1.5)                  # OK (env vars)
    keyboard.send_keys("{ENTER}"); time.sleep(1.0)                  # OK (system properties)
    time.sleep(2); r.stop()
    for t in ("Settings",):
        try: Desktop(backend="uia").window(title_re=f".*{t}.*").close()
        except Exception: pass

def clip_version():
    p, w = open_ps(True); r = Rec("version")
    typ(w, "flutter --version"); time.sleep(10); typ(w, "dart --version"); time.sleep(5); r.stop(); close_ps(p)

def clip_doctor():
    p, w = open_ps(True); r = Rec("doctor")
    typ(w, "flutter doctor"); time.sleep(50); r.stop(); close_ps(p)

def clip_devices():
    p, w = open_ps(True); r = Rec("devices")
    typ(w, "flutter devices"); time.sleep(15); r.stop(); close_ps(p)

def clip_licenses():
    p, w = open_ps(True); r = Rec("licenses")
    typ(w, "flutter doctor --android-licenses"); time.sleep(12)
    for _ in range(8): keyboard.send_keys("y{ENTER}"); time.sleep(1.2)
    time.sleep(6); r.stop(); close_ps(p)

def clip_create_run():
    p, w = open_ps(True); r = Rec("create_run")
    typ(w, "flutter create my_first_app"); time.sleep(25)
    typ(w, "cd my_first_app"); time.sleep(1)
    typ(w, "flutter run -d windows")
    t0 = time.time(); app = None
    while time.time() - t0 < 420:
        time.sleep(3)
        ws = [x for x in Desktop(backend="win32").windows() if x.window_text().strip().lower() == "my_first_app"]
        if ws: app = ws[0]; break
    log("app window after", round(time.time() - t0), bool(app))
    if app:
        time.sleep(4); app.set_focus(); rc = app.rectangle(); time.sleep(1)
        for _ in range(4):
            mouse.click(coords=(rc.right - 60, rc.bottom - 60)); time.sleep(1.0)
        time.sleep(2)
    r.stop()
    try: w.set_focus(); keyboard.send_keys("q"); time.sleep(3)
    except Exception: pass
    close_ps(p)

def clip_hot_reload():
    """Edit the counter text, press r, show the change."""
    proj = os.path.join(HOME, "my_first_app")
    p, w = open_ps(True, cwd=proj); typ(w, "flutter run -d windows", pause=0.01)
    t0 = time.time(); app = None
    while time.time() - t0 < 300:
        time.sleep(3)
        ws = [x for x in Desktop(backend="win32").windows() if x.window_text().strip().lower() == "my_first_app"]
        if ws: app = ws[0]; break
    if not app: log("no app for hot reload"); close_ps(p); return
    time.sleep(3)
    # tile: terminal left, app right
    w.restore(); w.move_window(0, 0, 960, 1040); app.move_window(960, 0, 960, 1040); time.sleep(1.5)
    r = Rec("hot_reload")
    main = os.path.join(proj, "lib", "main.dart"); s = open(main, encoding="utf-8").read()
    s = s.replace("You have pushed the button this many times:", "Hello from Flutter Snax!")
    s = s.replace("Colors.deepPurple", "Colors.teal")
    open(main, "w", encoding="utf-8").write(s); time.sleep(1.5)
    w.set_focus(); keyboard.send_keys("r"); time.sleep(5)
    keyboard.send_keys("R"); time.sleep(6)
    r.stop(); w.set_focus(); keyboard.send_keys("q"); time.sleep(3); close_ps(p)

def edge(name, url, secs=10, scrolls=3):
    exe = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    p = subprocess.Popen([exe, "--no-first-run", "--no-default-browser-check", "--start-maximized", "--inprivate", "--disable-features=msImplicitSignin", url])
    time.sleep(9); r = Rec(name); time.sleep(2)
    for _ in range(scrolls): mouse.scroll(coords=(960, 600), wheel_dist=-4); time.sleep(1.6)
    time.sleep(secs - 2); r.stop()
    subprocess.run(["taskkill", "/F", "/IM", "msedge.exe"], capture_output=True); time.sleep(2)

def clip_web():
    edge("web_flutter_manual", "https://docs.flutter.dev/install/manual", scrolls=4)
    edge("web_git", "https://git-scm.com/downloads/win", scrolls=1)
    edge("web_android_studio", "https://developer.android.com/studio", scrolls=1)
    edge("web_vs", "https://visualstudio.microsoft.com/downloads/", scrolls=2)

def clip_vs_installer():
    vswhere = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
    ip = subprocess.run([vswhere, "-latest", "-property", "installationPath"], capture_output=True, text=True).stdout.strip()
    log("vs path", ip)
    setup = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\setup.exe"
    minimize_all(); r = Rec("vs_installer")
    subprocess.Popen([setup, "modify", "--installPath", ip]); time.sleep(40)
    try:
        win = Desktop(backend="uia").window(title_re=".*Visual Studio.*"); win.maximize(); time.sleep(3)
        el = win.child_window(title_re=".*Desktop development with C\\+\\+.*", found_index=0); el.click_input(); time.sleep(3); el.click_input(); time.sleep(4)
    except Exception as e: log("vs ui", e)
    time.sleep(4); r.stop()
    subprocess.run(["taskkill", "/F", "/IM", "setup.exe"], capture_output=True); subprocess.run(["taskkill", "/F", "/IM", "vs_installershell.exe"], capture_output=True)

ORDER = [("web", clip_web), ("not_recognized", clip_not_recognized), ("git", clip_git), ("extract", clip_extract), ("env_vars", clip_settings_path),
         ("version", clip_version), ("doctor", clip_doctor), ("devices", clip_devices), ("licenses", clip_licenses),
         ("create_run", clip_create_run), ("hot_reload", clip_hot_reload), ("vs_installer", clip_vs_installer)]

if __name__ == "__main__":
    want = [c for c in (sys.argv[1] if len(sys.argv) > 1 else "").split(",") if c]
    from PIL import ImageGrab as IG; log("screen", IG.grab().size)
    for name, fn in ORDER:
        if want and name not in want and not (name == "extract"): continue
        log("==", name); t = time.time()
        try: fn()
        except Exception: log(traceback.format_exc())
        log("done", name, round(time.time() - t))
