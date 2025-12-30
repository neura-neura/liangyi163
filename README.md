<div align="center">
  <img src="./assets/img/icon.png" alt="Liangyi163 - Netease Cloud Music Downloader" width="256">
</div>
<h1 align="center">Liangyi163</h1>
<div align="center">
  Liangyi163 is a Python-based GUI application designed for personal use to download music from Netease Cloud Music (music.163.com). It supports playlists, albums, and individual songs, with options for various audio qualities (up to Hi-Res and special formats like sky and jymaster). The tool embeds lyrics, metadata, and album covers into downloaded files, and requires cookies for access to restricted content.
  This tool is built for personal music archiving needs, such as saving favorite tracks, albums, or playlists from Netease Cloud Music.
 
  ⚠️ **NOTE** : This application is currently in BETA version. Although the main functionality is stable, there may be some issues or limitations.
</div>
<br>
<div align="center">
  <img src="./assets/img/screenshot.png" alt="Liangyi163 - Netease Cloud Music Downloader GUI screenshot" width="550">
</div>

## Features
- Simple interface: Enter a Netease Cloud Music playlist, album, or song URL to analyze and fetch metadata, including song titles, artists, albums, and thumbnails.
- Multi-language support: Interface available in English, Spanish, and Simplified Chinese, with settings persistence.
- Audio quality selection: Choose from standard (128kbps MP3) to advanced formats like lossless, Hi-Res, sky (immersive surround), jyeffect (HD surround), and jymaster (ultra master) in FLAC.
- Lyrics embedding: Optionally download and embed lyrics into MP3/FLAC files.
- Metadata and cover art: Automatically adds tags (title, artist, album, track number, year, etc.) and embeds album covers using mutagen and PIL.
- Preview list: Displays fetched songs with icons before downloading.
- Progress tracking: Total and per-file progress bars, download speed display, and pause/resume/cancel functionality.
- Cookies support: Load cookies from TXT or JSON files for accessing VIP or restricted content.
- Custom download folder: Select and persist output directory.
- Logging: Optional logging to 'download.log' for debugging (commented in code).
- Theme-aware: Adapts to system styling with modern PyQt6 interface.
## Installation
> If you are using a compiled version (if available in releases), jump to step 3.
1. Install Python (version 3.8 or higher recommended).
2. Install the necessary libraries via pip:
   ```
   pip install pyqt6 requests cryptography mutagen pillow
   ```
3. Ensure you have a valid cookies file exported from your browser (TXT or JSON format) for Netease Cloud Music authentication.
## Usage
1. Run the program:
   ```
   python script.py
   ```
    Or use a compiled executable if available in releases.
2. Select language, download folder, and cookies file via the interface.
3. Enter a Netease Cloud Music playlist, album, or song URL and click "Analyze URL" (or press Enter) to load metadata and song list.
4. Choose audio quality and whether to embed lyrics.
5. Click "Start Download" to begin the process; monitor progress with bars and speed indicators.
6. Upon completion, open the output folder directly from the app to access downloaded files.
## Notes
- This program is intended for personal use only.
- It requires valid cookies from a Netease Cloud Music account to access most content; export them from your browser (e.g., via extensions like Cookie-Editor).
- Supports MP3 for lower qualities and FLAC for higher ones; files are cleaned of invalid characters.
- Lyrics embedding depends on availability in the API response.
- The application handles multi-threading for analysis and downloads to prevent UI freezing.
- Optimized for Netease Cloud Music; other platforms are not supported.
- If songs cannot be downloaded, it may be due to VIP restrictions or unavailable quality levels.
## License
This project is for personal use and not licensed for commercial distribution. Feel free to modify for your own needs.