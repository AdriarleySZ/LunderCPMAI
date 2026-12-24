"""Aviso do Windows (balão/notificação) quando a LunderCode termina um trabalho ou precisa de você. Nunca dá erro: sem Windows, não faz nada."""

import os
import subprocess
import sys
import threading

_PS = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
    "$n = $t.GetElementsByTagName('text');"
    "$n.Item(0).AppendChild($t.CreateTextNode($env:LUNDERCODE_TITULO)) > $null;"
    "$n.Item(1).AppendChild($t.CreateTextNode($env:LUNDERCODE_TEXTO)) > $null;"
    "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($t))"
)


def _enviar(titulo: str, texto: str) -> None:
    try:
        env = dict(os.environ, LUNDERCODE_TITULO=titulo[:80], LUNDERCODE_TEXTO=texto[:200])
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _PS],
                       env=env, capture_output=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass


def avisar(titulo: str, texto: str = "") -> None:
    if sys.platform != "win32":
        return
    threading.Thread(target=_enviar, args=(titulo, texto), daemon=True).start()
