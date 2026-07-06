from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

APP_NAME = "LogiLightLite"
APP_VERSION = "0.3.5"
LOGITECH_VENDOR_ID = 0x046D
CONFIG_FILE = Path(__file__).with_name("logilightlite_config.json")
LANG_DIR = Path(__file__).with_name("lang")
OPENRGB_PATH_FILE = Path(__file__).with_name("openrgb_path.txt")
OPENRGB_SELECTOR_CACHE: dict[str, list[str]] = {}

# Reverse-engineered G203/G102 LED reports.
# These are not official Logitech APIs. More mouse models can be added here once
# their reports are known/tested.
SUPPORTED_PRODUCTS = {
    0xC084: "G203/G102 Prodigy",
    0xC092: "G203/G102 LIGHTSYNC",
}

EFFECT_LABELS_EN = {
    "solid": "Single color",
    "breathe": "Breathe",
    "cycle": "Cycle",
    "triple": "LIGHTSYNC Tripple / 3 zones",
    "wave": "LIGHTSYNC Wave",
    "blend": "LIGHTSYNC Blend",
}

EFFECTS_BY_PRODUCT = {
    0xC084: ["solid", "breathe", "cycle"],
    0xC092: ["solid", "breathe", "cycle", "triple", "wave", "blend"],
}

MAX_COLORS = 7
DEFAULT_COLORS = ["#FF8000", "#800080", "#FF8000", "#00A5FF", "#00FF66", "#FF006E", "#FFFFFF"]
EFFECT_COLOR_COUNTS = {
    "solid": 1,
    "breathe": 1,
    "cycle": 1,
    "blend": 2,
    "wave": 3,
    "triple": 3,
}


def color_count_for_effect(effect: str) -> int:
    return clamp_int(EFFECT_COLOR_COUNTS.get(effect, 1), 1, MAX_COLORS)

GHUB_PROCESS_NAMES = {
    "lghub.exe",
    "lghub_agent.exe",
    "lghub_system_tray.exe",
    "lghub_updater.exe",
    "logioptions.exe",
    "logioptionsplus.exe",
}

DEFAULT_I18N: dict[str, dict[str, str]] = {
    "en": {
        "app_header": "Set Logitech G203 lighting without keeping G HUB running",
        "language": "Language:",
        "device": "Device:",
        "refresh": "Rescan",
        "lighting_profile": "Lighting profile",
        "preset": "Preset:",
        "manual_preset": "Manual / no preset",
        "effect": "Effect:",
        "speed": "Speed:",
        "brightness": "Brightness:",
        "color1": "Color 1:",
        "color2": "Color 2:",
        "color3": "Color 3:",
        "color4": "Color 4:",
        "color5": "Color 5:",
        "color6": "Color 6:",
        "color7": "Color 7:",
        "choose": "Choose",
        "direction": "Direction:",
        "right": "right",
        "left": "left",
        "apply": "Apply",
        "save_profile": "Save profile",
        "set_and_exit": "close after apply",
        "warn_ghub": "warn if G HUB is running",
        "stop_ghub": "Stop G HUB processes",
        "openrgb_bridge": "OpenRGB fallback",
        "openrgb_fallback": "try OpenRGB if native HID fails",
        "prefer_openrgb": "prefer OpenRGB",
        "openrgb_exe": "OpenRGB.exe:",
        "browse": "Browse",
        "detect": "Auto-detect",
        "list_openrgb": "List devices",
        "apply_openrgb": "Apply via OpenRGB",
        "install_openrgb": "Install/update OpenRGB fallback",
        "show_advanced": "Advanced view",
        "hide_advanced": "Basic view",
        "openrgb_install_started": "OpenRGB fallback installer started in a separate console.",
        "openrgb_install_missing": "install_openrgb_fallback.bat was not found next to the app.",
        "openrgb_not_found": "OpenRGB.exe was not found. Install OpenRGB or place OpenRGB.exe next to this app.",
        "openrgb_detect_details": "OpenRGB auto-detect checked the app folder, tools\\OpenRGB, openrgb_path.txt, PATH, and common install locations.",
        "openrgb_found": "OpenRGB executable found: {path}",
        "openrgb_list_header": "--- OpenRGB device list ---",
        "openrgb_apply_success": "OpenRGB fallback applied the profile. {details}",
        "openrgb_apply_failed": "OpenRGB fallback failed. {details}",
        "openrgb_direct_note": "For G203 LIGHTSYNC on Windows, OpenRGB direct-color mode is used as the safe fallback; hardware effects may be approximated as static/direct colors.",
        "openrgb_effect_approximated": "OpenRGB fallback uses {effect} through the closest available OpenRGB mode and falls back to direct/static color when needed.",
        "openrgb_apply_success_compact": "OpenRGB applied color(s) {color} using selector '{selector}' and mode '{mode}'.",
        "native_failed_openrgb_succeeded": "Native HID failed, but OpenRGB fallback succeeded.\n\nNative HID error:\n{native}\n\nOpenRGB:\n{openrgb}",
        "info": "Supported: G203/G102 Prodigy (046D:C084) and G203/G102 LIGHTSYNC (046D:C092). The G203 LIGHTSYNC has 3 physical LEDs. Basic view hides OpenRGB and diagnostic logs; use Advanced view only for troubleshooting.",
        "ready": "Ready.",
        "scan_header": "--- Device scan ---",
        "scan_none": "No Logitech HID devices found.",
        "scan_done": "Scan complete: {count} Logitech HID interface(s) found.",
        "profile_saved": "Profile saved.",
        "no_device": "No device selected.",
        "unsupported_model": "This model is not mapped yet: VID:PID {vid}:{pid}.\n\nThe scan is still useful: this ID can be used to add a matching report profile.",
        "effect_not_supported": "'{effect}' is not mapped for {device}.",
        "ghub_running": "G HUB/Logitech processes appear to be running:\n\n{processes}\n\nThey may overwrite the color. Apply anyway?",
        "applying": "Applying {effect}: {color} ...",
        "success": "Success: {message}",
        "apply_error": "Error while applying lighting.",
        "no_ghub": "No running G HUB/Logitech processes found.",
        "stop_ghub_confirm": "Stop these Logitech processes?\n\n{processes}\n\nThis does not change service settings and does not uninstall anything.",
        "stopped": "Stopped: {processes}",
        "not_stopped": "No processes stopped. Permissions may be missing or the processes were already gone.",
        "color_dialog": "Choose mouse color",
        "preset_not_supported": "This preset uses '{effect}', which is not available for the selected device.",
        "preset_applied": "Preset loaded: {preset}",
        "hid_missing": "The Python package 'hidapi' is missing or could not be loaded.\n\nInstall it with:\n    python -m pip install hidapi\n\nOr run install_windows.bat.",
        "unknown_logitech": "Unknown Logitech HID device",
        "supported": "supported",
        "unknown": "unknown",
        "invalid_color_length": "Color must use RRGGBB or #RRGGBB format.",
        "invalid_color": "Invalid hex color. Example: #00AAFF",
        "internal_report_size": "Internal error: HID report has {size} bytes instead of 7 or 20.",
        "not_implemented_pid": "No LED profile is mapped for PID 0x{pid:04X}. Scan devices and add the matching report profile in app.py.",
        "not_implemented_effect_prodigy": "Effect '{effect}' is not mapped for G203/G102 Prodigy.",
        "not_implemented_effect_lightsync": "Effect '{effect}' is not mapped for G203/G102 LIGHTSYNC.",
        "reports_sent": "Reports sent to the following matching interface(s):\n{successes}",
        "not_accepted": "\n\nNot accepted:\n{errors}",
        "no_interface_accepted": "No matching interface accepted the report:\n\n{errors}",
    },
    "de": {
        "app_header": "Logitech-G203-Beleuchtung setzen, ohne G HUB dauerhaft laufen zu lassen",
        "language": "Sprache:",
        "device": "Gerät:",
        "refresh": "Neu scannen",
        "lighting_profile": "Lichtprofil",
        "preset": "Preset:",
        "manual_preset": "Manuell / kein Preset",
        "effect": "Effekt:",
        "speed": "Geschwindigkeit:",
        "brightness": "Helligkeit:",
        "color1": "Farbe 1:",
        "color2": "Farbe 2:",
        "color3": "Farbe 3:",
        "color4": "Farbe 4:",
        "color5": "Farbe 5:",
        "color6": "Farbe 6:",
        "color7": "Farbe 7:",
        "choose": "Wählen",
        "direction": "Richtung:",
        "right": "rechts",
        "left": "links",
        "apply": "Setzen",
        "save_profile": "Profil speichern",
        "set_and_exit": "danach schließen",
        "warn_ghub": "warnen, wenn G HUB läuft",
        "stop_ghub": "G HUB-Prozesse beenden",
        "openrgb_bridge": "OpenRGB-Fallback",
        "openrgb_fallback": "OpenRGB versuchen, wenn natives HID fehlschlägt",
        "prefer_openrgb": "OpenRGB bevorzugen",
        "openrgb_exe": "OpenRGB.exe:",
        "browse": "Durchsuchen",
        "detect": "Automatisch suchen",
        "list_openrgb": "Geräte listen",
        "apply_openrgb": "Über OpenRGB setzen",
        "install_openrgb": "OpenRGB-Fallback installieren/aktualisieren",
        "show_advanced": "Erweiterte Ansicht",
        "hide_advanced": "Basisansicht",
        "openrgb_install_started": "OpenRGB-Fallback-Installer wurde in einer separaten Konsole gestartet.",
        "openrgb_install_missing": "install_openrgb_fallback.bat wurde neben der App nicht gefunden.",
        "openrgb_not_found": "OpenRGB.exe wurde nicht gefunden. Installiere OpenRGB oder lege OpenRGB.exe neben diese App.",
        "openrgb_detect_details": "Die OpenRGB-Automatik hat den App-Ordner, tools\\OpenRGB, openrgb_path.txt, PATH und übliche Installationsorte geprüft.",
        "openrgb_found": "OpenRGB-Programm gefunden: {path}",
        "openrgb_list_header": "--- OpenRGB-Geräteliste ---",
        "openrgb_apply_success": "OpenRGB-Fallback hat das Profil gesetzt. {details}",
        "openrgb_apply_failed": "OpenRGB-Fallback fehlgeschlagen. {details}",
        "openrgb_direct_note": "Für G203 LIGHTSYNC unter Windows wird OpenRGB-Direktfarbe als sicherer Fallback genutzt; Hardware-Effekte können dabei nur als statische/direkte Farben angenähert werden.",
        "openrgb_effect_approximated": "OpenRGB nutzt {effect} über den nächstpassenden OpenRGB-Modus und fällt bei Bedarf auf Direkt-/statische Farbe zurück.",
        "openrgb_apply_success_compact": "OpenRGB hat Farbe(n) {color} mit Selector '{selector}' und Modus '{mode}' gesetzt.",
        "native_failed_openrgb_succeeded": "Natives HID ist fehlgeschlagen, aber der OpenRGB-Fallback war erfolgreich.\n\nNative-HID-Fehler:\n{native}\n\nOpenRGB:\n{openrgb}",
        "info": "Unterstützt: G203/G102 Prodigy (046D:C084) und G203/G102 LIGHTSYNC (046D:C092). Die G203 LIGHTSYNC hat physisch 3 LEDs. Die Basisansicht blendet OpenRGB und Diagnose-Logs aus; die erweiterte Ansicht ist für Fehlersuche gedacht.",
        "ready": "Bereit.",
        "scan_header": "--- Geräte-Scan ---",
        "scan_none": "Keine Logitech-HID-Geräte gefunden.",
        "scan_done": "Scan abgeschlossen: {count} Logitech-HID-Interface(s) gefunden.",
        "profile_saved": "Profil gespeichert.",
        "no_device": "Kein Gerät ausgewählt.",
        "unsupported_model": "Dieses Modell ist noch nicht hinterlegt: VID:PID {vid}:{pid}.\n\nDer Scan ist trotzdem nützlich: Mit dieser ID kann ein passendes Report-Profil ergänzt werden.",
        "effect_not_supported": "'{effect}' ist für {device} nicht hinterlegt.",
        "ghub_running": "G HUB/Logitech-Prozesse laufen vermutlich noch:\n\n{processes}\n\nDiese können die Farbe wieder überschreiben. Trotzdem setzen?",
        "applying": "Setze {effect}: {color} ...",
        "success": "Erfolg: {message}",
        "apply_error": "Fehler beim Setzen der Beleuchtung.",
        "no_ghub": "Keine laufenden G HUB/Logitech-Prozesse gefunden.",
        "stop_ghub_confirm": "Folgende Logitech-Prozesse beenden?\n\n{processes}\n\nDas ändert keine Diensteinstellung und deinstalliert nichts.",
        "stopped": "Beendet: {processes}",
        "not_stopped": "Keine Prozesse beendet. Eventuell fehlen Rechte oder die Prozesse waren schon weg.",
        "color_dialog": "Mausfarbe wählen",
        "preset_not_supported": "Dieses Preset nutzt '{effect}', was für das ausgewählte Gerät nicht verfügbar ist.",
        "preset_applied": "Preset geladen: {preset}",
        "hid_missing": "Das Python-Paket 'hidapi' fehlt oder konnte nicht geladen werden.\n\nInstalliere es mit:\n    python -m pip install hidapi\n\nOder starte install_windows.bat.",
        "unknown_logitech": "Unbekanntes Logitech-HID-Gerät",
        "supported": "unterstützt",
        "unknown": "unbekannt",
        "invalid_color_length": "Farbe muss im Format RRGGBB oder #RRGGBB angegeben werden.",
        "invalid_color": "Ungültige Hex-Farbe. Beispiel: #00AAFF",
        "internal_report_size": "Interner Fehler: HID-Report hat {size} Byte statt 7 oder 20.",
        "not_implemented_pid": "Für PID 0x{pid:04X} ist noch kein LED-Profil hinterlegt. Scanne die Geräte und ergänze dann das passende Report-Profil in app.py.",
        "not_implemented_effect_prodigy": "Der Effekt '{effect}' ist für G203/G102 Prodigy nicht hinterlegt.",
        "not_implemented_effect_lightsync": "Der Effekt '{effect}' ist für G203/G102 LIGHTSYNC nicht hinterlegt.",
        "reports_sent": "Reports gesendet an folgende passende Interface(s):\n{successes}",
        "not_accepted": "\n\nNicht akzeptiert:\n{errors}",
        "no_interface_accepted": "Kein passendes Interface akzeptierte den Report:\n\n{errors}",
    },
    "fr": {
        "app_header": "Régler l’éclairage Logitech G203 sans garder G HUB lancé",
        "language": "Langue :",
        "device": "Périphérique :",
        "refresh": "Rescanner",
        "lighting_profile": "Profil lumineux",
        "preset": "Préréglage :",
        "manual_preset": "Manuel / aucun préréglage",
        "effect": "Effet :",
        "speed": "Vitesse :",
        "brightness": "Luminosité :",
        "color1": "Couleur 1 :",
        "color2": "Couleur 2 :",
        "color3": "Couleur 3 :",
        "color4": "Couleur 4 :",
        "color5": "Couleur 5 :",
        "color6": "Couleur 6 :",
        "color7": "Couleur 7 :",
        "choose": "Choisir",
        "direction": "Direction :",
        "right": "droite",
        "left": "gauche",
        "apply": "Appliquer",
        "save_profile": "Enregistrer le profil",
        "set_and_exit": "fermer après application",
        "warn_ghub": "avertir si G HUB fonctionne",
        "stop_ghub": "Arrêter les processus G HUB",
        "openrgb_bridge": "Solution de repli OpenRGB",
        "openrgb_fallback": "essayer OpenRGB si le HID natif échoue",
        "prefer_openrgb": "préférer OpenRGB",
        "openrgb_exe": "OpenRGB.exe :",
        "browse": "Parcourir",
        "detect": "Détection auto",
        "list_openrgb": "Lister les périphériques",
        "apply_openrgb": "Appliquer via OpenRGB",
        "install_openrgb": "Installer/mettre à jour le repli OpenRGB",
        "show_advanced": "Vue avancée",
        "hide_advanced": "Vue de base",
        "openrgb_install_started": "L’installateur du repli OpenRGB a été lancé dans une console séparée.",
        "openrgb_install_missing": "install_openrgb_fallback.bat est introuvable à côté de l’application.",
        "openrgb_not_found": "OpenRGB.exe est introuvable. Installez OpenRGB ou placez OpenRGB.exe à côté de cette application.",
        "openrgb_detect_details": "La détection OpenRGB a vérifié le dossier de l’application, tools\\OpenRGB, openrgb_path.txt, PATH et les emplacements d’installation courants.",
        "openrgb_found": "Exécutable OpenRGB trouvé : {path}",
        "openrgb_list_header": "--- Liste des périphériques OpenRGB ---",
        "openrgb_apply_success": "La solution de repli OpenRGB a appliqué le profil. {details}",
        "openrgb_apply_failed": "La solution de repli OpenRGB a échoué. {details}",
        "openrgb_direct_note": "Pour la G203 LIGHTSYNC sous Windows, OpenRGB utilise le mode couleur directe comme repli sûr ; les effets matériels peuvent être approximés en couleur fixe/directe.",
        "openrgb_effect_approximated": "OpenRGB utilise {effect} via le mode OpenRGB le plus proche et revient à une couleur directe/statique si nécessaire.",
        "openrgb_apply_success_compact": "OpenRGB a appliqué la/les couleur(s) {color} avec le sélecteur '{selector}' et le mode '{mode}'.",
        "native_failed_openrgb_succeeded": "Le HID natif a échoué, mais la solution de repli OpenRGB a réussi.\n\nErreur HID native :\n{native}\n\nOpenRGB :\n{openrgb}",
        "info": "Pris en charge : G203/G102 Prodigy (046D:C084) et G203/G102 LIGHTSYNC (046D:C092). La G203 LIGHTSYNC possède 3 LED physiques. La vue de base masque OpenRGB et les journaux de diagnostic ; la vue avancée sert au dépannage.",
        "ready": "Prêt.",
        "scan_header": "--- Scan des périphériques ---",
        "scan_none": "Aucun périphérique Logitech HID trouvé.",
        "scan_done": "Scan terminé : {count} interface(s) HID Logitech trouvée(s).",
        "profile_saved": "Profil enregistré.",
        "no_device": "Aucun périphérique sélectionné.",
        "unsupported_model": "Ce modèle n’est pas encore mappé : VID:PID {vid}:{pid}.\n\nLe scan reste utile : cet ID peut servir à ajouter le profil de rapport correspondant.",
        "effect_not_supported": "'{effect}' n’est pas mappé pour {device}.",
        "ghub_running": "Des processus G HUB/Logitech semblent encore actifs :\n\n{processes}\n\nIls peuvent écraser la couleur. Appliquer quand même ?",
        "applying": "Application de {effect} : {color} ...",
        "success": "Succès : {message}",
        "apply_error": "Erreur lors de l’application de l’éclairage.",
        "no_ghub": "Aucun processus G HUB/Logitech actif trouvé.",
        "stop_ghub_confirm": "Arrêter ces processus Logitech ?\n\n{processes}\n\nCela ne modifie pas les services et ne désinstalle rien.",
        "stopped": "Arrêté : {processes}",
        "not_stopped": "Aucun processus arrêté. Les droits peuvent manquer ou les processus étaient déjà fermés.",
        "color_dialog": "Choisir la couleur de la souris",
        "preset_not_supported": "Ce préréglage utilise '{effect}', qui n’est pas disponible pour le périphérique sélectionné.",
        "preset_applied": "Préréglage chargé : {preset}",
        "hid_missing": "Le paquet Python 'hidapi' est manquant ou n’a pas pu être chargé.\n\nInstallez-le avec :\n    python -m pip install hidapi\n\nOu lancez install_windows.bat.",
        "unknown_logitech": "Périphérique HID Logitech inconnu",
        "supported": "pris en charge",
        "unknown": "inconnu",
        "invalid_color_length": "La couleur doit utiliser le format RRGGBB ou #RRGGBB.",
        "invalid_color": "Couleur hexadécimale invalide. Exemple : #00AAFF",
        "internal_report_size": "Erreur interne : le rapport HID a {size} octets au lieu de 7 ou 20.",
        "not_implemented_pid": "Aucun profil LED n’est mappé pour le PID 0x{pid:04X}. Scannez les périphériques puis ajoutez le profil de rapport correspondant dans app.py.",
        "not_implemented_effect_prodigy": "L’effet '{effect}' n’est pas mappé pour G203/G102 Prodigy.",
        "not_implemented_effect_lightsync": "L’effet '{effect}' n’est pas mappé pour G203/G102 LIGHTSYNC.",
        "reports_sent": "Rapports envoyés aux interfaces correspondantes suivantes :\n{successes}",
        "not_accepted": "\n\nNon accepté :\n{errors}",
        "no_interface_accepted": "Aucune interface correspondante n’a accepté le rapport :\n\n{errors}",
    },
}

LANGUAGE_NAMES = {
    "en": "English",
    "de": "Deutsch",
    "fr": "Français",
}

PRESET_KEYS = {
    "en": {
        "inner_melting": "Inner Melting",
        "red_my_green": "Red my Green",
        "aurora_core": "Aurora Core",
        "toxic_plum": "Toxic Plum",
        "ice_lava": "Ice Lava",
        "amber_circuit": "Amber Circuit",
        "deep_sea_signal": "Deep Sea Signal",
        "matrix_orchid": "Matrix Orchid",
        "solar_wind": "Solar Wind",
        "violet_terminal": "Violet Terminal",
        "cyber_grape": "Cyber Grape",
        "blue_green_split": "Blue Green Split",
        "ember_logo": "Ember Logo",
        "neon_warning": "Neon Warning",
        "mint_night": "Mint Night",
        "purple_haze": "Purple Haze",
        "cold_fire": "Cold Fire",
        "retro_arcade": "Retro Arcade",
        "arctic_pulse": "Arctic Pulse",
        "green_breath": "Green Breath",
        "blue_breath": "Blue Breath",
        "red_breath": "Red Breath",
        "slow_mood_cycle": "Slow Mood Cycle",
        "fast_demo_cycle": "Fast Demo Cycle",
        "wave_cyan_lime": "Wave Cyan Lime",
        "wave_sunset": "Wave Sunset",
        "blend_northern": "Blend Northern",
        "blend_ember": "Blend Ember",
        "blood_rift": "Blood Rift",
        "black_ember": "Black Ember",
        "venom_split": "Venom Split",
        "magenta_void": "Magenta Void",
    },
    "de": {
        "inner_melting": "Inner Melting",
        "red_my_green": "Red my Green",
        "aurora_core": "Aurora Core",
        "toxic_plum": "Toxic Plum",
        "ice_lava": "Ice Lava",
        "amber_circuit": "Amber Circuit",
        "deep_sea_signal": "Deep Sea Signal",
        "matrix_orchid": "Matrix Orchid",
        "solar_wind": "Solar Wind",
        "violet_terminal": "Violet Terminal",
        "cyber_grape": "Cyber Grape",
        "blue_green_split": "Blue Green Split",
        "ember_logo": "Ember Logo",
        "neon_warning": "Neon Warning",
        "mint_night": "Mint Night",
        "purple_haze": "Purple Haze",
        "cold_fire": "Cold Fire",
        "retro_arcade": "Retro Arcade",
        "arctic_pulse": "Arctic Pulse",
        "green_breath": "Green Breath",
        "blue_breath": "Blue Breath",
        "red_breath": "Red Breath",
        "slow_mood_cycle": "Slow Mood Cycle",
        "fast_demo_cycle": "Fast Demo Cycle",
        "wave_cyan_lime": "Wave Cyan Lime",
        "wave_sunset": "Wave Sunset",
        "blend_northern": "Blend Northern",
        "blend_ember": "Blend Ember",
        "blood_rift": "Blood Rift",
        "black_ember": "Black Ember",
        "venom_split": "Venom Split",
        "magenta_void": "Magenta Void",
    },
    "fr": {
        "inner_melting": "Inner Melting",
        "red_my_green": "Red my Green",
        "aurora_core": "Aurora Core",
        "toxic_plum": "Toxic Plum",
        "ice_lava": "Ice Lava",
        "amber_circuit": "Amber Circuit",
        "deep_sea_signal": "Deep Sea Signal",
        "matrix_orchid": "Matrix Orchid",
        "solar_wind": "Solar Wind",
        "violet_terminal": "Violet Terminal",
        "cyber_grape": "Cyber Grape",
        "blue_green_split": "Blue Green Split",
        "ember_logo": "Ember Logo",
        "neon_warning": "Neon Warning",
        "mint_night": "Mint Night",
        "purple_haze": "Purple Haze",
        "cold_fire": "Cold Fire",
        "retro_arcade": "Retro Arcade",
        "arctic_pulse": "Arctic Pulse",
        "green_breath": "Green Breath",
        "blue_breath": "Blue Breath",
        "red_breath": "Red Breath",
        "slow_mood_cycle": "Slow Mood Cycle",
        "fast_demo_cycle": "Fast Demo Cycle",
        "wave_cyan_lime": "Wave Cyan Lime",
        "wave_sunset": "Wave Sunset",
        "blend_northern": "Blend Northern",
        "blend_ember": "Blend Ember",
        "blood_rift": "Blood Rift",
        "black_ember": "Black Ember",
        "venom_split": "Venom Split",
        "magenta_void": "Magenta Void",
    },
}

@dataclass(frozen=True)
class Preset:
    key: str
    effect: str
    color1: str
    color2: str = "#FF006E"
    color3: str = "#00FF66"
    color4: str = "#00A5FF"
    color5: str = "#FFFFFF"
    color6: str = "#FF8000"
    color7: str = "#800080"
    rate_ms: int = 10000
    brightness: int = 100
    direction: str = "right"

    def color_list(self) -> list[str]:
        return [self.color1, self.color2, self.color3, self.color4, self.color5, self.color6, self.color7]


PRESETS: list[Preset] = [
    # User-defined base presets
    Preset("inner_melting", "triple", "#FF8000", "#800080", "#FF8000"),
    Preset("red_my_green", "triple", "#00FF00", "#FF0000", "#00FF00"),

    # Additional practical presets
    Preset("aurora_core", "triple", "#00FFD1", "#6CFF00", "#8B4DFF"),
    Preset("toxic_plum", "triple", "#B6FF00", "#800080", "#B6FF00"),
    Preset("ice_lava", "triple", "#00A5FF", "#FF3300", "#00A5FF"),
    Preset("amber_circuit", "triple", "#FFB000", "#00FF66", "#FFB000"),
    Preset("deep_sea_signal", "triple", "#003CFF", "#00FFF0", "#003CFF"),
    Preset("matrix_orchid", "triple", "#00FF66", "#FF00CC", "#00FF66"),
    Preset("solar_wind", "triple", "#FFFF00", "#FF8000", "#FF3300"),
    Preset("violet_terminal", "triple", "#7A2CFF", "#00FF66", "#7A2CFF"),
    Preset("cyber_grape", "triple", "#FF006E", "#8000FF", "#00E5FF"),
    Preset("blue_green_split", "triple", "#00A5FF", "#00FF00", "#00A5FF"),
    Preset("ember_logo", "triple", "#FF4000", "#FFD000", "#FF4000"),
    Preset("neon_warning", "triple", "#FF0000", "#FFFF00", "#FF0000"),
    Preset("mint_night", "triple", "#00FF99", "#18284A", "#00FF99", brightness=85),
    Preset("purple_haze", "triple", "#800080", "#FF00FF", "#800080"),
    Preset("cold_fire", "triple", "#00E5FF", "#FFFFFF", "#FF5500"),
    Preset("retro_arcade", "triple", "#FF00AA", "#00FFEE", "#FFFF00"),

    # Single-color / breathing / cycle presets
    Preset("arctic_pulse", "solid", "#BFEFFF", brightness=75),
    Preset("green_breath", "breathe", "#00FF66", rate_ms=6500, brightness=85),
    Preset("blue_breath", "breathe", "#006CFF", rate_ms=5200, brightness=90),
    Preset("red_breath", "breathe", "#FF0000", rate_ms=4600, brightness=100),
    Preset("slow_mood_cycle", "cycle", "#00A5FF", rate_ms=28000, brightness=80),
    Preset("fast_demo_cycle", "cycle", "#00A5FF", rate_ms=4200, brightness=100),

    # Effects that OpenRGB may approximate depending on the mouse/driver
    Preset("wave_cyan_lime", "wave", "#00E5FF", "#00FF66", "#003CFF", rate_ms=9000, brightness=90, direction="right"),
    Preset("wave_sunset", "wave", "#FF3300", "#FFB000", "#800080", rate_ms=7000, brightness=100, direction="left"),
    Preset("blend_northern", "blend", "#00FFD1", "#8B4DFF", rate_ms=12000, brightness=85),
    Preset("blend_ember", "blend", "#FF3300", "#FFD000", rate_ms=10000, brightness=90),

    # Additional three-LED and two-color presets that match the tested G203 LIGHTSYNC layout.
    Preset("blood_rift", "triple", "#DD0000", "#000000", "#DD0000"),
    Preset("black_ember", "triple", "#FF3300", "#000000", "#FF3300"),
    Preset("venom_split", "triple", "#00FF66", "#000000", "#00FF66"),
    Preset("magenta_void", "blend", "#FF00AA", "#000000", rate_ms=11000, brightness=90),
]

def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_config(data: dict) -> None:
    CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    merged.update({str(k): v for k, v in override.items()})
    return merged


def load_language(lang: str) -> dict:
    lang = lang if lang in DEFAULT_I18N else "en"
    result = dict(DEFAULT_I18N["en"])
    if lang != "en":
        result.update(DEFAULT_I18N.get(lang, {}))
    path = LANG_DIR / f"{lang}.json"
    if path.exists():
        try:
            external = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(external, dict):
                result = deep_merge(result, external)
        except Exception:
            pass
    return result


def t_static(key: str, lang: str = "en", **kwargs) -> str:
    strings = load_language(lang)
    value = strings.get(key, DEFAULT_I18N["en"].get(key, key))
    if not isinstance(value, str):
        value = str(value)
    return value.format(**kwargs) if kwargs else value


def import_hid():
    try:
        import hid  # type: ignore
        return hid
    except Exception as exc:
        raise RuntimeError(t_static("hid_missing")) from exc


@dataclass(frozen=True)
class HidDeviceInfo:
    path: object
    vendor_id: int
    product_id: int
    product_string: str
    manufacturer_string: str
    serial_number: str
    usage_page: Optional[int]
    usage: Optional[int]
    interface_number: Optional[int]

    @property
    def supported(self) -> bool:
        return self.product_id in SUPPORTED_PRODUCTS

    @property
    def supported_name(self) -> str:
        return SUPPORTED_PRODUCTS.get(self.product_id, "Unknown Logitech HID device")

    def short_name(self, strings: Optional[dict[str, str]] = None) -> str:
        strings = strings or load_language("en")
        known = SUPPORTED_PRODUCTS.get(self.product_id)
        product = self.product_string or known or strings.get("unknown_logitech", "Unknown Logitech HID device")
        support = strings.get("supported", "supported") if self.supported else strings.get("unknown", "unknown")
        up = f"up=0x{self.usage_page:04X}" if self.usage_page is not None else "up=?"
        use = f"use=0x{self.usage:04X}" if self.usage is not None else "use=?"
        iface = f"if={self.interface_number}" if self.interface_number is not None else "if=?"
        return f"{product}  VID:PID {self.vendor_id:04X}:{self.product_id:04X}  {iface} {up} {use}  [{support}]"


def normalize_hid_entry(entry: dict) -> HidDeviceInfo:
    def as_int(value):
        if value is None:
            return None
        try:
            return int(value)
        except Exception:
            return None

    return HidDeviceInfo(
        path=entry.get("path"),
        vendor_id=int(entry.get("vendor_id", 0)),
        product_id=int(entry.get("product_id", 0)),
        product_string=entry.get("product_string") or "",
        manufacturer_string=entry.get("manufacturer_string") or "",
        serial_number=entry.get("serial_number") or "",
        usage_page=as_int(entry.get("usage_page")),
        usage=as_int(entry.get("usage")),
        interface_number=as_int(entry.get("interface_number")),
    )


def scan_logitech_devices() -> list[HidDeviceInfo]:
    hid = import_hid()
    entries = hid.enumerate(LOGITECH_VENDOR_ID, 0)
    devices = [normalize_hid_entry(e) for e in entries]

    def priority(d: HidDeviceInfo) -> tuple[int, int, int, str]:
        supported = 0 if d.supported else 1
        iface = d.interface_number if d.interface_number is not None else 99
        iface_score = 0 if iface == 1 else 1
        vendor_usage = 0 if d.usage_page in (0xFF00, 0xFF43, 0xFF01) else 1
        return (supported, iface_score, vendor_usage, iface, d.short_name(load_language("en")))

    return sorted(devices, key=priority)


def clamp_int(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


def rgb_from_hex(hex_color: str) -> bytes:
    c = hex_color.strip().lstrip("#")
    if len(c) != 6:
        raise ValueError(t_static("invalid_color_length"))
    try:
        return bytes.fromhex(c)
    except ValueError as exc:
        raise ValueError(t_static("invalid_color")) from exc


def normalize_hex_color(hex_color: str) -> str:
    rgb_from_hex(hex_color)
    c = hex_color.strip().lstrip("#").upper()
    return f"#{c}"


def rate_hex_ms(rate_ms: int) -> str:
    return f"{clamp_int(rate_ms, 1000, 65535):04x}"


def brightness_hex(brightness_percent: int) -> str:
    return f"{clamp_int(brightness_percent, 1, 100):02x}"


def report_from_hex(hex_string: str) -> bytes:
    data = bytes.fromhex(hex_string)
    if len(data) not in (7, 20):
        raise ValueError(t_static("internal_report_size", size=len(data)))
    return data


def prodigy_report(effect: str, color1: str, rate_ms: int, brightness: int) -> list[bytes]:
    color = normalize_hex_color(color1).lstrip("#").lower()
    rate = rate_hex_ms(rate_ms)
    bright = brightness_hex(brightness)

    if effect == "solid":
        return [report_from_hex(f"11ff0e3b0001{color}0000000000000000000000")]
    if effect == "cycle":
        return [report_from_hex(f"11ff0e3b00020000000000{rate}{bright}000000000000")]
    if effect == "breathe":
        return [report_from_hex(f"11ff0e3b0003{color}{rate}00{bright}00000000000000")]
    raise NotImplementedError(t_static("not_implemented_effect_prodigy", effect=effect))


def lightsync_disable_onboard_memory_report() -> bytes:
    # Required by the known G203 LIGHTSYNC transient lighting commands.
    return report_from_hex("10ff0e5b010305")


def lightsync_report(
    effect: str,
    color1: str,
    color2: str,
    color3: str,
    rate_ms: int,
    brightness: int,
    direction: str,
) -> list[bytes]:
    c1 = normalize_hex_color(color1).lstrip("#").lower()
    c2 = normalize_hex_color(color2).lstrip("#").lower()
    c3 = normalize_hex_color(color3).lstrip("#").lower()
    rate = rate_hex_ms(rate_ms)
    bright = brightness_hex(brightness)
    rate_u8 = rate[0:2]
    rate_l8 = rate[2:4]
    dir_state = "06" if direction == "left" else "01"

    if effect == "solid":
        return [
            lightsync_disable_onboard_memory_report(),
            report_from_hex(f"11ff0e1b0001{c1}0000000000000001000000"),
        ]
    if effect == "cycle":
        return [
            lightsync_disable_onboard_memory_report(),
            report_from_hex(f"11ff0e1b00020000000000{rate}{bright}000001000000"),
        ]
    if effect == "breathe":
        return [
            lightsync_disable_onboard_memory_report(),
            report_from_hex(f"11ff0e1b0004{c1}{rate}00{bright}00000001000000"),
        ]
    if effect == "wave":
        return [
            lightsync_disable_onboard_memory_report(),
            report_from_hex(f"11ff0e1b0003000000000000{rate_l8}{dir_state}{bright}{rate_u8}01000000"),
        ]
    if effect == "blend":
        return [
            lightsync_disable_onboard_memory_report(),
            report_from_hex(f"11ff0e1b0006000000000000{rate_l8}{rate_u8}{bright}0001000000"),
        ]
    if effect == "triple":
        return [
            report_from_hex(f"11ff121b01{c1}02{c2}03{c3}00000000"),
            report_from_hex("11ff127b00000000000000000000000000000000"),
        ]
    raise NotImplementedError(t_static("not_implemented_effect_lightsync", effect=effect))


def reports_for_product(
    product_id: int,
    effect: str,
    color1: str,
    color2: str,
    color3: str,
    rate_ms: int,
    brightness: int,
    direction: str,
) -> list[bytes]:
    if product_id == 0xC084:
        return prodigy_report(effect, color1, rate_ms, brightness)
    if product_id == 0xC092:
        return lightsync_report(effect, color1, color2, color3, rate_ms, brightness, direction)
    raise NotImplementedError(t_static("not_implemented_pid", pid=product_id))


def read_ack_safely(dev, size: int = 20, timeout_ms: int = 80) -> None:
    try:
        dev.read(size, timeout_ms)
    except Exception:
        pass


def decode_windows_hid_path(path: object) -> str:
    """Return a Windows HID device path as a Unicode string."""
    if isinstance(path, str):
        return path
    if isinstance(path, bytes):
        # cython-hidapi normally returns UTF-8-ish byte paths on Windows, but
        # older builds can contain NUL-separated UTF-16 data. Be defensive.
        if b"\x00" in path:
            for encoding in ("utf-16-le", "utf-16"):
                try:
                    decoded = path.decode(encoding, errors="ignore").strip("\x00")
                    if decoded.startswith("\\\\"):
                        return decoded
                except Exception:
                    pass
        for encoding in ("utf-8", "mbcs", "latin-1"):
            try:
                return path.decode(encoding, errors="ignore")
            except Exception:
                pass
    return str(path)


def windows_error_message(code: int) -> str:
    if not code:
        return "unknown Windows error"
    try:
        return f"WinError {code}: {ctypes.FormatError(code).strip()}"
    except Exception:
        return f"WinError {code}"


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", ctypes.c_ushort),
        ("UsagePage", ctypes.c_ushort),
        ("InputReportByteLength", ctypes.c_ushort),
        ("OutputReportByteLength", ctypes.c_ushort),
        ("FeatureReportByteLength", ctypes.c_ushort),
        ("Reserved", ctypes.c_ushort * 17),
        ("NumberLinkCollectionNodes", ctypes.c_ushort),
        ("NumberInputButtonCaps", ctypes.c_ushort),
        ("NumberInputValueCaps", ctypes.c_ushort),
        ("NumberInputDataIndices", ctypes.c_ushort),
        ("NumberOutputButtonCaps", ctypes.c_ushort),
        ("NumberOutputValueCaps", ctypes.c_ushort),
        ("NumberOutputDataIndices", ctypes.c_ushort),
        ("NumberFeatureButtonCaps", ctypes.c_ushort),
        ("NumberFeatureValueCaps", ctypes.c_ushort),
        ("NumberFeatureDataIndices", ctypes.c_ushort),
    ]


def windows_hid_libs():
    wintypes = ctypes.wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    hid_dll = ctypes.WinDLL("hid", use_last_error=True)

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.WriteFile.argtypes = [
        wintypes.HANDLE,
        wintypes.LPCVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    kernel32.WriteFile.restype = wintypes.BOOL

    hid_dll.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
    hid_dll.HidD_GetPreparsedData.restype = wintypes.BOOLEAN
    hid_dll.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    hid_dll.HidD_FreePreparsedData.restype = wintypes.BOOLEAN
    hid_dll.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
    hid_dll.HidP_GetCaps.restype = ctypes.c_long
    hid_dll.HidD_SetOutputReport.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid_dll.HidD_SetOutputReport.restype = wintypes.BOOLEAN

    return kernel32, hid_dll


def windows_open_hid_handle(path: str, access: int):
    kernel32, _ = windows_hid_libs()
    wintypes = ctypes.wintypes
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    OPEN_EXISTING = 3
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    ctypes.set_last_error(0)
    handle = kernel32.CreateFileW(
        path,
        access,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        0,
        None,
    )
    handle_value = handle if isinstance(handle, int) else handle.value
    if not handle_value or handle_value == INVALID_HANDLE_VALUE:
        raise OSError(ctypes.get_last_error(), windows_error_message(ctypes.get_last_error()))
    return handle


def get_windows_hid_caps(device_path: object) -> tuple[int, int, int]:
    """Return (input_len, output_len, feature_len) for a Windows HID path."""
    if platform.system().lower() != "windows":
        return (0, 0, 0)
    kernel32, hid_dll = windows_hid_libs()
    path = decode_windows_hid_path(device_path)
    handle = windows_open_hid_handle(path, 0)
    preparsed = ctypes.c_void_p()
    try:
        ctypes.set_last_error(0)
        if not hid_dll.HidD_GetPreparsedData(handle, ctypes.byref(preparsed)):
            err = ctypes.get_last_error()
            raise RuntimeError(f"HidD_GetPreparsedData failed: {windows_error_message(err)}")
        caps = HIDP_CAPS()
        status = hid_dll.HidP_GetCaps(preparsed, ctypes.byref(caps))
        if status != 0x00110000:  # HIDP_STATUS_SUCCESS
            raise RuntimeError(f"HidP_GetCaps failed: 0x{status & 0xFFFFFFFF:08X}")
        return (int(caps.InputReportByteLength), int(caps.OutputReportByteLength), int(caps.FeatureReportByteLength))
    finally:
        if preparsed:
            try:
                hid_dll.HidD_FreePreparsedData(preparsed)
            except Exception:
                pass
        kernel32.CloseHandle(handle)


def padded_report_variants(report: bytes, target_len: int) -> list[bytes]:
    """Return report variants for Windows HID.

    Windows HID APIs often require the buffer to match the collection's report
    byte length exactly. Earlier builds sent the raw 7/20 byte report only; on
    some systems that is rejected even when the actual protocol bytes are right.
    """
    variants: list[bytes] = []

    def add(buf: bytes):
        if buf not in variants:
            variants.append(buf)

    if target_len and target_len >= len(report):
        add(report + bytes(target_len - len(report)))
    add(report)
    for fallback_len in (21, 20, 65, 64):
        if fallback_len >= len(report):
            add(report + bytes(fallback_len - len(report)))
    return variants


def caps_text(caps: tuple[int, int, int] | None) -> str:
    if not caps:
        return "caps unavailable"
    return f"caps in={caps[0]} out={caps[1]} feature={caps[2]}"


def send_windows_writefile_output_report(device_path: object, report: bytes) -> str:
    """Send HID Output Report through native Windows WriteFile with padding."""
    if platform.system().lower() != "windows":
        raise RuntimeError("Windows WriteFile is only available on Windows")

    kernel32, _ = windows_hid_libs()
    wintypes = ctypes.wintypes
    GENERIC_WRITE = 0x40000000
    path = decode_windows_hid_path(device_path)
    caps: tuple[int, int, int] | None = None
    cap_error = ""
    try:
        caps = get_windows_hid_caps(device_path)
    except Exception as exc:
        cap_error = f"; caps query failed: {exc}"

    handle = windows_open_hid_handle(path, GENERIC_WRITE)
    errors: list[str] = []
    try:
        target_len = caps[1] if caps else 0
        for candidate in padded_report_variants(report, target_len):
            written = wintypes.DWORD(0)
            buf = (ctypes.c_ubyte * len(candidate)).from_buffer_copy(candidate)
            ctypes.set_last_error(0)
            ok = kernel32.WriteFile(handle, ctypes.byref(buf), len(candidate), ctypes.byref(written), None)
            if ok and int(written.value) > 0:
                capnote = f", {caps_text(caps)}" if caps else cap_error
                return f"windows_writefile_output_report({written.value}/{len(candidate)} bytes{capnote})"
            err = ctypes.get_last_error()
            errors.append(f"WriteFile({len(candidate)} bytes) failed/wrote {written.value}: {windows_error_message(err)}")
    finally:
        kernel32.CloseHandle(handle)
    raise RuntimeError("; ".join(errors) + (f"; {caps_text(caps)}" if caps else cap_error))


def send_windows_hidd_output_report(device_path: object, report: bytes) -> str:
    """Send HID Output Report via native Windows HidD_SetOutputReport, padded."""
    if platform.system().lower() != "windows":
        raise RuntimeError("Windows HidD_SetOutputReport is only available on Windows")

    kernel32, hid_dll = windows_hid_libs()
    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    path = decode_windows_hid_path(device_path)
    caps: tuple[int, int, int] | None = None
    cap_error = ""
    try:
        caps = get_windows_hid_caps(device_path)
    except Exception as exc:
        cap_error = f"; caps query failed: {exc}"

    open_errors: list[str] = []
    access_modes = [
        (GENERIC_READ | GENERIC_WRITE, "rw"),
        (GENERIC_WRITE, "w"),
        (0, "control"),
    ]

    for access, access_name in access_modes:
        try:
            handle = windows_open_hid_handle(path, access)
        except OSError as exc:
            open_errors.append(f"CreateFileW({access_name}) failed: {exc.strerror or exc}")
            continue

        try:
            target_len = caps[1] if caps else 0
            for candidate in padded_report_variants(report, target_len):
                buf = (ctypes.c_ubyte * len(candidate)).from_buffer_copy(candidate)
                ctypes.set_last_error(0)
                ok = hid_dll.HidD_SetOutputReport(handle, ctypes.byref(buf), len(candidate))
                if ok:
                    capnote = f", {caps_text(caps)}" if caps else cap_error
                    return f"windows_hidd_set_output_report({len(candidate)} bytes, {access_name}{capnote})"
                err = ctypes.get_last_error()
                open_errors.append(f"HidD_SetOutputReport({access_name}, {len(candidate)} bytes) failed: {windows_error_message(err)}")
        finally:
            kernel32.CloseHandle(handle)

    raise RuntimeError("; ".join(open_errors) + (f"; {caps_text(caps)}" if caps else cap_error))


def send_hidapi_write_report(device_path: object, report: bytes) -> str:
    """Fallback HID output path using cython-hidapi/hid.write(), padded if possible."""
    hid = import_hid()
    caps = None
    try:
        caps = get_windows_hid_caps(device_path) if platform.system().lower() == "windows" else None
    except Exception:
        caps = None
    errors: list[str] = []
    target_len = caps[1] if caps else 0
    for candidate in padded_report_variants(report, target_len):
        dev = hid.device()
        try:
            dev.open_path(device_path)
            try:
                dev.set_nonblocking(True)
            except Exception:
                pass
            written = dev.write(candidate)
            read_ack_safely(dev)
            if written is None:
                return f"hidapi_write_output_report({len(candidate)} bytes)"
            if int(written) > 0:
                return f"hidapi_write_output_report({written}/{len(candidate)} bytes)"
            errors.append(f"write({len(candidate)} bytes) returned {written}")
        except Exception as exc:
            errors.append(f"write({len(candidate)} bytes): {exc}")
        finally:
            try:
                dev.close()
            except Exception:
                pass
    raise RuntimeError("; ".join(errors))


def send_hidapi_feature_report(device_path: object, report: bytes) -> str:
    """Send a HID Feature Report. Used for G203/G102 Prodigy and diagnostics."""
    hid = import_hid()
    dev = hid.device()
    try:
        dev.open_path(device_path)
        written = dev.send_feature_report(report)
        read_ack_safely(dev)
        if written is None:
            return "hidapi_feature_report"
        if int(written) <= 0:
            raise RuntimeError(f"feature_report returned {written}")
        return f"hidapi_feature_report({written} bytes)"
    finally:
        try:
            dev.close()
        except Exception:
            pass


def send_hid_report(product_id: int, device_path: object, report: bytes) -> str:
    """Send a G203 LED command through the transport used by that revision."""
    errors: list[str] = []

    # G203/G102 Prodigy is documented by OpenRGB as using feature reports.
    if product_id == 0xC084:
        try:
            return send_hidapi_feature_report(device_path, report)
        except Exception as exc:
            errors.append(f"hidapi/feature_report: {exc}")

    # G203/G102 LIGHTSYNC uses output reports. On Windows the exact buffer
    # length matters, so v0.2.5 tries native WriteFile with padded reports first.
    if platform.system().lower() == "windows":
        try:
            return send_windows_writefile_output_report(device_path, report)
        except Exception as exc:
            errors.append(f"windows/WriteFile: {exc}")
        try:
            return send_windows_hidd_output_report(device_path, report)
        except Exception as exc:
            errors.append(f"windows/HidD_SetOutputReport: {exc}")

    try:
        return send_hidapi_write_report(device_path, report)
    except Exception as exc:
        errors.append(f"hidapi/write: {exc}")

    # Diagnostic only: LIGHTSYNC feature reports can return success without
    # changing the LEDs, so do not try them before real output transports.
    if product_id == 0xC092:
        try:
            diagnostic = send_hidapi_feature_report(device_path, report)
            errors.append(f"hidapi/feature_report accepted diagnostically ({diagnostic}) but LIGHTSYNC LEDs did not use this path in earlier tests")
        except Exception as exc:
            errors.append(f"hidapi/feature_report diagnostic: {exc}")

    raise RuntimeError("; ".join(errors))


def apply_lighting_to_device(
    device_info: HidDeviceInfo,
    effect: str,
    color1: str,
    color2: str,
    color3: str,
    rate_ms: int,
    brightness: int,
    direction: str,
) -> list[str]:
    reports = reports_for_product(device_info.product_id, effect, color1, color2, color3, rate_ms, brightness, direction)
    methods: list[str] = []
    for report in reports:
        methods.append(send_hid_report(device_info.product_id, device_info.path, report))
    return methods


def try_apply_lighting(
    devices: Iterable[HidDeviceInfo],
    selected: HidDeviceInfo,
    effect: str,
    color1: str,
    color2: str,
    color3: str,
    rate_ms: int,
    brightness: int,
    direction: str,
    lang: str = "en",
) -> tuple[bool, str]:
    strings = load_language(lang)

    def candidate_priority(d: HidDeviceInfo) -> tuple[int, int, int, str]:
        iface = d.interface_number if d.interface_number is not None else 99
        iface_score = 0 if iface == 1 else 1
        vendor_usage = 0 if d.usage_page in (0xFF00, 0xFF43, 0xFF01) else 1
        selected_score = 0 if d == selected else 1
        return (iface_score, vendor_usage, selected_score, iface, d.short_name(strings))

    candidates = sorted(
        [d for d in devices if d.product_id == selected.product_id and d.supported],
        key=candidate_priority,
    )

    successes: list[str] = []
    errors: list[str] = []
    for candidate in candidates:
        try:
            methods = apply_lighting_to_device(candidate, effect, color1, color2, color3, rate_ms, brightness, direction)
            successes.append(f"{candidate.short_name(strings)}  via {', '.join(methods)}")
        except Exception as exc:
            errors.append(f"{candidate.short_name(strings)}\n  -> {exc}")

    if successes:
        msg = strings["reports_sent"].format(successes="\n".join("  - " + x for x in successes))
        if errors:
            msg += strings["not_accepted"].format(errors="\n\n".join(errors))
        return True, msg
    return False, strings["no_interface_accepted"].format(errors="\n\n".join(errors))




def _openrgb_exe_candidates_from_path(path_value: str | Path | None) -> list[Path]:
    candidates: list[Path] = []
    if not path_value:
        return candidates
    try:
        p = Path(path_value).expanduser()
    except Exception:
        return candidates
    candidates.append(p)
    # Users sometimes choose the portable OpenRGB folder instead of the exe.
    # Treat directories as search roots and also cover versioned archive folders.
    try:
        if p.is_dir():
            candidates.append(p / "OpenRGB.exe")
            candidates.extend(x for x in p.rglob("*.exe") if x.name.lower() == "openrgb.exe")
    except Exception:
        pass
    return candidates


def iter_openrgb_candidates(configured_path: str | None = None) -> list[Path]:
    """Return likely OpenRGB.exe locations, including the bundled portable fallback."""
    app_dir = Path(__file__).resolve().parent
    roots = [app_dir, Path.cwd()]
    candidates: list[Path] = []

    candidates.extend(_openrgb_exe_candidates_from_path(configured_path))

    env_path = os.environ.get("LOGILIGHTLITE_OPENRGB_EXE")
    candidates.extend(_openrgb_exe_candidates_from_path(env_path))

    if OPENRGB_PATH_FILE.exists():
        try:
            text = OPENRGB_PATH_FILE.read_text(encoding="utf-8").strip().strip('"')
            candidates.extend(_openrgb_exe_candidates_from_path(text))
        except Exception:
            pass

    for root in roots:
        candidates.append(root / "OpenRGB.exe")
        candidates.append(root / "tools" / "OpenRGB" / "OpenRGB.exe")
        candidates.append(root / "tools" / "OpenRGB" / "openrgb.exe")
        # Portable archives may extract into versioned subfolders. Search both
        # the exact fallback folder and the broader tools folder.
        for search_root in (root / "tools" / "OpenRGB", root / "tools"):
            try:
                if search_root.exists():
                    candidates.extend(x for x in search_root.rglob("*.exe") if x.name.lower() == "openrgb.exe")
            except Exception:
                pass

    for env_key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        root_s = os.environ.get(env_key)
        if root_s:
            root = Path(root_s)
            candidates.append(root / "OpenRGB" / "OpenRGB.exe")
            candidates.append(root / "OpenRGB.exe")

    for name in ("OpenRGB.exe", "OpenRGB"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))

    # De-duplicate while preserving order. Use casefolded strings so Windows-style
    # paths are not displayed repeatedly.
    unique: list[Path] = []
    seen: set[str] = set()
    for c in candidates:
        try:
            key = str(c).casefold()
        except Exception:
            continue
        if key not in seen:
            seen.add(key)
            unique.append(c)
    return unique


def find_openrgb_executable(configured_path: str | None = None) -> Optional[Path]:
    """Find OpenRGB.exe without requiring it to run in the background."""
    for candidate in iter_openrgb_candidates(configured_path):
        try:
            if candidate and candidate.is_file():
                return candidate.resolve()
        except Exception:
            pass
    return None


def describe_openrgb_search(configured_path: str | None = None, max_lines: int = 30) -> str:
    candidates = iter_openrgb_candidates(configured_path)
    lines = []
    for c in candidates[:max_lines]:
        try:
            state = "exists" if c.is_file() else "missing"
        except Exception:
            state = "unknown"
        lines.append(f"  - {c} [{state}]")
    if len(candidates) > max_lines:
        lines.append(f"  ... {len(candidates) - max_lines} more candidate(s) omitted")
    return "\n".join(lines) if lines else "  - no candidates generated"


def openrgb_speed_percent(rate_ms: int) -> int:
    # OpenRGB uses 0..100; user profile uses milliseconds. Low ms means fast.
    rate_ms = clamp_int(rate_ms, 1000, 60000)
    return int(round(100 - ((rate_ms - 1000) / 59000) * 90))


def _rgb_tuple(color: str) -> tuple[int, int, int]:
    c = normalize_hex_color(color).lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def apply_brightness_to_color(color: str, brightness: int) -> str:
    r, g, b = _rgb_tuple(color)
    factor = clamp_int(brightness, 1, 100) / 100.0
    return "#{:02X}{:02X}{:02X}".format(int(round(r * factor)), int(round(g * factor)), int(round(b * factor)))


def openrgb_colors_for_effect(
    effect: str,
    color1: str,
    color2: str,
    color3: str,
    brightness: int = 100,
    colors: list[str] | None = None,
) -> str:
    # OpenRGB's CLI expects hex colors without '#'. Multiple LED colors are comma-separated.
    source = list(colors or [color1, color2, color3])
    if not source:
        source = [color1]
    count = color_count_for_effect(effect)
    while len(source) < count:
        source.append(source[-1])
    adjusted = [apply_brightness_to_color(c, brightness).lstrip("#") for c in source[:count]]
    return ",".join(adjusted)

def run_openrgb_command(openrgb_path: Path, extra_args: list[str], timeout: int = 30) -> tuple[int, str]:
    cmd = [str(openrgb_path), *extra_args]
    kwargs = {}
    if os.name == "nt":
        # Prevent OpenRGB CLI helper output from flooding the parent console as far
        # as Windows allows. Some OpenRGB builds still attach warnings to the parent
        # console, but CREATE_NO_WINDOW reduces the noise in normal cases.
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        kwargs["startupinfo"] = startupinfo
    result = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=timeout,
        **kwargs,
    )
    combined = (result.stdout or "")
    if result.stderr:
        combined += ("\n" if combined else "") + result.stderr
    command_line = " ".join('"' + x + '"' if " " in x else x for x in cmd)
    return result.returncode, f"$ {command_line}\n{combined.strip()}".strip()


def parse_openrgb_device_selectors(list_output: str) -> list[str]:
    """Return likely selectors for the Logitech G203/G102 from OpenRGB --list-devices output."""
    selectors: list[str] = []
    for raw in list_output.splitlines():
        line = raw.strip()
        if not line:
            continue
        # Common OpenRGB CLI format: "0: Device Name".
        m = re.match(r"^(\d+)\s*[:.)-]\s*(.+)$", line)
        if m:
            idx, name = m.group(1), m.group(2).strip()
            hay = name.lower()
            if any(token in hay for token in ("g203", "g102", "lightsync", "logitech")):
                selectors.append(idx)
                selectors.append(name)
                continue
        hay = line.lower()
        if any(token in hay for token in ("g203", "g102", "lightsync")):
            selectors.append(line)
    # Deterministic fallbacks. Avoid the Windows HID product string
    # "G203 LIGHTSYNC Gaming Mouse" because OpenRGB does not usually know it
    # as a valid CLI device selector. The numeric selector is preferred once
    # --list-devices has shown the Logitech mouse.
    selectors.extend([
        "0",
        "Logitech G203 Lightsync",
        "G203 LIGHTSYNC",
        "G203",
        "G102 LIGHTSYNC",
        "G102",
        "Logitech G203",
    ])
    seen: set[str] = set()
    result: list[str] = []
    for item in selectors:
        item = str(item).strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            result.append(item)
    return result


def get_openrgb_device_selectors(openrgb_path: Path) -> tuple[list[str], str]:
    """Return OpenRGB selectors for the G203/G102, preferring a cached numeric selector.

    OpenRGB on Windows may print PawnIO/SMBus warnings and still list HID mice. Some
    builds also return a non-zero process exit code even though the wanted mouse is
    present in the output. For this app the device list content is more important than
    the exit code.
    """
    try:
        key = str(openrgb_path.resolve()).casefold()
    except Exception:
        key = str(openrgb_path).casefold()
    cached = OPENRGB_SELECTOR_CACHE.get(key)
    if cached:
        return cached[:], "Using cached OpenRGB selector(s): " + ", ".join(cached)
    try:
        code, out = run_openrgb_command(openrgb_path, ["--list-devices"], timeout=30)
        selectors = parse_openrgb_device_selectors(out)
        if selectors:
            OPENRGB_SELECTOR_CACHE[key] = selectors[:]
        return selectors, out
    except Exception as exc:
        fallback = parse_openrgb_device_selectors("")
        return fallback, f"OpenRGB device listing failed: {exc}"


def openrgb_attempt_arguments(selectors: list[str], effect: str, colors: str) -> list[list[str]]:
    attempts: list[list[str]] = []
    # Prefer the real OpenRGB selector returned by --list-devices, especially the
    # numeric index "0" shown for "Logitech G203 Lightsync". This avoids many
    # noisy failed commands against the Windows HID product name.
    mode_by_effect = {
        "solid": ["Direct", "Static"],
        "triple": ["Direct", "Static"],
        "breathe": ["Breathing", "Direct"],
        "cycle": ["Cycle", "Direct"],
        "wave": ["Wave", "Direct"],
        "blend": ["Colormixing", "Direct"],
    }
    mode_names = mode_by_effect.get(effect, ["Direct", "Static"])
    color_parts = [p for p in colors.split(",") if p]
    color_variants = [colors]
    # G203 LIGHTSYNC has three physical LEDs; try multi-color lists first,
    # then gracefully reduce to a single direct color if needed.
    if len(color_parts) > 3:
        color_variants.append(",".join(color_parts[:3]))
    if len(color_parts) > 1:
        color_variants.append(color_parts[0])
    seen_colors: set[str] = set()
    color_variants = [c for c in color_variants if c and not (c.lower() in seen_colors or seen_colors.add(c.lower()))]
    for selector in selectors:
        for color_variant in color_variants:
            for mode in mode_names:
                attempts.append(["--device", selector, "--mode", mode, "--color", color_variant])
            # Last resort: keep OpenRGB's current mode and only update color(s).
            attempts.append(["--device", selector, "--color", color_variant])
    return attempts


def try_apply_lighting_via_openrgb(
    effect: str,
    color1: str,
    color2: str,
    color3: str,
    rate_ms: int,
    brightness: int,
    direction: str,
    openrgb_path: str | None = None,
    lang: str = "en",
    colors: list[str] | None = None,
) -> tuple[bool, str]:
    strings = load_language(lang)
    exe = find_openrgb_executable(openrgb_path)
    if not exe:
        return False, strings["openrgb_not_found"]

    openrgb_colors = openrgb_colors_for_effect(effect, color1, color2, color3, brightness, colors=colors)
    visible_color = ",".join("#" + part for part in openrgb_colors.split(",") if part)
    selectors, list_output = get_openrgb_device_selectors(exe)
    attempts = openrgb_attempt_arguments(selectors, effect, openrgb_colors)

    approximation_note = ""
    if effect != "solid":
        approximation_note = strings.get(
            "openrgb_effect_approximated",
            "OpenRGB fallback approximates this effect as a direct/static color.",
        ).format(effect=effect, color=visible_color)

    failures: list[str] = []
    for args in attempts:
        try:
            code, out = run_openrgb_command(exe, args)
            if code == 0:
                selector = args[1] if len(args) > 1 else "G203"
                mode = args[3] if "--mode" in args else "current/default"
                applied_arg = args[args.index("--color") + 1] if "--color" in args else openrgb_colors
                applied_visible = ",".join("#" + part for part in applied_arg.split(",") if part)
                detail = strings.get(
                    "openrgb_apply_success_compact",
                    "OpenRGB applied direct color {color} using selector '{selector}' and mode '{mode}'.",
                ).format(color=applied_visible, selector=selector, mode=mode)
                try:
                    cache_key = str(exe.resolve()).casefold()
                    OPENRGB_SELECTOR_CACHE[cache_key] = [selector]
                except Exception:
                    pass
                if approximation_note:
                    detail += "\n" + approximation_note
                return True, detail
            if len(failures) < 8:
                failures.append(out)
        except Exception as exc:
            if len(failures) < 8:
                failures.append(f"OpenRGB command failed: {exc}")

    details = []
    details.append(strings.get("openrgb_direct_note", ""))
    if list_output:
        details.append("--- OpenRGB --list-devices ---\n" + list_output)
    if failures:
        details.append("--- First failed OpenRGB command attempts ---\n" + "\n\n".join(failures[:8]))
    return False, strings["openrgb_apply_failed"].format(details="\n\n".join(x for x in details if x))


def list_openrgb_devices(openrgb_path: str | None = None, lang: str = "en") -> tuple[bool, str]:
    strings = load_language(lang)
    exe = find_openrgb_executable(openrgb_path)
    if not exe:
        return False, strings["openrgb_not_found"]
    try:
        code, out = run_openrgb_command(exe, ["--list-devices"], timeout=30)
        return code == 0, out
    except Exception as exc:
        return False, str(exc)

def find_first_supported_device() -> tuple[list[HidDeviceInfo], Optional[HidDeviceInfo]]:
    devices = scan_logitech_devices()
    selected = next((d for d in devices if d.supported), None)
    return devices, selected


def running_logitech_processes() -> list[str]:
    if platform.system().lower() != "windows":
        return []
    try:
        result = subprocess.run(
            ["tasklist"], capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=5
        )
        out = result.stdout.lower()
        return sorted(name for name in GHUB_PROCESS_NAMES if name.lower() in out)
    except Exception:
        return []


def stop_logitech_processes() -> list[str]:
    stopped: list[str] = []
    if platform.system().lower() != "windows":
        return stopped
    for name in running_logitech_processes():
        try:
            result = subprocess.run(
                ["taskkill", "/F", "/IM", name],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=8,
            )
            if result.returncode == 0:
                stopped.append(name)
        except Exception:
            pass
    return stopped


class LogiLightLiteApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.config_data = load_config()
        self.lang = tk.StringVar(value=self.config_data.get("language", "en") if self.config_data.get("language", "en") in LANGUAGE_NAMES else "en")
        self.strings = load_language(self.lang.get())
        self.title(f"{APP_NAME} {APP_VERSION}")
        self.geometry("980x690")
        self.minsize(880, 600)
        self.devices: list[HidDeviceInfo] = []
        stored_colors = self.config_data.get("colors")
        if not isinstance(stored_colors, list):
            stored_colors = [self.config_data.get(f"color{i}", DEFAULT_COLORS[i - 1]) for i in range(1, MAX_COLORS + 1)]
        stored_colors = [str(c) for c in stored_colors[:MAX_COLORS]]
        while len(stored_colors) < MAX_COLORS:
            stored_colors.append(DEFAULT_COLORS[len(stored_colors)])
        self.color_vars = [tk.StringVar(value=stored_colors[i]) for i in range(MAX_COLORS)]
        self.color1, self.color2, self.color3 = self.color_vars[0], self.color_vars[1], self.color_vars[2]
        self.effect = tk.StringVar(value=self.config_data.get("effect", "triple"))
        self.direction = tk.StringVar(value=self.config_data.get("direction", "right"))
        self.rate_ms = tk.IntVar(value=int(self.config_data.get("rate_ms", 10000)))
        self.brightness = tk.IntVar(value=int(self.config_data.get("brightness", 100)))
        self.set_and_exit = tk.BooleanVar(value=bool(self.config_data.get("set_and_exit", False)))
        self.warn_ghub = tk.BooleanVar(value=bool(self.config_data.get("warn_ghub", True)))
        self.openrgb_path = tk.StringVar(value=self.config_data.get("openrgb_path", ""))
        self.openrgb_fallback = tk.BooleanVar(value=bool(self.config_data.get("openrgb_fallback", True)))
        self.prefer_openrgb = tk.BooleanVar(value=bool(self.config_data.get("prefer_openrgb", True)))
        self.advanced_view = tk.BooleanVar(value=bool(self.config_data.get("advanced_view", False)))
        self.selected_index = tk.IntVar(value=0)
        self.preset = tk.StringVar(value="")
        self._building = False
        self._applying_preset = False
        self._build_ui()
        self.after(100, self._autofill_openrgb_path)
        self.after(150, self.refresh_devices)

    def tr(self, key: str, **kwargs) -> str:
        value = self.strings.get(key, DEFAULT_I18N["en"].get(key, key))
        if not isinstance(value, str):
            value = str(value)
        return value.format(**kwargs) if kwargs else value

    def effect_label(self, effect: str) -> str:
        labels = {
            "en": EFFECT_LABELS_EN,
            "de": {
                "solid": "Einzelfarbe / Single color",
                "breathe": "Atmen / Breathe",
                "cycle": "Farbzyklus / Cycle",
                "triple": "LIGHTSYNC Tripple / 3 Zonen",
                "wave": "LIGHTSYNC Welle / Wave",
                "blend": "LIGHTSYNC Blend",
            },
            "fr": {
                "solid": "Couleur unique / Single color",
                "breathe": "Respiration / Breathe",
                "cycle": "Cycle de couleurs / Cycle",
                "triple": "LIGHTSYNC Tripple / 3 zones",
                "wave": "LIGHTSYNC Vague / Wave",
                "blend": "LIGHTSYNC Fusion / Blend",
            },
        }
        return labels.get(self.lang.get(), EFFECT_LABELS_EN).get(effect, effect)

    def preset_label(self, preset: Preset) -> str:
        external_labels = self.strings.get("_preset_labels")
        if isinstance(external_labels, dict):
            return str(external_labels.get(preset.key, PRESET_KEYS["en"].get(preset.key, preset.key)))
        labels = PRESET_KEYS.get(self.lang.get(), PRESET_KEYS["en"])
        return labels.get(preset.key, PRESET_KEYS["en"].get(preset.key, preset.key))

    def _build_ui(self) -> None:
        self._building = True
        for child in self.winfo_children():
            child.destroy()

        pad = {"padx": 10, "pady": 6}

        top = ttk.Frame(self)
        top.pack(fill="x", **pad)
        ttk.Label(top, text=self.tr("app_header"), font=("Segoe UI", 13, "bold")).pack(side="left", anchor="w")
        ttk.Label(top, text=self.tr("language")).pack(side="right", padx=(8, 4))
        self.language_combo = ttk.Combobox(top, state="readonly", width=14, values=list(LANGUAGE_NAMES.values()))
        self.language_combo.pack(side="right")
        self.language_combo.set(LANGUAGE_NAMES[self.lang.get()])
        self.language_combo.bind("<<ComboboxSelected>>", self._on_language_selected)

        device_frame = ttk.Frame(self)
        device_frame.pack(fill="x", **pad)

        ttk.Label(device_frame, text=self.tr("device")).grid(row=0, column=0, sticky="w")
        self.device_combo = ttk.Combobox(device_frame, state="readonly", width=112)
        self.device_combo.grid(row=0, column=1, sticky="ew", padx=(8, 8))
        self.device_combo.bind("<<ComboboxSelected>>", self._on_device_selected)
        ttk.Button(device_frame, text=self.tr("refresh"), command=self.refresh_devices).grid(row=0, column=2, sticky="e")
        device_frame.columnconfigure(1, weight=1)

        main = ttk.LabelFrame(self, text=self.tr("lighting_profile"))
        main.pack(fill="x", padx=10, pady=6)

        ttk.Label(main, text=self.tr("preset")).grid(row=0, column=0, sticky="w", padx=10, pady=8)
        self.preset_combo = ttk.Combobox(main, state="readonly", width=32)
        self.preset_combo.grid(row=0, column=1, sticky="w", padx=(0, 10), pady=8)
        self.preset_combo.bind("<<ComboboxSelected>>", self._on_preset_combo)

        ttk.Label(main, text=self.tr("effect")).grid(row=1, column=0, sticky="w", padx=10, pady=8)
        self.effect_combo = ttk.Combobox(main, state="readonly", width=32)
        self.effect_combo.grid(row=1, column=1, sticky="w", padx=(0, 10), pady=8)
        self.effect_combo.bind("<<ComboboxSelected>>", self._on_effect_combo)

        ttk.Label(main, text=self.tr("speed")).grid(row=0, column=2, sticky="w", padx=(10, 4), pady=8)
        self.rate_scale = ttk.Scale(main, from_=1000, to=60000, orient="horizontal", command=self._rate_from_scale)
        self.rate_scale.grid(row=0, column=3, sticky="ew", padx=(0, 6), pady=8)
        self.rate_label = ttk.Label(main, width=10)
        self.rate_label.grid(row=0, column=4, sticky="w", padx=(0, 10), pady=8)

        ttk.Label(main, text=self.tr("brightness")).grid(row=1, column=2, sticky="w", padx=(10, 4), pady=8)
        self.brightness_scale = ttk.Scale(main, from_=1, to=100, orient="horizontal", command=self._brightness_from_scale)
        self.brightness_scale.grid(row=1, column=3, sticky="ew", padx=(0, 6), pady=8)
        self.brightness_label = ttk.Label(main, width=10)
        self.brightness_label.grid(row=1, column=4, sticky="w", padx=(0, 10), pady=8)
        main.columnconfigure(3, weight=1)

        self.color_frame = ttk.Frame(main)
        self.color_frame.grid(row=2, column=0, columnspan=2, sticky="w", padx=10, pady=8)
        self.color_rows = []
        self.previews = []
        for i, var in enumerate(self.color_vars, start=1):
            self._make_color_picker(self.color_frame, self.color_label(i), var, i - 1, i)

        self.direction_frame = ttk.Frame(main)
        self.direction_frame.grid(row=3, column=0, columnspan=5, sticky="w", padx=10, pady=(0, 8))
        ttk.Label(self.direction_frame, text=self.tr("direction")).pack(side="left")
        ttk.Radiobutton(self.direction_frame, text=self.tr("right"), variable=self.direction, value="right").pack(side="left", padx=(10, 6))
        ttk.Radiobutton(self.direction_frame, text=self.tr("left"), variable=self.direction, value="left").pack(side="left", padx=6)

        actions = ttk.Frame(self)
        actions.pack(fill="x", padx=10, pady=6)
        ttk.Button(actions, text=self.tr("apply"), command=self.apply_clicked).pack(side="left")
        ttk.Button(actions, text=self.tr("save_profile"), command=self.save_current_config).pack(side="left", padx=(8, 0))
        ttk.Checkbutton(actions, text=self.tr("set_and_exit"), variable=self.set_and_exit).pack(side="left", padx=(16, 8))
        ttk.Checkbutton(actions, text=self.tr("warn_ghub"), variable=self.warn_ghub).pack(side="left", padx=(8, 8))
        ttk.Button(actions, text=self.tr("stop_ghub"), command=self.stop_logitech_clicked).pack(side="left", padx=(8, 0))
        self.advanced_button = ttk.Button(actions, text=self.tr("hide_advanced") if self.advanced_view.get() else self.tr("show_advanced"), command=self.toggle_advanced_view)
        self.advanced_button.pack(side="right", padx=(8, 0))

        self.openrgb_frame = ttk.LabelFrame(self, text=self.tr("openrgb_bridge"))
        openrgb = self.openrgb_frame
        openrgb.pack(fill="x", padx=10, pady=4)
        ttk.Checkbutton(openrgb, text=self.tr("openrgb_fallback"), variable=self.openrgb_fallback).grid(row=0, column=0, sticky="w", padx=8, pady=5)
        ttk.Checkbutton(openrgb, text=self.tr("prefer_openrgb"), variable=self.prefer_openrgb).grid(row=0, column=1, sticky="w", padx=8, pady=5)
        ttk.Label(openrgb, text=self.tr("openrgb_exe")).grid(row=1, column=0, sticky="w", padx=8, pady=5)
        ttk.Entry(openrgb, textvariable=self.openrgb_path).grid(row=1, column=1, columnspan=2, sticky="ew", padx=8, pady=5)
        ttk.Button(openrgb, text=self.tr("browse"), command=self.browse_openrgb_clicked).grid(row=1, column=3, sticky="e", padx=4, pady=5)
        ttk.Button(openrgb, text=self.tr("detect"), command=self.detect_openrgb_clicked).grid(row=1, column=4, sticky="e", padx=4, pady=5)
        ttk.Button(openrgb, text=self.tr("list_openrgb"), command=self.list_openrgb_clicked).grid(row=1, column=5, sticky="e", padx=4, pady=5)
        ttk.Button(openrgb, text=self.tr("apply_openrgb"), command=self.apply_openrgb_clicked).grid(row=1, column=6, sticky="e", padx=4, pady=5)
        ttk.Button(openrgb, text=self.tr("install_openrgb"), command=self.install_openrgb_clicked).grid(row=2, column=1, columnspan=2, sticky="w", padx=8, pady=5)
        openrgb.columnconfigure(2, weight=1)

        self.info_label = ttk.Label(self, text=self.tr("info"), wraplength=940)
        self.info_label.pack(anchor="w", **pad)

        self.log = tk.Text(self, height=16, wrap="word")
        self.log.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        self.log.configure(state="disabled")

        self.status = ttk.Label(self, text=self.tr("ready"))
        self.status.pack(fill="x", padx=10, pady=(0, 8))

        for var in self.color_vars:
            var.trace_add("write", lambda *_: self.update_previews())
        self.effect.trace_add("write", lambda *_: self.update_effect_visibility())
        self.rate_scale.set(self.rate_ms.get())
        self.brightness_scale.set(self.brightness.get())
        self.update_preset_values()
        self.update_effect_combo_values([])
        self.update_previews()
        self.update_rate_label()
        self.update_brightness_label()
        self.update_effect_visibility()
        self._sync_advanced_visibility()
        self._building = False

        if self.devices:
            self._refresh_device_combo_only()

    def toggle_advanced_view(self) -> None:
        self.advanced_view.set(not self.advanced_view.get())
        self.config_data["advanced_view"] = self.advanced_view.get()
        save_config(self.config_data)
        self._sync_advanced_visibility()

    def _sync_advanced_visibility(self) -> None:
        show = self.advanced_view.get()
        anchor = self.status if hasattr(self, "status") else None
        if hasattr(self, "openrgb_frame"):
            if show:
                kwargs = {"fill": "x", "padx": 10, "pady": 4}
                if anchor is not None:
                    kwargs["before"] = anchor
                self.openrgb_frame.pack(**kwargs)
            else:
                self.openrgb_frame.pack_forget()
        if hasattr(self, "info_label"):
            if show:
                kwargs = {"anchor": "w", "padx": 10, "pady": 6}
                if anchor is not None:
                    kwargs["before"] = anchor
                self.info_label.pack(**kwargs)
            else:
                self.info_label.pack_forget()
        if hasattr(self, "log"):
            if show:
                kwargs = {"fill": "both", "expand": True, "padx": 10, "pady": (4, 10)}
                if anchor is not None:
                    kwargs["before"] = anchor
                self.log.pack(**kwargs)
            else:
                self.log.pack_forget()
        if hasattr(self, "advanced_button"):
            self.advanced_button.configure(text=self.tr("hide_advanced") if show else self.tr("show_advanced"))

    def color_label(self, index: int) -> str:
        return self.strings.get(f"color{index}", f"Color {index}:")

    def _make_color_picker(self, parent: ttk.Frame, label: str, variable: tk.StringVar, row: int, preview_num: int) -> None:
        lbl = ttk.Label(parent, text=label)
        lbl.grid(row=row, column=0, sticky="w", pady=3)
        entry = ttk.Entry(parent, textvariable=variable, width=12)
        entry.grid(row=row, column=1, padx=(8, 6), pady=3)
        canvas = tk.Canvas(parent, width=44, height=22, highlightthickness=1, highlightbackground="#777")
        canvas.grid(row=row, column=2, padx=(0, 6), pady=3)
        button = ttk.Button(parent, text=self.tr("choose"), command=lambda v=variable: self.choose_color(v))
        button.grid(row=row, column=3, padx=(0, 12), pady=3)
        self.previews.append(canvas)
        self.color_rows.append((lbl, entry, canvas, button))

    def _on_language_selected(self, _event=None) -> None:
        selected_name = self.language_combo.get()
        lang = next((code for code, name in LANGUAGE_NAMES.items() if name == selected_name), "en")
        if lang == self.lang.get():
            return
        self.lang.set(lang)
        self.strings = load_language(lang)
        self.config_data["language"] = lang
        save_config(self.config_data)
        self._build_ui()
        self.log_line(f"Language set to {LANGUAGE_NAMES[lang]}.")

    def _rate_from_scale(self, value: str) -> None:
        self.rate_ms.set(int(float(value)))
        self.update_rate_label()
        if not self._building and not getattr(self, "_applying_preset", False):
            self.preset.set("")
            self.update_preset_values()

    def _brightness_from_scale(self, value: str) -> None:
        self.brightness.set(int(float(value)))
        self.update_brightness_label()
        if not self._building and not getattr(self, "_applying_preset", False):
            self.preset.set("")
            self.update_preset_values()

    def update_rate_label(self) -> None:
        self.rate_label.configure(text=f"{self.rate_ms.get()} ms")

    def update_brightness_label(self) -> None:
        self.brightness_label.configure(text=f"{self.brightness.get()} %")

    def log_line(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def set_status(self, text: str) -> None:
        self.status.configure(text=text)
        self.log_line(text)

    def _fill_preview(self, canvas: tk.Canvas, color: str) -> None:
        c = color.strip()
        if not c.startswith("#"):
            c = "#" + c
        try:
            normalize_hex_color(c)
            fill = c
        except Exception:
            fill = "#808080"
        canvas.delete("all")
        canvas.create_rectangle(0, 0, 44, 22, fill=fill, outline="")

    def update_previews(self) -> None:
        for canvas, var in zip(getattr(self, "previews", []), self.color_vars):
            self._fill_preview(canvas, var.get())

    def choose_color(self, variable: tk.StringVar) -> None:
        current = variable.get().strip()
        if not current.startswith("#"):
            current = "#" + current
        _, hex_color = colorchooser.askcolor(color=current, title=self.tr("color_dialog"))
        if hex_color:
            variable.set(hex_color.upper())
            self.preset.set("")
            self.update_preset_values()

    def _on_device_selected(self, _event=None) -> None:
        self.selected_index.set(self.device_combo.current())
        self.update_effect_combo_values(self.available_effects_for_selected())
        self.update_preset_values()

    def _on_effect_combo(self, _event=None) -> None:
        label = self.effect_combo.get()
        for key in EFFECT_LABELS_EN:
            if self.effect_label(key) == label:
                self.effect.set(key)
                self.preset.set("")
                self.update_preset_values()
                break

    def available_effects_for_selected(self) -> list[str]:
        idx = self.device_combo.current() if hasattr(self, "device_combo") else -1
        if idx >= 0 and idx < len(self.devices):
            return EFFECTS_BY_PRODUCT.get(self.devices[idx].product_id, ["solid"])
        return ["solid", "breathe", "cycle", "triple", "wave", "blend"]

    def update_effect_combo_values(self, effects: list[str]) -> None:
        if not effects:
            effects = ["solid", "breathe", "cycle", "triple", "wave", "blend"]
        values = [self.effect_label(e) for e in effects]
        self.effect_combo.configure(values=values)
        current = self.effect.get()
        if current not in effects:
            current = effects[0]
            self.effect.set(current)
        self.effect_combo.set(self.effect_label(current))
        self.update_effect_visibility()

    def update_preset_values(self) -> None:
        allowed = set(self.available_effects_for_selected())
        labels = [self.tr("manual_preset")]
        label_to_key: dict[str, str] = {}
        for preset in PRESETS:
            label = self.preset_label(preset)
            display = label if preset.effect in allowed else f"{label} ({self.effect_label(preset.effect)})"
            labels.append(display)
            label_to_key[display] = preset.key
        self._preset_label_to_key = label_to_key
        self.preset_combo.configure(values=labels)
        current_key = self.preset.get()
        if current_key:
            current_preset = next((p for p in PRESETS if p.key == current_key), None)
            if current_preset:
                wanted_label = self.preset_label(current_preset)
                if current_preset.effect not in allowed:
                    wanted_label = f"{wanted_label} ({self.effect_label(current_preset.effect)})"
                self.preset_combo.set(wanted_label)
                return
        self.preset_combo.set(self.tr("manual_preset"))

    def _on_preset_combo(self, _event=None) -> None:
        label = self.preset_combo.get()
        key = getattr(self, "_preset_label_to_key", {}).get(label, "")
        if not key:
            self.preset.set("")
            return
        preset = next((p for p in PRESETS if p.key == key), None)
        if preset is None:
            return
        allowed = self.available_effects_for_selected()
        if preset.effect not in allowed:
            messagebox.showwarning(APP_NAME, self.tr("preset_not_supported", effect=self.effect_label(preset.effect)))
            self.preset.set("")
            self.update_preset_values()
            return
        self._applying_preset = True
        try:
            self.preset.set(preset.key)
            self.effect.set(preset.effect)
            preset_colors = preset.color_list()
            for i, var in enumerate(self.color_vars):
                var.set(preset_colors[i] if i < len(preset_colors) else DEFAULT_COLORS[i])
            self.rate_ms.set(preset.rate_ms)
            self.brightness.set(preset.brightness)
            self.direction.set(preset.direction)
            self.rate_scale.set(preset.rate_ms)
            self.brightness_scale.set(preset.brightness)
            self.update_effect_combo_values(allowed)
            self.update_rate_label()
            self.update_brightness_label()
            self.update_previews()
            self.update_effect_visibility()
            self.update_preset_values()
        finally:
            self._applying_preset = False
        self.set_status(self.tr("preset_applied", preset=self.preset_label(preset)))

    def update_effect_visibility(self) -> None:
        effect = self.effect.get()
        rate_enabled = effect in {"breathe", "cycle", "wave", "blend"}
        brightness_enabled = effect in {"breathe", "cycle", "wave", "blend", "solid", "triple"}
        try:
            self.rate_scale.state(["!disabled"] if rate_enabled else ["disabled"])
            self.brightness_scale.state(["!disabled"] if brightness_enabled else ["disabled"])
        except Exception:
            pass
        if hasattr(self, "color_rows"):
            wanted = color_count_for_effect(effect)
            for i, widgets in enumerate(self.color_rows):
                action = "grid" if i < wanted else "grid_remove"
                for widget in widgets:
                    getattr(widget, action)()
        if hasattr(self, "direction_frame"):
            if effect == "wave":
                self.direction_frame.grid()
            else:
                self.direction_frame.grid_remove()

    def _refresh_device_combo_only(self) -> None:
        values = [d.short_name(self.strings) for d in self.devices]
        self.device_combo.configure(values=values)
        if values:
            idx = max(0, min(self.selected_index.get(), len(values) - 1))
            self.device_combo.current(idx)
        else:
            self.device_combo.set("")

    def refresh_devices(self) -> None:
        try:
            self.devices = scan_logitech_devices()
        except Exception as exc:
            self.devices = []
            messagebox.showerror(APP_NAME, str(exc))
            self.set_status(str(exc))
            return

        values = [d.short_name(self.strings) for d in self.devices]
        self.device_combo.configure(values=values)
        if values:
            idx = next((i for i, d in enumerate(self.devices) if d.supported), 0)
            self.device_combo.current(idx)
            self.selected_index.set(idx)
        else:
            self.device_combo.set("")

        self.update_effect_combo_values(self.available_effects_for_selected())
        self.update_preset_values()

        self.log_line(self.tr("scan_header"))
        if not self.devices:
            self.log_line(self.tr("scan_none"))
        for d in self.devices:
            self.log_line(d.short_name(self.strings))
        self.set_status(self.tr("scan_done", count=len(self.devices)))

    def save_current_config(self) -> None:
        try:
            self._validate_current_profile()
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        self._write_current_config()
        self.set_status(self.tr("profile_saved"))

    def _active_colors(self, effect: str | None = None) -> list[str]:
        effect = effect or self.effect.get()
        count = color_count_for_effect(effect)
        colors = [normalize_hex_color(v.get()) for v in self.color_vars[:count]]
        while len(colors) < 3:
            colors.append(colors[-1] if colors else "#000000")
        return colors

    def _validate_current_profile(self) -> tuple[str, str, str, str, int, int, str]:
        effect = self.effect.get()
        colors = self._active_colors(effect)
        rate_ms = clamp_int(self.rate_ms.get(), 1000, 60000)
        brightness = clamp_int(self.brightness.get(), 1, 100)
        direction = self.direction.get() if self.direction.get() in {"left", "right"} else "right"
        self._last_validated_colors = colors
        return effect, colors[0], colors[1], colors[2], rate_ms, brightness, direction

    def _write_current_config(self) -> None:
        effect, color1, color2, color3, rate_ms, brightness, direction = self._validate_current_profile()
        colors = list(getattr(self, "_last_validated_colors", [color1, color2, color3]))
        stored_colors = [normalize_hex_color(v.get()) for v in self.color_vars]
        self.config_data.update(
            {
                "language": self.lang.get(),
                "preset": self.preset.get(),
                "effect": effect,
                "colors": stored_colors,
                "color1": stored_colors[0],
                "color2": stored_colors[1],
                "color3": stored_colors[2],
                "color4": stored_colors[3],
                "color5": stored_colors[4],
                "color6": stored_colors[5],
                "color7": stored_colors[6],
                "rate_ms": rate_ms,
                "brightness": brightness,
                "direction": direction,
                "set_and_exit": self.set_and_exit.get(),
                "warn_ghub": self.warn_ghub.get(),
                "openrgb_path": self.openrgb_path.get().strip(),
                "openrgb_fallback": self.openrgb_fallback.get(),
                "prefer_openrgb": self.prefer_openrgb.get(),
                "advanced_view": self.advanced_view.get(),
            }
        )
        save_config(self.config_data)

    def _autofill_openrgb_path(self) -> None:
        if self.openrgb_path.get().strip():
            return
        found = find_openrgb_executable(None)
        if found:
            self.openrgb_path.set(str(found))
            self.config_data["openrgb_path"] = str(found)
            save_config(self.config_data)
            self.log_line(self.tr("openrgb_found", path=str(found)))

    def install_openrgb_clicked(self) -> None:
        script = Path(__file__).resolve().parent / "install_openrgb_fallback.bat"
        if not script.exists():
            messagebox.showerror(APP_NAME, self.tr("openrgb_install_missing"))
            return
        self.set_status(self.tr("openrgb_install_started"))
        threading.Thread(target=self._install_openrgb_worker, args=(script,), daemon=True).start()

    def _install_openrgb_worker(self, script: Path) -> None:
        try:
            result = subprocess.run(
                ["cmd", "/c", str(script), "--no-pause"],
                cwd=str(script.parent),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=180,
            )
            output = (result.stdout or "") + (result.stderr or "")
            self.after(0, lambda: self.log_line("--- OpenRGB fallback installer output ---"))
            if output.strip():
                for line in output.splitlines():
                    self.after(0, lambda line=line: self.log_line(line))
            found = find_openrgb_executable(self.openrgb_path.get().strip())
            if found:
                def ok_update() -> None:
                    self.openrgb_path.set(str(found))
                    self._write_current_config()
                    self.set_status(self.tr("openrgb_found", path=str(found)))
                    self.log_line(self.tr("openrgb_found", path=str(found)))
                self.after(0, ok_update)
            else:
                def fail_update() -> None:
                    self.set_status(self.tr("openrgb_not_found"))
                    self.log_line(self.tr("openrgb_not_found"))
                    self.log_line(describe_openrgb_search(self.openrgb_path.get().strip()))
                self.after(0, fail_update)
        except Exception as exc:
            self.after(0, lambda: messagebox.showerror(APP_NAME, str(exc)))

    def browse_openrgb_clicked(self) -> None:
        path = filedialog.askopenfilename(
            title="Select OpenRGB.exe",
            filetypes=[("OpenRGB executable", "OpenRGB.exe"), ("Executables", "*.exe"), ("All files", "*.*")],
        )
        if path:
            self.openrgb_path.set(path)
            self._write_current_config()

    def detect_openrgb_clicked(self) -> None:
        found = find_openrgb_executable(self.openrgb_path.get().strip())
        self.log_line("--- OpenRGB auto-detect ---")
        if found:
            self.openrgb_path.set(str(found))
            self._write_current_config()
            self.log_line(self.tr("openrgb_found", path=str(found)))
            self.set_status(self.tr("openrgb_found", path=str(found)))
        else:
            self.log_line(self.tr("openrgb_not_found"))
            self.log_line(self.tr("openrgb_detect_details"))
            self.log_line(describe_openrgb_search(self.openrgb_path.get().strip()))
            self.set_status(self.tr("openrgb_not_found"))

    def list_openrgb_clicked(self) -> None:
        self._write_current_config()
        ok, message = list_openrgb_devices(self.openrgb_path.get().strip(), self.lang.get())
        self.log_line(self.tr("openrgb_list_header"))
        self.log_line(message)
        if not ok:
            messagebox.showerror(APP_NAME, message[:3000])

    def apply_openrgb_clicked(self) -> None:
        try:
            effect, color1, color2, color3, rate_ms, brightness, direction = self._validate_current_profile()
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        self._write_current_config()
        colors = list(getattr(self, "_last_validated_colors", [color1, color2, color3]))
        threading.Thread(
            target=self._apply_openrgb_worker,
            args=(effect, color1, color2, color3, rate_ms, brightness, direction, self.openrgb_path.get().strip(), self.lang.get(), colors),
            daemon=True,
        ).start()

    def _apply_openrgb_worker(
        self, effect: str, color1: str, color2: str, color3: str, rate_ms: int, brightness: int, direction: str, openrgb_path: str, lang: str, colors: list[str]
    ) -> None:
        ok, message = try_apply_lighting_via_openrgb(effect, color1, color2, color3, rate_ms, brightness, direction, openrgb_path, lang, colors=colors)
        if ok:
            self.after(0, lambda: self.set_status(message))
            if self.set_and_exit.get():
                self.after(350, self.destroy)
        else:
            self.after(0, lambda: self._show_apply_error(message))

    def stop_logitech_clicked(self) -> None:
        found = running_logitech_processes()
        if not found:
            self.set_status(self.tr("no_ghub"))
            return
        if not messagebox.askyesno(APP_NAME, self.tr("stop_ghub_confirm", processes="\n".join(found))):
            return
        stopped = stop_logitech_processes()
        if stopped:
            self.set_status(self.tr("stopped", processes=", ".join(stopped)))
        else:
            self.set_status(self.tr("not_stopped"))

    def apply_clicked(self) -> None:
        if not self.devices or self.device_combo.current() < 0:
            messagebox.showwarning(APP_NAME, self.tr("no_device"))
            return

        selected = self.devices[self.device_combo.current()]
        try:
            effect, color1, color2, color3, rate_ms, brightness, direction = self._validate_current_profile()
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return

        if not selected.supported:
            messagebox.showwarning(
                APP_NAME,
                self.tr("unsupported_model", vid=f"{selected.vendor_id:04X}", pid=f"{selected.product_id:04X}"),
            )
            return

        allowed = EFFECTS_BY_PRODUCT.get(selected.product_id, [])
        if effect not in allowed:
            messagebox.showerror(APP_NAME, self.tr("effect_not_supported", effect=self.effect_label(effect), device=selected.supported_name))
            return

        ghub = running_logitech_processes() if self.warn_ghub.get() else []
        if ghub:
            proceed = messagebox.askyesno(APP_NAME, self.tr("ghub_running", processes="\n".join(ghub)))
            if not proceed:
                return

        self._write_current_config()
        colors = list(getattr(self, "_last_validated_colors", [color1, color2, color3]))
        self.set_status(self.tr("applying", effect=self.effect_label(effect), color=", ".join(colors)))
        threading.Thread(
            target=self._apply_worker,
            args=(selected, effect, color1, color2, color3, rate_ms, brightness, direction, self.lang.get(), self.openrgb_path.get().strip(), self.openrgb_fallback.get(), self.prefer_openrgb.get(), colors),
            daemon=True,
        ).start()

    def _apply_worker(
        self,
        selected: HidDeviceInfo,
        effect: str,
        color1: str,
        color2: str,
        color3: str,
        rate_ms: int,
        brightness: int,
        direction: str,
        lang: str,
        openrgb_path: str,
        openrgb_fallback: bool,
        prefer_openrgb: bool,
        colors: list[str],
    ) -> None:
        try:
            if prefer_openrgb:
                ok, message = try_apply_lighting_via_openrgb(effect, color1, color2, color3, rate_ms, brightness, direction, openrgb_path, lang, colors=colors)
            else:
                ok, message = try_apply_lighting(self.devices, selected, effect, color1, color2, color3, rate_ms, brightness, direction, lang)
                if not ok and openrgb_fallback:
                    ok2, message2 = try_apply_lighting_via_openrgb(effect, color1, color2, color3, rate_ms, brightness, direction, openrgb_path, lang, colors=colors)
                    if ok2:
                        strings = load_language(lang)
                        ok = True
                        message = strings["native_failed_openrgb_succeeded"].format(native=message, openrgb=message2)
                    else:
                        message = message + "\n\n" + message2
            if ok:
                self.after(0, lambda: self.set_status(self.tr("success", message=message)))
                if self.set_and_exit.get():
                    self.after(350, self.destroy)
            else:
                self.after(0, lambda: self._show_apply_error(message))
        except Exception:
            tb = traceback.format_exc()
            self.after(0, lambda: self._show_apply_error(tb))

    def _show_apply_error(self, message: str) -> None:
        self.set_status(self.tr("apply_error"))
        self.log_line(message)
        messagebox.showerror(APP_NAME, message[:3000])


def run_cli(args: argparse.Namespace) -> int:
    config = load_config()
    effect = args.effect or config.get("effect", "triple")
    config_colors = config.get("colors") if isinstance(config.get("colors"), list) else []
    color1 = normalize_hex_color(args.color or (config_colors[0] if len(config_colors) > 0 else config.get("color1", DEFAULT_COLORS[0])))
    color2 = normalize_hex_color(args.color2 or (config_colors[1] if len(config_colors) > 1 else config.get("color2", DEFAULT_COLORS[1])))
    color3 = normalize_hex_color(args.color3 or (config_colors[2] if len(config_colors) > 2 else config.get("color3", DEFAULT_COLORS[2])))
    rate_ms = clamp_int(args.rate or int(config.get("rate_ms", 10000)), 1000, 60000)
    brightness = clamp_int(args.brightness or int(config.get("brightness", 100)), 1, 100)
    direction = args.direction or config.get("direction", "right")
    if direction not in {"left", "right"}:
        raise ValueError("direction must be 'left' or 'right'.")

    colors = [color1, color2, color3]
    for extra in (getattr(args, "color4", None), getattr(args, "color5", None), getattr(args, "color6", None), getattr(args, "color7", None)):
        if extra:
            colors.append(normalize_hex_color(extra))
    if args.preset:
        preset = next((p for p in PRESETS if p.key == args.preset), None)
        if preset is None:
            print("Unknown preset. Available presets:")
            for p in PRESETS:
                print(f"  {p.key}")
            return 2
        effect = preset.effect
        colors = preset.color_list()[:color_count_for_effect(effect)]
        while len(colors) < 3:
            colors.append(colors[-1])
        color1, color2, color3 = colors[0], colors[1], colors[2]
        rate_ms = preset.rate_ms
        brightness = preset.brightness
        direction = preset.direction

    devices, selected = find_first_supported_device()
    if selected is None and args.backend != "openrgb":
        print("No supported G203/G102 found. Detected Logitech HID interfaces:")
        for d in devices:
            print("  " + d.short_name(load_language("en")))
        return 2

    if not args.preset:
        needed = color_count_for_effect(effect)
        while len(colors) < needed:
            colors.append(colors[-1])
        color1, color2, color3 = colors[0], colors[1], colors[2]

    if selected is not None:
        allowed = EFFECTS_BY_PRODUCT.get(selected.product_id, [])
        if effect not in allowed:
            print(f"Effect '{effect}' is not supported for {selected.supported_name}.")
            print("Allowed: " + ", ".join(allowed))
            return 2

    if args.backend == "openrgb":
        ok, message = try_apply_lighting_via_openrgb(effect, color1, color2, color3, rate_ms, brightness, direction, args.openrgb_path or config.get("openrgb_path", ""), "en", colors=colors)
    else:
        ok, message = try_apply_lighting(devices, selected, effect, color1, color2, color3, rate_ms, brightness, direction, "en")
        if not ok and args.backend == "auto":
            ok2, message2 = try_apply_lighting_via_openrgb(effect, color1, color2, color3, rate_ms, brightness, direction, args.openrgb_path or config.get("openrgb_path", ""), "en", colors=colors)
            if ok2:
                ok, message = True, "Native HID failed; OpenRGB fallback succeeded.\n\n" + message2
            else:
                message = message + "\n\n" + message2
    if ok:
        print("Success: " + message)
        return 0
    print(message)
    return 1


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Logitech G203/G102 lighting setter")
    parser.add_argument("--cli", action="store_true", help="Run without GUI and apply the saved/current profile")
    parser.add_argument("--preset", choices=[p.key for p in PRESETS], help="Apply one of the built-in presets")
    parser.add_argument("--effect", choices=list(EFFECT_LABELS_EN.keys()), help="solid, breathe, cycle, triple, wave, or blend")
    parser.add_argument("--color", help="Main color as #RRGGBB or RRGGBB")
    parser.add_argument("--color2", help="Second color for multi-color effects")
    parser.add_argument("--color3", help="Third color for multi-color effects")
    parser.add_argument("--rate", type=int, help="Effect speed in ms, 1000-60000")
    parser.add_argument("--brightness", type=int, help="Brightness percent, 1-100")
    parser.add_argument("--direction", choices=["left", "right"], help="Wave direction for LIGHTSYNC wave")
    parser.add_argument("--backend", choices=["auto", "hid", "openrgb"], default="auto", help="Transport backend: native HID, OpenRGB CLI, or auto fallback")
    parser.add_argument("--openrgb-path", help="Path to OpenRGB.exe for the OpenRGB fallback")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.cli:
        return run_cli(args)
    app = LogiLightLiteApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
