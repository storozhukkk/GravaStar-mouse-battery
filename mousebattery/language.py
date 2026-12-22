"""Tray strings selected by the active Windows display language."""

import ctypes
from dataclasses import dataclass
import winreg


@dataclass(frozen=True)
class Strings:
    refresh: str
    startup: str
    quit: str
    searching: str
    charging: str
    missing: str
    offline: str
    unavailable: str
    unsupported: str
    last: str
    startup_error: str
    path_too_long: str
    lighting: str
    effect: str
    brightness: str
    light_modes: tuple[str, ...]
    lighting_changed: str
    single_color_mode: str
    light_error: str
    apply: str
    cancel: str
    language: str
    system_language: str
    language_error: str
    sensitivity: str
    dpi_stage: str
    dpi_error: str
    dpi_changed: str
    dpi_step: str


LANGUAGES = {
    "en": Strings(
        "Refresh", "Start with Windows", "Exit", "Looking for mouse…", "Charging",
        "Receiver disconnected", "Mouse asleep or turned off", "No response", "Unsupported mouse",
        "Last reading", "Couldn’t change the startup setting",
        "Move the app to a folder with a shorter path and try again.",
        "Mouse lighting", "Effect", "Brightness",
        ("Off", "Rainbow", "Single Color Breath", "Fixed Color", "Neon", "Rainbow Breath", "Fixed Rainbow"),
        "Lighting changed on the mouse. Reopen this window to see its current settings.",
        "Choose Single Color Breath or Fixed Color to edit the color.",
        "Couldn’t confirm the lighting settings. Wake the mouse and try again.",
        "Apply", "Cancel", "Language", "Same as Windows", "Couldn’t save the language setting.",
        "Mouse sensitivity (DPI)", "DPI stage {}", "Couldn’t confirm the mouse DPI. Wake the mouse and try again.",
        "The active DPI setting changed. Open the slider again.", "Step {}"),
    "ru": Strings(
        "Обновить", "Запускать вместе с Windows", "Выход", "Поиск мыши…", "Заряжается",
        "Приёмник отключён", "Мышь спит или выключена", "Нет ответа", "Другая модель мыши",
        "Последний заряд", "Не удалось изменить автозапуск",
        "Переместите приложение в папку с более коротким путём и попробуйте снова.",
        "Подсветка мыши", "Эффект", "Яркость",
        ("Выключено", "Радуга", "Одноцветная пульсация", "Постоянный цвет", "Неон", "Радужная пульсация", "Статичная радуга"),
        "Подсветка мыши изменилась. Откройте окно ещё раз, чтобы увидеть текущие настройки.",
        "Выберите одноцветную пульсацию или постоянный цвет, чтобы изменить оттенок.",
        "Не удалось подтвердить настройки подсветки. Подвигайте мышью и попробуйте ещё раз.",
        "Применить", "Отмена", "Язык", "Как в Windows", "Не удалось сохранить выбранный язык.",
        "Чувствительность мыши (DPI)", "Ступень DPI {}", "Не удалось подтвердить DPI. Подвигайте мышью и попробуйте ещё раз.",
        "Настройка DPI на мыши изменилась. Откройте ползунок ещё раз.", "Шаг {}"),
    "uk": Strings(
        "Оновити", "Запускати разом із Windows", "Вихід", "Пошук миші…", "Заряджається",
        "Приймач від’єднано", "Миша в режимі сну або вимкнена", "Немає відповіді", "Інша модель миші",
        "Останній рівень заряду", "Не вдалося змінити налаштування автозапуску",
        "Перемістіть програму до папки з коротшим шляхом і спробуйте ще раз.",
        "Підсвічування миші", "Ефект", "Яскравість",
        ("Вимкнено", "Веселка", "Одноколірна пульсація", "Постійний колір", "Неон", "Райдужна пульсація", "Статична веселка"),
        "Підсвічування миші змінилося. Відкрийте вікно ще раз, щоб побачити поточні налаштування.",
        "Виберіть одноколірну пульсацію або постійний колір, щоб змінити відтінок.",
        "Не вдалося підтвердити налаштування підсвічування. Порухайте мишею та спробуйте ще раз.",
        "Застосувати", "Скасувати", "Мова", "Як у Windows", "Не вдалося зберегти вибрану мову.",
        "Чутливість миші (DPI)", "Рівень DPI {}", "Не вдалося підтвердити DPI. Порухайте мишею та спробуйте ще раз.",
        "Налаштування DPI на миші змінилося. Відкрийте повзунок ще раз.", "Крок {}"),
    "de": Strings(
        "Aktualisieren", "Mit Windows starten", "Beenden", "Maus wird gesucht…", "Wird geladen",
        "Empfänger getrennt", "Maus im Ruhemodus oder ausgeschaltet", "Keine Antwort", "Nicht unterstützte Maus",
        "Letzter Ladestand", "Autostart konnte nicht geändert werden",
        "Verschieben Sie die App in einen Ordner mit kürzerem Pfad und versuchen Sie es erneut.",
        "Mausbeleuchtung", "Effekt", "Helligkeit",
        ("Aus", "Regenbogen", "Einfarbiges Pulsieren", "Feste Farbe", "Neon", "Pulsierender Regenbogen", "Statischer Regenbogen"),
        "Die Mausbeleuchtung wurde geändert. Öffnen Sie das Fenster erneut, um die aktuellen Einstellungen zu sehen.",
        "Wählen Sie einfarbiges Pulsieren oder eine feste Farbe, um den Farbton zu ändern.",
        "Die Beleuchtungseinstellungen konnten nicht bestätigt werden. Bewegen Sie die Maus und versuchen Sie es erneut.",
        "Übernehmen", "Abbrechen", "Sprache", "Wie in Windows", "Die Spracheinstellung konnte nicht gespeichert werden.",
        "Mausempfindlichkeit (DPI)", "DPI-Stufe {}", "Der DPI-Wert konnte nicht bestätigt werden. Bewegen Sie die Maus und versuchen Sie es erneut.",
        "Die DPI-Einstellung hat sich geändert. Öffnen Sie den Regler erneut.", "Schrittweite {}"),
    "es": Strings(
        "Actualizar", "Iniciar con Windows", "Salir", "Buscando el ratón…", "Cargando",
        "Receptor desconectado", "Ratón en reposo o apagado", "Sin respuesta", "Ratón no compatible",
        "Última lectura", "No se pudo cambiar el inicio automático",
        "Mueve la aplicación a una carpeta con una ruta más corta y vuelve a intentarlo.",
        "Iluminación del ratón", "Efecto", "Brillo",
        ("Apagado", "Arcoíris", "Pulsación de un color", "Color fijo", "Neón", "Arcoíris pulsante", "Arcoíris fijo"),
        "La iluminación del ratón ha cambiado. Vuelve a abrir la ventana para ver los ajustes actuales.",
        "Elige pulsación de un color o color fijo para cambiar el tono.",
        "No se pudo confirmar la configuración de iluminación. Mueve el ratón e inténtalo de nuevo.",
        "Aplicar", "Cancelar", "Idioma", "Usar el idioma de Windows", "No se pudo guardar el idioma seleccionado.",
        "Sensibilidad del ratón (DPI)", "Nivel de DPI {}", "No se pudo confirmar el valor de DPI. Mueve el ratón e inténtalo de nuevo.",
        "El ajuste de DPI ha cambiado. Vuelve a abrir el control de sensibilidad.", "Paso {}"),
}


LANGUAGE_NAMES = {"de": "Deutsch", "en": "English", "es": "Español", "ru": "Русский", "uk": "Українська"}
SETTINGS_KEY = r"Software\MouseBattery"


def language_preference():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SETTINGS_KEY) as key:
            value, kind = winreg.QueryValueEx(key, "Language")
            if kind == winreg.REG_SZ and value in LANGUAGES:
                return value
    except OSError:
        pass
    return None


def save_language(code):
    if code is None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SETTINGS_KEY, access=winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, "Language")
        except FileNotFoundError:
            pass
    else:
        if code not in LANGUAGES:
            raise ValueError("Unknown language")
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, SETTINGS_KEY, access=winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "Language", 0, winreg.REG_SZ, code)


def display_language():
    kernel = ctypes.windll.kernel32
    # LANGIDs store the primary language in the low ten bits (all regional
    # variants of Spanish, for example, use the same translations).
    primary = kernel.GetUserDefaultUILanguage() & 0x3FF
    return {0x07: "de", 0x09: "en", 0x0A: "es", 0x19: "ru", 0x22: "uk"}.get(primary, "en")
