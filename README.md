# Peckverter

**Offline-Datei-Konverter für Windows** – Bilder, Videos, Musik, Dokumente, PDFs, Office-Dateien, Tabellen, Daten, Archive, Schriften und Untertitel. Alles läuft lokal auf deinem PC: keine Cloud, kein Upload, keine Telemetrie. Online geht nur die Update-Prüfung, die bei GitHub nach neuen Versionen fragt.

![Peckverter](docs/konvertieren-hell.png)

## Download

➡️ **[Neueste Version herunterladen](../../releases/latest)** – `Peckverter-Setup-x.y.z.exe` ausführen.

Windows SmartScreen kann beim ersten Start warnen, weil das Programm nicht kostenpflichtig signiert ist: „Weitere Informationen“ → „Trotzdem ausführen“.

## Funktionen

- Dateien oder ganze Ordner per Drag & Drop hinzufügen, Zielformat wählen, fertig
- **Rechtsklick im Explorer → „Convert to“** – konvertiert sofort, ohne das Programm zu öffnen
- Über 150 Eingabeformate, u. a. HEIC → JPG, MOV → MP4, Video → MP3, Word/Excel/PowerPoint → PDF, PDF → Word, XLSX ↔ CSV, JSON ↔ YAML, ZIP ↔ 7z, TTF → WOFF2
- Qualität für Bilder, MP3, Video und PDF-Export einstellbar
- Helles und dunkles Design passend zu Windows, Systemakzentfarbe
- **Updates eingebaut:** Peckverter meldet neue Versionen und aktualisiert per Knopfdruck. Wer zwei Updates verpasst hat, bekommt das neueste automatisch. Das lässt sich in den Einstellungen ausschalten.

![Update-Hinweis](docs/update.png)

| Dunkel | Einstellungen | Formate | Info |
|---|---|---|---|
| ![](docs/konvertieren-dunkel.png) | ![](docs/einstellungen.png) | ![](docs/formate.png) | ![](docs/info.png) |

> Früherer Name: **Konverto**. Ein Update über eine bestehende Konverto-Installation übernimmt die Einstellungen und entfernt das alte Rechtsklick-Menü.

## Selbst bauen

Voraussetzungen: Python 3.13+, [Inno Setup 6](https://jrsoftware.org/isinfo.php)

```powershell
pip install customtkinter pillow pillow-heif pymupdf pdf2docx openpyxl pyyaml tomli-w py7zr fonttools brotli tkinterdnd2 darkdetect pyinstaller
python main.py                                         # starten
powershell -ExecutionPolicy Bypass -File tools\build.ps1   # Installer bauen
```

Die Konvertierungs-Engines liegen nicht im Repository (zu groß). Vor dem Bauen nach `engines\` legen:

- `engines\ffmpeg.exe` – [FFmpeg](https://ffmpeg.org) (Windows-Build)
- `engines\pandoc.exe` – [Pandoc](https://pandoc.org)
- `engines\libreoffice\` – [LibreOffice](https://www.libreoffice.org), MSI per `msiexec /a LibreOffice.msi TARGETDIR=…` entpackt (optional, für Office-Formate)

Wichtig: in einem kurzen Pfad bauen – LibreOffice startet nicht aus sehr langen Pfaden.

## Lizenz

AGPL-3.0 – siehe [LICENSE](LICENSE) (wegen PyMuPDF). Mitgelieferte Programme: FFmpeg (GPL), Pandoc (GPL), LibreOffice (MPL 2.0).
