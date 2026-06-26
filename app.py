import datetime as dt
import os
import queue
import shutil
import subprocess
import threading
import webbrowser
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "Android Rescue Control"
ROOT = Path(__file__).resolve().parent
BACKUP_DIR = ROOT / "backups"
SCREENSHOT_DIR = ROOT / "screenshots"
REPORT_DIR = ROOT / "reports"
SAMSUNG_DRIVER_URL = "https://developer.samsung.com/android-usb-driver"

# scrcpy requiere Android 5.0 (API 21) o superior.
SCRCPY_MIN_SDK = 21

# Enlaces a herramientas del fabricante para el caso "sin depuracion USB".
VENDOR_LINKS = {
    "Samsung Smart Switch": "https://www.samsung.com/us/support/owners/app/smart-switch",
    "Samsung Find My Mobile": "https://findmymobile.samsung.com/",
    "Google Find My Device": "https://www.google.com/android/find",
    "Xiaomi Mi PC Suite": "https://www.mi.com/global/pc-suite",
    "Huawei HiSuite": "https://consumer.huawei.com/en/support/hisuite/",
}

COMMON_ANDROID_DIRS = [
    "/sdcard/DCIM",
    "/sdcard/Pictures",
    "/sdcard/Download",
    "/sdcard/Documents",
    "/sdcard/Movies",
    "/sdcard/Music",
    "/sdcard/WhatsApp/Media",
    "/sdcard/Android/media/com.whatsapp/WhatsApp/Media",
]

KEYEVENTS = {
    "Power": "26", "Wake": "224", "Sleep": "223", "Home": "3", "Back": "4",
    "Enter": "66", "Recents": "187", "Menu": "82", "Volume +": "24", "Volume -": "25",
}

SWIPES = {
    "Arriba": (540, 1500, 540, 500, 350),
    "Abajo": (540, 500, 540, 1500, 350),
    "Izquierda": (900, 900, 180, 900, 350),
    "Derecha": (180, 900, 900, 900, 350),
}

PROPS = {
    "Modelo": "ro.product.model",
    "Marca": "ro.product.brand",
    "Dispositivo": "ro.product.device",
    "Android": "ro.build.version.release",
    "SDK": "ro.build.version.sdk",
    "Build": "ro.build.display.id",
}


def find_executable(name: str, local: list[Path]) -> Path | None:
    for candidate in local:
        if candidate.exists():
            return candidate
    resolved = shutil.which(name)
    return Path(resolved) if resolved else None


def startupinfo():
    if os.name != "nt":
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return info


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d-%H%M%S")


class Tooling:
    def __init__(self) -> None:
        self.adb = find_executable("adb", [ROOT / "tools" / "platform-tools" / "adb.exe", ROOT / "tools" / "adb.exe"])
        self.fastboot = find_executable("fastboot", [ROOT / "tools" / "platform-tools" / "fastboot.exe", ROOT / "tools" / "fastboot.exe"])
        self.scrcpy = find_executable("scrcpy", [ROOT / "tools" / "scrcpy" / "scrcpy.exe", ROOT / "tools" / "scrcpy.exe"])
        self.java = find_executable("java", [ROOT / "tools" / "java" / "bin" / "java.exe"])
        self.androidscreencast = ROOT / "tools" / "androidscreencast" / "androidscreencast.jar"

    def run_adb(self, args: list[str], timeout: int = 15, text: bool = True) -> subprocess.CompletedProcess:
        if not self.adb:
            raise FileNotFoundError("No se encontro adb.exe")
        return subprocess.run([str(self.adb), *args], capture_output=True, text=text, timeout=timeout, startupinfo=startupinfo())

    def run_fastboot(self, args: list[str], timeout: int = 12) -> subprocess.CompletedProcess:
        if not self.fastboot:
            raise FileNotFoundError("No se encontro fastboot.exe")
        return subprocess.run([str(self.fastboot), *args], capture_output=True, text=True, timeout=timeout, startupinfo=startupinfo())

    def run_ps(self, script: str, timeout: int = 20) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True, text=True, timeout=timeout, startupinfo=startupinfo(),
        )


class RescueApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1120x760")
        self.minsize(980, 680)
        self.tooling = Tooling()
        self.device_state: str | None = None
        self.device_id: str | None = None
        self.sdk_level: int | None = None
        self.messages: queue.Queue[tuple[str, object]] = queue.Queue()
        self.screenshot_image: tk.PhotoImage | None = None
        self.screenshot_size: tuple[int, int] | None = None
        self.drag_start: tuple[int, int] | None = None
        self.auto_job: str | None = None

        self.status_var = tk.StringVar(value="Analizando...")
        self.next_step_var = tk.StringVar(value="Conecta el dispositivo por USB y presiona Actualizar.")
        self.device_var = tk.StringVar(value="-")
        self.model_var = tk.StringVar(value="-")
        self.android_var = tk.StringVar(value="-")
        self.battery_var = tk.StringVar(value="-")
        self.storage_var = tk.StringVar(value="-")
        self.adb_var = tk.StringVar()
        self.scrcpy_var = tk.StringVar()
        self.java_var = tk.StringVar()
        self.androidscreencast_var = tk.StringVar()
        self.text_var = tk.StringVar()
        self.pin_var = tk.StringVar()
        self.tap_x = tk.StringVar(value="540")
        self.tap_y = tk.StringVar(value="960")
        self.backup_dir = tk.StringVar(value=str(BACKUP_DIR))
        self.auto_capture = tk.BooleanVar(value=False)

        self.build_ui()
        self.refresh_tools()
        self.after(200, self.refresh_status)
        self.after(200, self.drain_messages)

    def build_ui(self) -> None:
        self.configure(bg="#f4f6f8")
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#f4f6f8")
        style.configure("Card.TFrame", background="#ffffff", relief="solid", borderwidth=1)
        style.configure("Title.TLabel", background="#f4f6f8", font=("Segoe UI", 18, "bold"))
        style.configure("Subtitle.TLabel", background="#f4f6f8", foreground="#475569", font=("Segoe UI", 10))
        style.configure("CardTitle.TLabel", background="#ffffff", font=("Segoe UI", 11, "bold"))
        style.configure("CardText.TLabel", background="#ffffff", foreground="#334155", font=("Segoe UI", 9))
        style.configure("State.TLabel", background="#ffffff", font=("Segoe UI", 15, "bold"))
        style.configure("TNotebook.Tab", padding=(14, 8), font=("Segoe UI", 9))

        root = ttk.Frame(self, padding=18)
        root.pack(fill="both", expand=True)
        ttk.Label(root, text=APP_TITLE, style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, text="Diagnostico, visualizacion, control y rescate de datos Android mediante ADB.", style="Subtitle.TLabel").pack(anchor="w", pady=(2, 14))

        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True)
        self.tab_status = ttk.Frame(self.tabs, padding=12)
        self.tab_control = ttk.Frame(self.tabs, padding=12)
        self.tab_capture = ttk.Frame(self.tabs, padding=12)
        self.tab_backup = ttk.Frame(self.tabs, padding=12)
        self.tab_nodebug = ttk.Frame(self.tabs, padding=12)
        self.tab_diag = ttk.Frame(self.tabs, padding=12)
        self.tab_tools = ttk.Frame(self.tabs, padding=12)
        self.tab_log = ttk.Frame(self.tabs, padding=12)
        for title, tab in [
            ("Estado", self.tab_status), ("Control", self.tab_control), ("Captura", self.tab_capture),
            ("Backup", self.tab_backup), ("Sin depuracion", self.tab_nodebug),
            ("Diagnostico", self.tab_diag), ("Herramientas", self.tab_tools),
            ("Registro", self.tab_log),
        ]:
            self.tabs.add(tab, text=title)
        self.build_status_tab()
        self.build_control_tab()
        self.build_capture_tab()
        self.build_backup_tab()
        self.build_nodebug_tab()
        self.build_diag_tab()
        self.build_tools_tab()
        self.build_log_tab()

    def card(self, parent: ttk.Frame) -> ttk.Frame:
        return ttk.Frame(parent, style="Card.TFrame", padding=14)

    def kv(self, parent: ttk.Frame, row: int, label: str, var: tk.StringVar, width: int = 600) -> None:
        ttk.Label(parent, text=label, style="CardText.TLabel").grid(row=row, column=0, sticky="w", pady=3)
        ttk.Label(parent, textvariable=var, style="CardText.TLabel", wraplength=width).grid(row=row, column=1, columnspan=3, sticky="ew", padx=(12, 0), pady=3)

    def build_status_tab(self) -> None:
        tab = self.tab_status
        tab.columnconfigure(0, weight=1)
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(1, weight=1)
        status = self.card(tab)
        status.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 12))
        status.columnconfigure(1, weight=1)
        ttk.Label(status, text="Estado", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(status, textvariable=self.status_var, style="State.TLabel").grid(row=1, column=0, columnspan=4, sticky="w", pady=(8, 8))
        self.kv(status, 2, "Dispositivo", self.device_var)
        self.kv(status, 3, "Modelo", self.model_var)
        self.kv(status, 4, "Android", self.android_var)
        self.kv(status, 5, "Bateria", self.battery_var)
        self.kv(status, 6, "Almacenamiento", self.storage_var)
        ttk.Button(status, text="Actualizar", command=self.refresh_status).grid(row=7, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(status, text="Reiniciar ADB", command=self.restart_adb).grid(row=7, column=1, sticky="ew", padx=(8, 0), pady=(12, 0))

        guide = self.card(tab)
        guide.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 12))
        ttk.Label(guide, text="Siguiente paso", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(guide, textvariable=self.next_step_var, style="CardText.TLabel", wraplength=470, justify="left").pack(anchor="w", pady=(8, 12))
        ttk.Label(guide, text="Para control remoto se necesita ADB autorizado. Si el estado es No autorizado, Android espera una confirmacion en el telefono.", style="CardText.TLabel", wraplength=470, justify="left").pack(anchor="w")

        quick = self.card(tab)
        quick.grid(row=1, column=0, columnspan=2, sticky="nsew")
        for i in range(4):
            quick.columnconfigure(i, weight=1)
        ttk.Label(quick, text="Acciones rapidas", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Button(quick, text="Abrir scrcpy", command=self.open_scrcpy).grid(row=1, column=0, sticky="ew", pady=(12, 0), padx=(0, 8))
        ttk.Button(quick, text="Capturar pantalla", command=self.capture_screen).grid(row=1, column=1, sticky="ew", pady=(12, 0), padx=8)
        ttk.Button(quick, text="Rescatar todo", command=self.start_backup).grid(row=1, column=2, sticky="ew", pady=(12, 0), padx=8)
        ttk.Button(quick, text="Generar reporte", command=self.generate_report).grid(row=1, column=3, sticky="ew", pady=(12, 0), padx=(8, 0))

    def build_control_tab(self) -> None:
        tab = self.tab_control
        tab.columnconfigure(0, weight=1)
        tab.columnconfigure(1, weight=1)
        keys = self.card(tab)
        keys.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        for i in range(4):
            keys.columnconfigure(i, weight=1)
        ttk.Label(keys, text="Teclas y texto", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        labels = ["Wake", "Power", "Home", "Back", "Enter", "Recents", "Menu", "Volume +", "Volume -", "Sleep"]
        for i, label in enumerate(labels):
            ttk.Button(keys, text=label, command=lambda v=label: self.send_key(v)).grid(row=1 + i // 4, column=i % 4, sticky="ew", padx=4, pady=(12 if i < 4 else 4, 4))
        ttk.Label(keys, text="Texto", style="CardText.TLabel").grid(row=5, column=0, columnspan=4, sticky="w", pady=(16, 4))
        ttk.Entry(keys, textvariable=self.text_var).grid(row=6, column=0, columnspan=3, sticky="ew", padx=(4, 8))
        ttk.Button(keys, text="Enviar", command=self.send_text).grid(row=6, column=3, sticky="ew", padx=4)
        ttk.Label(keys, text="PIN", style="CardText.TLabel").grid(row=7, column=0, columnspan=4, sticky="w", pady=(14, 4))
        ttk.Entry(keys, textvariable=self.pin_var, show="*").grid(row=8, column=0, columnspan=3, sticky="ew", padx=(4, 8))
        ttk.Button(keys, text="PIN + Enter", command=self.send_pin).grid(row=8, column=3, sticky="ew", padx=4)

        gestures = self.card(tab)
        gestures.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        for i in range(4):
            gestures.columnconfigure(i, weight=1)
        ttk.Label(gestures, text="Taps y swipes", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(gestures, text="Tap manual", style="CardText.TLabel").grid(row=1, column=0, columnspan=4, sticky="w", pady=(12, 4))
        ttk.Entry(gestures, textvariable=self.tap_x, width=8).grid(row=2, column=0, sticky="ew", padx=4)
        ttk.Entry(gestures, textvariable=self.tap_y, width=8).grid(row=2, column=1, sticky="ew", padx=4)
        ttk.Button(gestures, text="Tap", command=self.send_manual_tap).grid(row=2, column=2, columnspan=2, sticky="ew", padx=4)
        ttk.Label(gestures, text="Swipes basicos", style="CardText.TLabel").grid(row=3, column=0, columnspan=4, sticky="w", pady=(16, 4))
        for i, label in enumerate(SWIPES):
            ttk.Button(gestures, text=label, command=lambda v=label: self.send_named_swipe(v)).grid(row=4, column=i, sticky="ew", padx=4)
        ttk.Label(gestures, text="El visor de capturas permite tocar o arrastrar sobre la imagen real para enviar tap/swipe con coordenadas exactas.", style="CardText.TLabel", wraplength=460, justify="left").grid(row=5, column=0, columnspan=4, sticky="w", pady=(18, 0))

    def build_capture_tab(self) -> None:
        tab = self.tab_capture
        tab.rowconfigure(1, weight=1)
        tab.columnconfigure(0, weight=1)
        toolbar = self.card(tab)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for i in range(5):
            toolbar.columnconfigure(i, weight=1)
        ttk.Label(toolbar, text="Visor por capturas", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=5, sticky="w")
        ttk.Button(toolbar, text="Capturar", command=self.capture_screen).grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(10, 0))
        ttk.Button(toolbar, text="Despertar + capturar", command=self.wake_and_capture).grid(row=1, column=1, sticky="ew", padx=6, pady=(10, 0))
        ttk.Checkbutton(toolbar, text="Auto cada 2s", variable=self.auto_capture, command=self.toggle_auto_capture).grid(row=1, column=2, sticky="w", padx=6, pady=(10, 0))
        ttk.Button(toolbar, text="Abrir carpeta", command=lambda: self.open_folder(SCREENSHOT_DIR)).grid(row=1, column=3, sticky="ew", padx=6, pady=(10, 0))
        ttk.Button(toolbar, text="Limpiar", command=self.clear_canvas).grid(row=1, column=4, sticky="ew", padx=(6, 0), pady=(10, 0))
        frame = self.card(tab)
        frame.grid(row=1, column=0, sticky="nsew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(frame, bg="#111827", highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ybar = ttk.Scrollbar(frame, orient="vertical", command=self.canvas.yview)
        xbar = ttk.Scrollbar(frame, orient="horizontal", command=self.canvas.xview)
        ybar.grid(row=0, column=1, sticky="ns")
        xbar.grid(row=1, column=0, sticky="ew")
        self.canvas.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        self.canvas.create_text(28, 28, text="Sin captura. Presiona Capturar cuando ADB este listo.", anchor="nw", fill="#dbeafe", font=("Segoe UI", 11))
        self.canvas.bind("<ButtonPress-1>", self.on_canvas_press)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)

    def build_backup_tab(self) -> None:
        tab = self.tab_backup
        tab.columnconfigure(0, weight=1)
        backup = self.card(tab)
        backup.grid(row=0, column=0, sticky="ew")
        backup.columnconfigure(0, weight=1)
        ttk.Label(backup, text="Recuperacion rapida", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(backup, text="Copia carpetas comunes del almacenamiento interno y guarda un reporte dentro de la carpeta de backup.", style="CardText.TLabel", wraplength=900, justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 10))
        ttk.Entry(backup, textvariable=self.backup_dir).grid(row=2, column=0, sticky="ew")
        ttk.Button(backup, text="Elegir", command=self.choose_backup_dir).grid(row=2, column=1, padx=8)
        ttk.Button(backup, text="Rescatar todo", command=self.start_backup).grid(row=2, column=2, sticky="ew")
        folders = self.card(tab)
        folders.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        ttk.Label(folders, text="Carpetas incluidas", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(folders, text="\n".join(COMMON_ANDROID_DIRS), style="CardText.TLabel", justify="left").pack(anchor="w", pady=(8, 0))

    def build_nodebug_tab(self) -> None:
        tab = self.tab_nodebug
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)

        intro = self.card(tab)
        intro.grid(row=0, column=0, sticky="ew")
        intro.columnconfigure(0, weight=1)
        ttk.Label(intro, text="Rescate sin depuracion USB", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            intro,
            text=(
                "Si la depuracion USB nunca se activo, ADB no puede ver el telefono y no se puede activar a distancia. "
                "Pero todavia hay rutas para recuperar datos sin ADB. Probalas en este orden:"
            ),
            style="CardText.TLabel", wraplength=980, justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))

        mtp = self.card(tab)
        mtp.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        for i in range(3):
            mtp.columnconfigure(i, weight=1)
        ttk.Label(mtp, text="1) MTP / Almacenamiento (no necesita depuracion)", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(
            mtp,
            text=(
                "Si el telefono se puede desbloquear (PIN, o ya esta desbloqueado), al conectarlo aparece en el Explorador "
                "como dispositivo portatil. Desde ahi se copian DCIM, Download, WhatsApp, etc. sin ADB. En equipos antiguos "
                "muchas veces aparece incluso bloqueado, a veces como unidad extraible (modo USB Mass Storage)."
            ),
            style="CardText.TLabel", wraplength=980, justify="left",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 10))
        ttk.Button(mtp, text="Buscar telefono (MTP/USB)", command=self.detect_portable_devices).grid(row=2, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(mtp, text="Abrir 'Este equipo'", command=self.open_this_pc).grid(row=2, column=1, sticky="ew", padx=6)
        ttk.Button(mtp, text="Abrir drivers Samsung", command=lambda: webbrowser.open(SAMSUNG_DRIVER_URL)).grid(row=2, column=2, sticky="ew", padx=(6, 0))

        result = self.card(tab)
        result.grid(row=2, column=0, sticky="nsew", pady=(12, 0))
        result.rowconfigure(1, weight=1)
        result.columnconfigure(0, weight=1)
        ttk.Label(result, text="Dispositivos portatiles / recovery / fastboot detectados", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.nodebug_text = tk.Text(result, wrap="word", borderwidth=0, height=8, bg="#0f172a", fg="#e2e8f0", insertbackground="#e2e8f0")
        self.nodebug_text.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self.nodebug_text.insert("end", "Presiona 'Buscar telefono' para listar lo que Windows ve sin ADB.")

        otg = self.card(tab)
        otg.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        for i in range(2):
            otg.columnconfigure(i, weight=1)
        ttk.Label(otg, text="2) Raton por OTG (para pantalla rota sin depuracion)", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(
            otg,
            text=(
                "Con un adaptador USB-OTG y un mouse comun se controla el telefono aunque el tactil no responda:\n"
                "  a) Conecta el adaptador OTG al telefono y un mouse USB.\n"
                "  b) Aparece un puntero en pantalla. Con el desbloquea (mete el PIN) y entra a Ajustes.\n"
                "  c) Activa Opciones de desarrollador (toca 7 veces el numero de compilacion) y luego 'Depuracion USB'.\n"
                "  d) Conecta a la PC, acepta la huella RSA con el mouse y vuelve a 'Estado' -> Actualizar.\n"
                "Si el tactil funciona a medias, un teclado USB por OTG tambien sirve para meter el PIN."
            ),
            style="CardText.TLabel", wraplength=980, justify="left",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

        vendor = self.card(tab)
        vendor.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        cols = max(1, len(VENDOR_LINKS))
        for i in range(cols):
            vendor.columnconfigure(i, weight=1)
        ttk.Label(vendor, text="3) Herramientas del fabricante y recovery/fastboot", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=cols, sticky="w")
        ttk.Label(
            vendor,
            text=(
                "Smart Switch / Find My Mobile / Mi PC Suite pueden copiar o controlar sin depuracion USB (suelen requerir "
                "una sesion previa o cuenta del fabricante). Como ultimo recurso, revisa si el telefono entra en modo recovery "
                "o fastboot."
            ),
            style="CardText.TLabel", wraplength=980, justify="left",
        ).grid(row=1, column=0, columnspan=cols, sticky="w", pady=(8, 10))
        for i, (name, url) in enumerate(VENDOR_LINKS.items()):
            ttk.Button(vendor, text=name, command=lambda u=url: webbrowser.open(u)).grid(row=2, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0), pady=(0, 6))
        ttk.Button(vendor, text="Detectar recovery / fastboot", command=self.detect_recovery_fastboot).grid(row=3, column=0, columnspan=cols, sticky="ew", pady=(4, 0))

    def build_diag_tab(self) -> None:
        tab = self.tab_diag
        tab.rowconfigure(1, weight=1)
        tab.columnconfigure(0, weight=1)
        actions = self.card(tab)
        actions.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for i in range(4):
            actions.columnconfigure(i, weight=1)
        ttk.Label(actions, text="Diagnostico guiado", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Button(actions, text="Ejecutar diagnostico", command=self.run_diagnostics).grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(10, 0))
        ttk.Button(actions, text="Abrir drivers Samsung", command=lambda: webbrowser.open(SAMSUNG_DRIVER_URL)).grid(row=1, column=1, sticky="ew", padx=6, pady=(10, 0))
        ttk.Button(actions, text="Generar reporte", command=self.generate_report).grid(row=1, column=2, sticky="ew", padx=6, pady=(10, 0))
        ttk.Button(actions, text="Reiniciar ADB", command=self.restart_adb).grid(row=1, column=3, sticky="ew", padx=(6, 0), pady=(10, 0))
        output = self.card(tab)
        output.grid(row=1, column=0, sticky="nsew")
        output.rowconfigure(1, weight=1)
        output.columnconfigure(0, weight=1)
        ttk.Label(output, text="Resultado", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.diagnostic_text = tk.Text(output, wrap="word", borderwidth=0, bg="#0f172a", fg="#e2e8f0", insertbackground="#e2e8f0")
        self.diagnostic_text.grid(row=1, column=0, sticky="nsew", pady=(8, 0))

    def build_tools_tab(self) -> None:
        tab = self.tab_tools
        tab.columnconfigure(0, weight=1)
        tools = self.card(tab)
        tools.grid(row=0, column=0, sticky="ew")
        tools.columnconfigure(1, weight=1)
        ttk.Label(tools, text="Herramientas", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self.kv(tools, 1, "ADB", self.adb_var)
        self.kv(tools, 2, "scrcpy", self.scrcpy_var)
        self.kv(tools, 3, "Java", self.java_var)
        self.kv(tools, 4, "AndroidScreencast", self.androidscreencast_var)
        ttk.Button(tools, text="Abrir scrcpy", command=self.open_scrcpy).grid(row=5, column=0, sticky="ew", pady=(12, 0), padx=(0, 8))
        ttk.Button(tools, text="Abrir AndroidScreencast", command=self.open_androidscreencast).grid(row=5, column=1, sticky="ew", pady=(12, 0), padx=8)
        ttk.Button(tools, text="Abrir tools", command=lambda: self.open_folder(ROOT / "tools")).grid(row=5, column=2, sticky="ew", pady=(12, 0), padx=(8, 0))
        note = self.card(tab)
        note.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(note, text="Criterio", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(note, text="Usa scrcpy primero. AndroidScreencast queda como plan B si existe el .jar y Java esta instalado. droidVNC-NG requiere instalar app y conceder permisos, asi que no es ideal para el primer acceso.", style="CardText.TLabel", wraplength=980, justify="left").pack(anchor="w", pady=(8, 0))

    def build_log_tab(self) -> None:
        tab = self.tab_log
        tab.rowconfigure(0, weight=1)
        tab.columnconfigure(0, weight=1)
        card = self.card(tab)
        card.grid(row=0, column=0, sticky="nsew")
        card.rowconfigure(1, weight=1)
        card.columnconfigure(0, weight=1)
        ttk.Label(card, text="Registro", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.log = tk.Text(card, wrap="word", borderwidth=0, bg="#0f172a", fg="#dbeafe", insertbackground="#dbeafe")
        self.log.grid(row=1, column=0, sticky="nsew", pady=(8, 0))

    def write_log(self, message: str) -> None:
        now = dt.datetime.now().strftime("%H:%M:%S")
        self.log.insert("end", f"[{now}] {message}\n")
        self.log.see("end")

    def post(self, kind: str, payload: object) -> None:
        self.messages.put((kind, payload))

    def drain_messages(self) -> None:
        try:
            while True:
                kind, payload = self.messages.get_nowait()
                value = str(payload)
                if kind == "status": self.status_var.set(value)
                elif kind == "next": self.next_step_var.set(value)
                elif kind == "device": self.device_var.set(value)
                elif kind == "model": self.model_var.set(value)
                elif kind == "android": self.android_var.set(value)
                elif kind == "battery": self.battery_var.set(value)
                elif kind == "storage": self.storage_var.set(value)
                elif kind == "diag": self.set_diagnostic(value)
                elif kind == "nodebug": self.set_nodebug(value)
                elif kind == "shot": self.load_screenshot(Path(value))
                else: self.write_log(value)
        except queue.Empty:
            pass
        self.after(200, self.drain_messages)

    def set_diagnostic(self, text: str) -> None:
        self.diagnostic_text.delete("1.0", "end")
        self.diagnostic_text.insert("end", text)

    def set_nodebug(self, text: str) -> None:
        self.nodebug_text.delete("1.0", "end")
        self.nodebug_text.insert("end", text)

    def tool_path(self, path: Path) -> str:
        return str(path) if path.exists() else "No encontrado"

    def refresh_tools(self) -> None:
        self.tooling = Tooling()
        self.adb_var.set(str(self.tooling.adb or "No encontrado"))
        self.scrcpy_var.set(str(self.tooling.scrcpy or "No encontrado"))
        self.java_var.set(str(self.tooling.java or "No encontrado"))
        self.androidscreencast_var.set(self.tool_path(self.tooling.androidscreencast))

    def refresh_status(self) -> None:
        self.refresh_tools()
        if not self.tooling.adb:
            self.status_var.set("Falta ADB")
            self.next_step_var.set("Copia adb.exe en tools\\platform-tools o instala Android Platform Tools.")
            return
        threading.Thread(target=self._refresh_status_worker, daemon=True).start()

    def _refresh_status_worker(self) -> None:
        try:
            result = self.tooling.run_adb(["devices", "-l"], timeout=10)
        except Exception as exc:
            self.post("status", "Error con ADB")
            self.post("next", "Reinicia ADB o revisa que Windows no este bloqueando el ejecutable.")
            self.post("log", f"ADB fallo: {exc}")
            return
        devices = self.parse_devices(result.stdout)
        if not devices:
            self.device_id = None
            self.device_state = None
            self.sdk_level = None
            for kind in ["device", "model", "android", "battery", "storage"]:
                self.post(kind, "-")
            self.post("status", "Sin dispositivo")
            self.post("next", "ADB no ve el telefono. Si nunca activaste depuracion USB, ADB no es el camino: ve a la pestaña 'Sin depuracion' para rescatar por MTP, raton OTG o herramientas del fabricante. Tambien proba otro cable de datos, otro puerto o drivers Samsung.")
            self.post("log", "ADB no detecta ningun dispositivo Android.")
            return
        self.device_id, self.device_state, details = devices[0]
        self.post("device", f"{self.device_id} ({self.device_state}) {details}".strip())
        if self.device_state == "device":
            props = self.collect_props()
            try:
                self.sdk_level = int(props.get("SDK", "") or 0) or None
            except ValueError:
                self.sdk_level = None
            self.post("model", props.get("Modelo", "-") or "-")
            android_label = props.get("Android", "-") or "-"
            if self.sdk_level:
                android_label = f"{android_label} (API {self.sdk_level})"
            self.post("android", android_label)
            self.post("battery", self.battery_summary())
            self.post("storage", self.storage_summary())
            self.post("status", "Listo")
            if self.sdk_level and self.sdk_level < SCRCPY_MIN_SDK:
                self.post("next", f"ADB autorizado, pero este Android es antiguo (API {self.sdk_level} < {SCRCPY_MIN_SDK}). scrcpy no funciona aqui: usa capturas interactivas, AndroidScreencast o backup directo.")
            else:
                self.post("next", "ADB esta autorizado. Ya podes usar scrcpy, capturas interactivas, taps, swipes o backup.")
            self.post("log", f"Dispositivo autorizado: {props.get('Modelo', '-')}, Android {props.get('Android', '-')}")
        elif self.device_state == "unauthorized":
            self.post("status", "No autorizado")
            self.post("next", "Android esta pidiendo aceptar la huella RSA en el telefono.")
            self.post("log", "Dispositivo detectado, pero ADB no esta autorizado.")
        elif self.device_state == "offline":
            self.post("status", "Offline")
            self.post("next", "Reinicia ADB, reconecta el cable y desbloquea el telefono si es posible.")
            self.post("log", "ADB detecto el dispositivo como offline.")
        else:
            self.post("status", f"Estado ADB: {self.device_state}")
            self.post("next", "El dispositivo esta en un modo especial. Ejecuta Diagnostico para revisar.")

    def parse_devices(self, output: str) -> list[tuple[str, str, str]]:
        devices = []
        for line in output.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 2:
                devices.append((parts[0], parts[1], " ".join(parts[2:])))
        return devices

    def collect_props(self) -> dict[str, str]:
        return {label: self.get_prop(prop) for label, prop in PROPS.items()}

    def get_prop(self, prop: str) -> str:
        try:
            return self.tooling.run_adb(["shell", "getprop", prop], timeout=8).stdout.strip()
        except Exception:
            return ""

    def adb_shell(self, args: list[str], timeout: int = 15) -> str:
        result = self.tooling.run_adb(["shell", *args], timeout=timeout)
        return (result.stdout + result.stderr).strip()

    def battery_summary(self) -> str:
        try:
            output = self.adb_shell(["dumpsys", "battery"], timeout=10)
            level, status = "?", "?"
            for line in output.splitlines():
                line = line.strip()
                if line.startswith("level:"):
                    level = line.split(":", 1)[1].strip()
                if line.startswith("status:"):
                    status = line.split(":", 1)[1].strip()
            return f"{level}% / estado {status}"
        except Exception:
            return "-"

    def storage_summary(self) -> str:
        try:
            lines = [line for line in self.adb_shell(["df", "-h", "/sdcard"], timeout=10).splitlines() if line.strip()]
            return lines[-1] if lines else "-"
        except Exception:
            return "-"

    def ensure_adb(self) -> bool:
        self.refresh_tools()
        if not self.tooling.adb:
            messagebox.showwarning(APP_TITLE, "Falta adb.exe en tools\\platform-tools.")
            return False
        return True

    def ensure_ready(self, need_scrcpy: bool = False) -> bool:
        if not self.ensure_adb():
            return False
        if need_scrcpy and not self.tooling.scrcpy:
            messagebox.showwarning(APP_TITLE, "Falta scrcpy.exe en tools\\scrcpy.")
            return False
        if self.device_state != "device" and self.status_var.get() != "Listo":
            messagebox.showwarning(APP_TITLE, "ADB todavia no esta autorizado para controlar el telefono.")
            return False
        return True

    def open_scrcpy(self) -> None:
        if not self.ensure_ready(need_scrcpy=True):
            return
        if self.sdk_level and self.sdk_level < SCRCPY_MIN_SDK:
            messagebox.showwarning(
                APP_TITLE,
                f"Este Android es API {self.sdk_level} y scrcpy requiere API {SCRCPY_MIN_SDK} (Android 5.0).\n\n"
                "Para este equipo usa el visor por capturas, AndroidScreencast o el backup directo por ADB.",
            )
            return
        try:
            subprocess.Popen([str(self.tooling.scrcpy), "--stay-awake", "--window-title", APP_TITLE], cwd=str(ROOT), startupinfo=startupinfo())
            self.write_log("Abriendo scrcpy.")
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"No pude abrir scrcpy:\n{exc}")

    def open_androidscreencast(self) -> None:
        self.refresh_tools()
        if not self.tooling.androidscreencast.exists():
            messagebox.showwarning(APP_TITLE, "No encontre tools\\androidscreencast\\androidscreencast.jar.")
            return
        if not self.tooling.java:
            messagebox.showwarning(APP_TITLE, "No encontre Java. AndroidScreencast requiere java.exe.")
            return
        if not self.ensure_ready():
            return
        try:
            subprocess.Popen([str(self.tooling.java), "-jar", str(self.tooling.androidscreencast)], cwd=str(ROOT), startupinfo=startupinfo())
            self.write_log("Abriendo AndroidScreencast.")
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"No pude abrir AndroidScreencast:\n{exc}")

    def restart_adb(self) -> None:
        if not self.ensure_adb():
            return
        def worker() -> None:
            try:
                self.tooling.run_adb(["kill-server"], timeout=8)
                self.tooling.run_adb(["start-server"], timeout=8)
                self.post("log", "Servidor ADB reiniciado.")
            except Exception as exc:
                self.post("log", f"No pude reiniciar ADB: {exc}")
            self._refresh_status_worker()
        threading.Thread(target=worker, daemon=True).start()

    def send_key(self, label: str) -> None:
        if self.ensure_ready():
            threading.Thread(target=self._key_worker, args=(label,), daemon=True).start()

    def _key_worker(self, label: str) -> None:
        try:
            self.tooling.run_adb(["shell", "input", "keyevent", KEYEVENTS[label]], timeout=8)
            self.post("log", f"Tecla enviada: {label}")
        except Exception as exc:
            self.post("log", f"No pude enviar {label}: {exc}")

    def send_text(self) -> None:
        text = self.text_var.get()
        if text and self.ensure_ready():
            threading.Thread(target=self._text_worker, args=(text,), daemon=True).start()

    def send_pin(self) -> None:
        pin = self.pin_var.get().strip()
        if pin and self.ensure_ready():
            def worker() -> None:
                self._text_worker(pin)
                self._key_worker("Enter")
            threading.Thread(target=worker, daemon=True).start()

    def _text_worker(self, text: str) -> None:
        try:
            self.tooling.run_adb(["shell", "input", "text", text.replace(" ", "%s")], timeout=10)
            self.post("log", "Texto enviado.")
        except Exception as exc:
            self.post("log", f"No pude enviar texto: {exc}")

    def send_manual_tap(self) -> None:
        try:
            self.send_tap(int(self.tap_x.get()), int(self.tap_y.get()))
        except ValueError:
            messagebox.showwarning(APP_TITLE, "Coordenadas invalidas.")

    def send_tap(self, x: int, y: int) -> None:
        if self.ensure_ready():
            threading.Thread(target=self._tap_worker, args=(x, y), daemon=True).start()

    def _tap_worker(self, x: int, y: int) -> None:
        try:
            self.tooling.run_adb(["shell", "input", "tap", str(x), str(y)], timeout=8)
            self.post("log", f"Tap enviado en {x},{y}")
        except Exception as exc:
            self.post("log", f"No pude enviar tap: {exc}")

    def send_named_swipe(self, label: str) -> None:
        self.send_swipe(*SWIPES[label])

    def send_swipe(self, x1: int, y1: int, x2: int, y2: int, duration: int = 350) -> None:
        if self.ensure_ready():
            threading.Thread(target=self._swipe_worker, args=(x1, y1, x2, y2, duration), daemon=True).start()

    def _swipe_worker(self, x1: int, y1: int, x2: int, y2: int, duration: int) -> None:
        try:
            self.tooling.run_adb(["shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration)], timeout=10)
            self.post("log", f"Swipe enviado: {x1},{y1} -> {x2},{y2}")
        except Exception as exc:
            self.post("log", f"No pude enviar swipe: {exc}")

    def wake_and_capture(self) -> None:
        if not self.ensure_ready():
            return
        def worker() -> None:
            self._key_worker("Wake")
            self._capture_worker()
        threading.Thread(target=worker, daemon=True).start()

    def capture_screen(self) -> None:
        if self.ensure_ready():
            threading.Thread(target=self._capture_worker, daemon=True).start()

    def _capture_worker(self) -> None:
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        path = SCREENSHOT_DIR / f"screen-{stamp()}.png"
        # Camino moderno: exec-out (un solo paso, sin escribir en el telefono).
        try:
            result = self.tooling.run_adb(["exec-out", "screencap", "-p"], timeout=30, text=False)
            if result.returncode == 0 and result.stdout:
                path.write_bytes(result.stdout)
                self.post("shot", str(path))
                self.post("log", f"Captura guardada: {path}")
                return
        except Exception as exc:
            self.post("log", f"exec-out no disponible ({exc}); probando metodo para Android antiguo.")
        # Fallback para Android/ADB antiguos sin exec-out: screencap a /sdcard + pull.
        remote = "/sdcard/android-rescue-screen.png"
        try:
            cap = self.tooling.run_adb(["shell", "screencap", "-p", remote], timeout=30)
            if cap.returncode != 0:
                self.post("log", f"No pude capturar pantalla: {(cap.stderr or cap.stdout).strip() or 'sin datos'}")
                return
            pull = self.tooling.run_adb(["pull", remote, str(path)], timeout=60, text=False)
            self.tooling.run_adb(["shell", "rm", "-f", remote], timeout=10)
            if not path.exists() or path.stat().st_size == 0:
                err = pull.stderr.decode("utf-8", errors="replace") if pull.stderr else "sin datos"
                self.post("log", f"No pude descargar la captura: {err}")
                return
            self.post("shot", str(path))
            self.post("log", f"Captura guardada (modo antiguo): {path}")
        except Exception as exc:
            self.post("log", f"No pude capturar pantalla: {exc}")

    def load_screenshot(self, path: Path) -> None:
        try:
            self.screenshot_image = tk.PhotoImage(file=str(path))
            self.screenshot_size = (self.screenshot_image.width(), self.screenshot_image.height())
            self.canvas.delete("all")
            self.canvas.create_image(0, 0, image=self.screenshot_image, anchor="nw")
            self.canvas.configure(scrollregion=(0, 0, self.screenshot_size[0], self.screenshot_size[1]))
            self.tabs.select(self.tab_capture)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"No pude mostrar la captura:\n{exc}")

    def clear_canvas(self) -> None:
        self.screenshot_image = None
        self.screenshot_size = None
        self.canvas.delete("all")
        self.canvas.configure(scrollregion=(0, 0, 0, 0))
        self.canvas.create_text(28, 28, text="Sin captura.", anchor="nw", fill="#dbeafe", font=("Segoe UI", 11))

    def toggle_auto_capture(self) -> None:
        if self.auto_capture.get():
            self.schedule_auto_capture()
        elif self.auto_job:
            self.after_cancel(self.auto_job)
            self.auto_job = None

    def schedule_auto_capture(self) -> None:
        if not self.auto_capture.get():
            return
        if self.status_var.get() == "Listo":
            self.capture_screen()
        self.auto_job = self.after(2000, self.schedule_auto_capture)

    def on_canvas_press(self, event: tk.Event) -> None:
        if self.screenshot_size:
            self.drag_start = self.canvas_coords(event)

    def on_canvas_release(self, event: tk.Event) -> None:
        if not self.screenshot_size or not self.drag_start:
            return
        end = self.canvas_coords(event)
        start = self.drag_start
        self.drag_start = None
        if abs(start[0] - end[0]) < 12 and abs(start[1] - end[1]) < 12:
            self.tap_x.set(str(end[0]))
            self.tap_y.set(str(end[1]))
            self.send_tap(end[0], end[1])
        else:
            self.send_swipe(start[0], start[1], end[0], end[1], 350)

    def canvas_coords(self, event: tk.Event) -> tuple[int, int]:
        x = int(self.canvas.canvasx(event.x))
        y = int(self.canvas.canvasy(event.y))
        if self.screenshot_size:
            x = max(0, min(x, self.screenshot_size[0] - 1))
            y = max(0, min(y, self.screenshot_size[1] - 1))
        return x, y

    def choose_backup_dir(self) -> None:
        selected = filedialog.askdirectory(initialdir=str(ROOT), title="Elegir carpeta de backup")
        if selected:
            self.backup_dir.set(selected)

    def start_backup(self) -> None:
        if not self.ensure_ready():
            return
        target = Path(self.backup_dir.get()).expanduser() / f"android-backup-{stamp()}"
        threading.Thread(target=self._backup_worker, args=(target,), daemon=True).start()

    def _backup_worker(self, target: Path) -> None:
        target.mkdir(parents=True, exist_ok=True)
        self.post("log", f"Backup iniciado en {target}")
        summary = [f"Backup: {target}", f"Fecha: {dt.datetime.now().isoformat(timespec='seconds')}", ""]
        summary.extend(self.report_lines(include_windows=False))
        summary.extend(["", "Carpetas copiadas:"])
        for source in COMMON_ANDROID_DIRS:
            name = source.replace("/sdcard/", "").replace("/", "_")
            destination = target / name
            try:
                self.post("log", f"Copiando {source}...")
                result = self.tooling.run_adb(["pull", source, str(destination)], timeout=3600)
                out = (result.stdout + result.stderr).strip()
                summary.append(f"- {source}: OK")
                self.post("log", out or f"Copiado {source}")
            except subprocess.TimeoutExpired:
                summary.append(f"- {source}: tiempo agotado")
                self.post("log", f"Tiempo agotado copiando {source}")
            except Exception as exc:
                summary.append(f"- {source}: error {exc}")
                self.post("log", f"No pude copiar {source}: {exc}")
        (target / "reporte-backup.txt").write_text("\n".join(summary), encoding="utf-8")
        self.post("log", "Backup terminado.")

    def run_diagnostics(self) -> None:
        threading.Thread(target=self._diagnostic_worker, daemon=True).start()

    def _diagnostic_worker(self) -> None:
        lines = ["DIAGNOSTICO GUIADO", f"Fecha: {dt.datetime.now().isoformat(timespec='seconds')}", ""]
        lines.extend(self.report_lines(include_windows=True))
        text = "\n".join(lines)
        self.post("diag", text)
        self.post("log", "Diagnostico actualizado.")

    def generate_report(self) -> None:
        threading.Thread(target=self._report_worker, daemon=True).start()

    def _report_worker(self) -> None:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        path = REPORT_DIR / f"reporte-{stamp()}.txt"
        lines = [APP_TITLE.upper(), f"Fecha: {dt.datetime.now().isoformat(timespec='seconds')}", ""]
        lines.extend(self.report_lines(include_windows=True))
        text = "\n".join(lines)
        path.write_text(text, encoding="utf-8")
        self.post("diag", text)
        self.post("log", f"Reporte generado: {path}")

    def report_lines(self, include_windows: bool) -> list[str]:
        tools = Tooling()
        lines = [
            "Herramientas:",
            f"- ADB: {tools.adb or 'No encontrado'}",
            f"- fastboot: {tools.fastboot or 'No encontrado'}",
            f"- scrcpy: {tools.scrcpy or 'No encontrado'}",
            f"- Java: {tools.java or 'No encontrado'}",
            f"- AndroidScreencast: {self.tool_path(tools.androidscreencast)}",
            "",
        ]
        if tools.adb:
            try:
                devices = tools.run_adb(["devices", "-l"], timeout=12).stdout.strip()
            except Exception as exc:
                devices = f"Error: {exc}"
            lines.extend(["ADB devices:", devices or "Sin salida", ""])
        if self.device_state == "device":
            lines.append("Propiedades:")
            for key, value in self.collect_props().items():
                lines.append(f"- {key}: {value or '-'}")
            lines.append(f"- Bateria: {self.battery_summary()}")
            lines.append(f"- Almacenamiento: {self.storage_summary()}")
            try:
                packages = self.adb_shell(["pm", "list", "packages"], timeout=20)
                interesting = [line for line in packages.splitlines() if any(name in line.lower() for name in ["flow", "vysor", "microsoft", "vnc"])]
                lines.extend(["", "Apps de enlace/control detectadas:", *(interesting or ["- Ninguna relevante detectada."])])
            except Exception as exc:
                lines.append(f"- No pude consultar apps: {exc}")
            lines.append("")
        if include_windows:
            lines.extend(["Dispositivos USB/Windows:", self.windows_usb_devices(), "", "Lectura rapida:", self.advice()])
        return lines

    def detect_portable_devices(self) -> None:
        self.post("nodebug", "Buscando telefono por MTP/USB (sin ADB)...")
        threading.Thread(target=self._portable_worker, daemon=True).start()

    def _portable_worker(self) -> None:
        if os.name != "nt":
            self.post("nodebug", "La deteccion MTP/USB solo esta disponible en Windows.")
            return
        # Dispositivos portatiles (MTP/WPD) y unidades extraibles, que no dependen de ADB.
        script = """
        $out = @()
        $wpd = Get-PnpDevice -PresentOnly -Class WPD -ErrorAction SilentlyContinue |
          Select-Object Status, FriendlyName
        if ($wpd) { $out += '== Dispositivos portatiles (MTP/MTP) =='; $out += ($wpd | Format-Table -AutoSize | Out-String) }
        else { $out += '== Dispositivos portatiles (MTP) ==' ; $out += 'Ninguno. Desbloquea el telefono y elige "Transferir archivos / MTP" en la notificacion USB.' }
        $rem = Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=2' -ErrorAction SilentlyContinue |
          Select-Object DeviceID, VolumeName, @{N='GB';E={[math]::Round($_.Size/1GB,1)}}
        $out += ''
        if ($rem) { $out += '== Unidades extraibles (USB Mass Storage) =='; $out += ($rem | Format-Table -AutoSize | Out-String) }
        else { $out += '== Unidades extraibles ==' ; $out += 'Ninguna unidad extraible con letra.' }
        $out -join [Environment]::NewLine
        """
        try:
            result = self.tooling.run_ps(script, timeout=25)
            text = (result.stdout + result.stderr).strip() or "Sin salida."
        except Exception as exc:
            text = f"No pude consultar Windows: {exc}"
        guide = (
            "\n\nQue hacer:\n"
            "- Si aparece el telefono como dispositivo portatil, abrelo en 'Este equipo' y copia las carpetas.\n"
            "- Si no aparece, desbloquea el telefono (raton OTG si la pantalla esta rota) y en la notificacion USB elige 'Transferir archivos (MTP)'.\n"
            "- Si aparece como unidad con letra, copialo como un pendrive normal."
        )
        self.post("nodebug", text + guide)
        self.post("log", "Deteccion MTP/USB completada.")

    def open_this_pc(self) -> None:
        try:
            subprocess.Popen(["explorer.exe", "shell:MyComputerFolder"], startupinfo=startupinfo())
            self.write_log("Abriendo 'Este equipo'.")
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"No pude abrir 'Este equipo':\n{exc}")

    def detect_recovery_fastboot(self) -> None:
        self.post("nodebug", "Buscando dispositivos en recovery / fastboot...")
        threading.Thread(target=self._recovery_fastboot_worker, daemon=True).start()

    def _recovery_fastboot_worker(self) -> None:
        lines = ["== Estados ADB (incluye recovery/sideload) =="]
        try:
            adb_out = self.tooling.run_adb(["devices"], timeout=10).stdout.strip()
            lines.append(adb_out or "Sin salida.")
        except Exception as exc:
            lines.append(f"ADB no disponible: {exc}")
        lines.append("")
        lines.append("== Dispositivos fastboot ==")
        if self.tooling.fastboot:
            try:
                fb = self.tooling.run_fastboot(["devices"], timeout=10).stdout.strip()
                lines.append(fb or "Ninguno. (Sin equipos en modo fastboot/bootloader.)")
            except Exception as exc:
                lines.append(f"Error con fastboot: {exc}")
        else:
            lines.append("fastboot.exe no encontrado en tools\\platform-tools.")
        lines.append("")
        lines.append(
            "Nota: recovery y fastboot solo dan acceso a datos del usuario si el equipo ya tenia "
            "depuracion/permisos o un recovery personalizado (TWRP). No saltan el cifrado ni el bloqueo."
        )
        self.post("nodebug", "\n".join(lines))
        self.post("log", "Deteccion recovery/fastboot completada.")

    def windows_usb_devices(self) -> str:
        if os.name != "nt":
            return "Disponible solo en Windows."
        script = """
        $items = Get-PnpDevice -PresentOnly | Where-Object {
          $_.FriendlyName -match 'Samsung|Android|ADB|MTP|Portable|USB Composite|Dispositivo compuesto USB'
        } | Select-Object -First 40 Status,Class,FriendlyName,InstanceId
        if ($items) { $items | Format-Table -AutoSize | Out-String } else { 'No se encontraron dispositivos USB/Android relevantes.' }
        """
        try:
            result = self.tooling.run_ps(script, timeout=20)
            return (result.stdout + result.stderr).strip() or "Sin salida."
        except Exception as exc:
            return f"No pude consultar Windows: {exc}"

    def advice(self) -> str:
        if not Tooling().adb:
            return "Falta adb.exe en tools\\platform-tools."
        if self.device_state == "device":
            return "ADB autorizado. Usa scrcpy, captura interactiva o backup rapido."
        if self.device_state == "unauthorized":
            return "El cable y driver funcionan, pero falta aceptar la autorizacion RSA en Android."
        if self.device_state is None:
            return "ADB no ve el telefono. Proba cable de datos, puerto directo, drivers Samsung y modo transferencia si se puede desbloquear."
        return "Revisa el estado ADB y reinicia el servidor si el dispositivo queda offline."

    def open_folder(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"No pude abrir la carpeta:\n{exc}")


if __name__ == "__main__":
    app = RescueApp()
    app.mainloop()


