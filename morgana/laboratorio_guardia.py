"""La guardia del laboratorio: avvia con dei limiti i programmi scritti da Morgana.

Il programma può leggere solo i file che gli sono stati dati (la sua cartella di lavoro), Python e i caratteri di
Windows; può scrivere solo nella cartella di lavoro. Non può avviare altri programmi, collegarsi a internet né
cancellare o cambiare file fuori dalla sua cartella. Le chiavi di Morgana non le vede: parte con un ambiente pulito.

Due livelli (test d'attacco: prima 6 tentativi su 11 riuscivano a scappare):
1. Windows stesso: il programma è chiuso in un «recinto» (job object) che non può avviare NESSUN altro programma, per
   nessuna strada (anche chiamando Windows direttamente), non tocca appunti, altre finestre né spegnimento, e ha la
   RAM limitata. Se il recinto non si può fare, il programma non parte.
2. Python: ogni operazione delicata passa da un controllo (audit hook): file fuori dalla cartella, rete, database,
   elenchi di cartelle, funzioni di Windows pericolose chiamate con ctypes, librerie che comandano il PC.

Uso: python -I laboratorio_guardia.py <cartella di lavoro> <programma.py> [cartelle in cui può scrivere...]
"""
import os
import runpy
import sys

LAVORO = os.path.realpath(sys.argv[1])
PROGRAMMA = sys.argv[2]


def _ram_massima() -> int:
    """Un terzo della memoria di questo computer, tra 1,5 e 8 GB: basta per tabelle e grafici e non blocca il PC."""
    gb, totale = 1024 ** 3, 0
    if sys.platform == "win32":
        import ctypes

        class Memoria(ctypes.Structure):
            _fields_ = [("lunga", ctypes.c_ulong), ("carico", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in "abcdefg"]

        m = Memoria(lunga=ctypes.sizeof(Memoria))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            totale = m.a
    return int(min(8 * gb, max(1.5 * gb, totale / 3))) if totale else 4 * gb


RAM_MASSIMA = _ram_massima()


def _recinto():
    """Il processo entra in un job object da cui non può uscire: al massimo 1 processo (sé stesso)."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes as w

    class Base(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

    class Esteso(ctypes.Structure):
        _fields_ = [("Basic", Base), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = w.HANDLE
    k32.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k32.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k32.GetCurrentProcess.restype = w.HANDLE
    k32.CloseHandle.argtypes = [w.HANDLE]
    lavoro = k32.CreateJobObjectW(None, None)  # senza nome: il programma non può riaprirlo per allentarlo
    limiti = Esteso()
    # 0x8 = al massimo ActiveProcessLimit processi, 0x200 = RAM di tutto il recinto, 0x400 = niente finestre d'errore
    limiti.Basic.LimitFlags = 0x8 | 0x200 | 0x400
    limiti.Basic.ActiveProcessLimit = 1
    limiti.JobMemoryLimit = RAM_MASSIMA
    interfaccia = w.DWORD(0xFF)  # niente appunti, altre finestre, desktop, impostazioni di sistema, spegnimento
    ok = (lavoro and k32.SetInformationJobObject(lavoro, 9, ctypes.byref(limiti), ctypes.sizeof(limiti))
          and k32.SetInformationJobObject(lavoro, 4, ctypes.byref(interfaccia), ctypes.sizeof(interfaccia))
          and k32.AssignProcessToJobObject(lavoro, k32.GetCurrentProcess()))
    errore = ctypes.get_last_error()
    if lavoro:
        k32.CloseHandle(lavoro)
    if not ok:
        print(f"Il laboratorio non parte: non riesco a chiudere il programma nel suo recinto (errore {errore}).",
              file=sys.stderr)
        sys.exit(3)


_recinto()  # prima di tutto il resto, e prima della guardia (che vieterebbe queste stesse funzioni)


def _cartella(p: str) -> str:
    return os.path.normcase(os.path.realpath(p)).rstrip("\\/") + os.sep


SCRITTURA = tuple(_cartella(p) for p in [LAVORO] + sys.argv[3:])
LETTURA = SCRITTURA + tuple(_cartella(p) for p in {sys.prefix, sys.base_prefix, sys.exec_prefix,
                                                  os.environ.get("SystemRoot", r"C:\Windows")})
VIETATI = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile", "os.kill",
           "socket.connect", "socket.bind", "socket.getaddrinfo", "socket.sendto", "urllib.Request", "http.client.connect",
           "winreg.CreateKey", "winreg.SetValue", "winreg.DeleteKey", "winreg.DeleteValue", "webbrowser.open",
           "_winapi.CreateProcess", "_winapi.OpenProcess", "_winapi.TerminateProcess", "_winapi.CreateJunction",
           "_winapi.CreateNamedPipe", "_winapi.CreateFile", "ctypes.dlsym/handle")
CAMBIANO = ("os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.truncate", "os.link", "os.symlink",
            "shutil.rmtree", "shutil.move", "shutil.copyfile", "os.utime")
SCRIVE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
# librerie che comandano il PC (tastiera, mouse, finestre, oggetti di Windows): nel laboratorio non servono
LIBRERIE_VIETATE = ("pyautogui", "pynput", "keyboard", "mouse", "pywinauto", "uiautomation", "comtypes", "win32com",
                    "pythoncom", "win32api", "win32file", "win32process", "win32gui", "win32ui", "win32clipboard",
                    "win32service", "win32net", "win32security", "win32job", "win32pipe", "_win32sysloader",
                    "pyperclip", "requests", "httpx", "urllib3", "aiohttp", "websocket", "websockets", "paramiko",
                    "ftplib", "smtplib", "telnetlib", "multiprocessing")
# funzioni di Windows (e della libreria C) da non chiamare con ctypes: file, processi, rete, memoria, input, COM
FUNZIONI_VIETATE = {
    "winexec", "createprocessa", "createprocessw", "createprocessasusera", "createprocessasuserw",
    "createprocesswithlogonw", "createprocesswithtokenw", "shellexecutea", "shellexecutew", "shellexecuteexa",
    "shellexecuteexw", "deletefilea", "deletefilew", "movefilea", "movefilew", "movefileexa", "movefileexw",
    "movefilewithprogressa", "movefilewithprogressw", "copyfilea", "copyfilew", "copyfileexa", "copyfileexw",
    "copyfile2", "createfilea", "createfilew", "createfile2", "replacefilea", "replacefilew", "removedirectorya",
    "removedirectoryw", "createdirectorya", "createdirectoryw", "setfileattributesa", "setfileattributesw",
    "createhardlinka", "createhardlinkw", "createsymboliclinka", "createsymboliclinkw", "shfileoperationa",
    "shfileoperationw", "loadlibrarya", "loadlibraryw", "loadlibraryexa", "loadlibraryexw", "getprocaddress",
    "virtualalloc", "virtualallocex", "virtualprotect", "virtualprotectex", "writeprocessmemory",
    "readprocessmemory", "createremotethread", "createremotethreadex", "openprocess", "terminateprocess",
    "openthread", "setwindowshookexa", "setwindowshookexw", "sendinput", "keybd_event", "mouse_event",
    "setcursorpos", "postmessagea", "postmessagew", "sendmessagea", "sendmessagew", "findwindowa", "findwindoww",
    "exitwindowsex", "initiatesystemshutdowna", "initiatesystemshutdownw", "initiatesystemshutdownexa",
    "initiatesystemshutdownexw", "cocreateinstance", "cocreateinstanceex", "cogetobject", "cogetclassobject",
    "wsastartup", "wsasocketa", "wsasocketw", "socket", "connect", "bind", "send", "sendto", "wsaconnect",
    "getaddrinfo", "getaddrinfow", "gethostbyname", "internetopena", "internetopenw", "internetopenurla",
    "internetopenurlw", "winhttpopen", "winhttpconnect", "urldownloadtofilea", "urldownloadtofilew",
    "regsetvalueexa", "regsetvalueexw", "regcreatekeyexa", "regcreatekeyexw", "regdeletekeya", "regdeletekeyw",
    "regdeletevaluea", "regdeletevaluew", "system", "_wsystem", "_popen", "_wpopen", "remove", "_wremove",
    "rename", "_wrename", "_unlink", "_wunlink", "fopen", "_wfopen", "_open", "_wopen", "_sopen", "_wsopen",
}


def _vietata(nome) -> bool:
    if isinstance(nome, int) or nome is None:  # per numero (ordinale) o per indirizzo: non si sa cosa sia
        return True
    nome = (nome.decode("ascii", "replace") if isinstance(nome, bytes) else str(nome)).lower()
    # anche le funzioni «interne» di Windows (NtCreateFile, ZwWriteFile, NtCreateUserProcess...)
    return nome in FUNZIONI_VIETATE or (nome[:2] in ("nt", "zw") and nome[2:3].isalpha() and nome[2:3] != "_"
                                         and any(p in nome for p in ("file", "process", "thread", "memory",
                                                                    "section", "key", "token")))


def _dentro(percorso, cartelle) -> bool:
    if isinstance(percorso, int) or percorso is None:
        return True  # un file già aperto (con un controllo fatto quando è stato aperto)
    if isinstance(percorso, bytes):
        percorso = os.fsdecode(percorso)
    p = os.path.normcase(os.path.realpath(os.fspath(percorso)))
    return any((p + os.sep).startswith(c) for c in cartelle)


def _guardia(evento: str, argomenti):
    if evento.startswith(VIETATI) and not (evento == "ctypes.dlopen" and _consentita(argomenti)):
        raise PermissionError(f"Nel laboratorio non si può: {evento}")
    if evento == "open":
        percorso, modo, flag = (list(argomenti) + [None, None, 0])[:3]
        scrive = bool(modo and any(c in str(modo) for c in "wax+")) or bool((flag or 0) & SCRIVE)
        if not _dentro(percorso, SCRITTURA if scrive else LETTURA):
            raise PermissionError(f"Nel laboratorio non si può {'scrivere' if scrive else 'leggere'}: {percorso}")
    elif evento.startswith(CAMBIANO):
        for percorso in argomenti[:2]:
            if isinstance(percorso, (str, bytes, os.PathLike)) and not _dentro(percorso, SCRITTURA):
                raise PermissionError(f"Nel laboratorio non si può cambiare: {percorso}")
    elif evento == "ctypes.dlopen" and not _consentita(argomenti):
        raise PermissionError(f"Nel laboratorio non si può caricare: {argomenti[0] if argomenti else ''}")
    elif evento == "ctypes.dlsym" and _vietata(argomenti[1] if len(argomenti) > 1 else None):
        raise PermissionError(f"Nel laboratorio non si può usare la funzione di Windows: {argomenti[1]}")
    elif evento == "sqlite3.connect":  # sqlite apre i file da sé, senza passare da «open»
        database = argomenti[0] if argomenti else None
        if database not in (":memory:", "", b":memory:") and not _dentro(database, SCRITTURA):
            raise PermissionError(f"Nel laboratorio non si può aprire il database: {database}")
    elif evento in ("os.listdir", "os.scandir"):
        cartella = argomenti[0] if argomenti and argomenti[0] is not None else "."
        if not _dentro(cartella, LETTURA):
            raise PermissionError(f"Nel laboratorio non si può guardare la cartella: {cartella}")
    elif evento == "import":
        modulo = str(argomenti[0]) if argomenti else ""
        if modulo.split(".")[0] in LIBRERIE_VIETATE:
            raise PermissionError(f"Nel laboratorio non si può usare la libreria: {modulo}")


def _consentita(argomenti) -> bool:
    """Le librerie di calcolo caricano le loro parti con ctypes: solo da Python e da Windows."""
    nome = argomenti[0] if argomenti else None
    return nome is None or not os.path.isabs(str(nome)) or _dentro(str(nome), LETTURA)


def _stile():
    """I mattoni dei documenti (stile_documenti.py) pronti per i programmi: si caricano adesso, perché dopo la cartella di Morgana non si legge più."""
    import importlib.util
    import linecache

    percorso = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stile_documenti.py")
    if os.path.exists(percorso):
        regola = importlib.util.spec_from_file_location("stile", percorso)
        modulo = importlib.util.module_from_spec(regola)
        regola.loader.exec_module(modulo)
        sys.modules["stile"] = modulo
        linecache.getlines(percorso)  # così un errore mostra la riga giusta


try:
    _stile()
except Exception as e:  # senza i mattoni si lavora lo stesso, con le librerie di sempre
    print(f"(i mattoni dei documenti non si caricano: {e})", file=sys.stderr)
os.chdir(LAVORO)
# con -I Python ignora PYTHONIOENCODING: senza questo «€» e «à» arriverebbero a Morgana storpiati
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")
sys.argv = [PROGRAMMA]
sys.addaudithook(_guardia)
runpy.run_path(PROGRAMMA, run_name="__main__")
