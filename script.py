import sys
from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox, QProgressBar, QListWidget, QListWidgetItem, QFileDialog, QMessageBox
from PyQt6.QtCore import QThread, pyqtSignal, QSettings
from PyQt6.QtGui import QIcon, QPixmap
import os
import requests
import json
import urllib.parse
from random import randrange
from hashlib import md5
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from mutagen.mp3 import MP3
from mutagen.easyid3 import EasyID3
from mutagen.id3 import ID3, APIC, COMM, USLT
from mutagen.flac import FLAC
from PIL import Image
import io
import time
import logging
from datetime import datetime
import subprocess

# Logging configuration
# logging.basicConfig(
#   filename='download.log',
#    level=logging.INFO,
#    format='%(asctime)s - %(levelname)s - %(message)s',
#    encoding='utf-8'
#)

# Cookie Manager
class CookieManager:
    def __init__(self, cookie_file='cookie.txt'):
        self.cookie_file = cookie_file

    def load_cookies(self):
        try:
            with open(self.cookie_file, 'r', encoding='utf-8') as f:
                text = f.read().strip()
        except FileNotFoundError:
            raise Exception(f"File not found: {self.cookie_file}. "
                            "Select a valid cookie file in JSON format.")

        if self.cookie_file.lower().endswith('.json'):
            try:
                cookies_list = json.loads(text)
                if isinstance(cookies_list, list):
                    return {cookie['name']: cookie['value'] for cookie in cookies_list if 'name' in cookie and 'value' in cookie}
                else:
                    raise Exception("JSON must be a list of cookie objects")
            except json.JSONDecodeError:
                raise Exception(f"Invalid JSON format in {self.cookie_file}")
        else:
            items = [item.strip().split('=', 1) for item in text.split(';') if item.strip()]
            return {k.strip(): v.strip() for k, v in items}

# Netease Cloud Music API Functions
def post_request(url, params, cookies):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36 '
                     '(KHTML, like Gecko) Chrome/91.0.4472.164 NeteaseMusicDesktop/2.10.2.200154',
        'Referer': '',
    }
    full_cookies = {'os': 'pc', 'appver': '', 'osver': '', 'deviceId': 'pyncm!', **cookies}
    
    try:
        response = requests.post(url, headers=headers, cookies=full_cookies,
                                data={"params": params}, timeout=10)
        response.raise_for_status()
        return response.text
    except requests.RequestException as e:
        logging.error(f"POST request failed → {url} : {str(e)}")
        raise

def hash_hex_digest(text):
    return ''.join(hex(d)[2:].zfill(2) for d in md5(text.encode('utf-8')).digest())

def get_song_url_v1(song_id, level, cookies):
    url = "https://interface3.music.163.com/eapi/song/enhance/player/url/v1"
    AES_KEY = b"e82ckenh8dichen8"
    
    config = {
        "os": "pc",
        "appver": "",
        "osver": "",
        "deviceId": "pyncm!",
        "requestId": str(randrange(20000000, 30000000))
    }
    
    encode_type = 'mp3' if level in ['standard', 'exhigh'] else 'flac'
    
    payload = {
        'ids': [song_id],
        'level': level,
        'encodeType': encode_type,
        'header': json.dumps(config)
    }
    
    if level == 'sky':
        payload['immerseType'] = 'c51'

    url2 = urllib.parse.urlparse(url).path.replace("/eapi/", "/api/")
    digest = hash_hex_digest(f"nobody{url2}use{json.dumps(payload)}md5forencrypt")
    
    params = f"{url2}-36cd479b6b5-{json.dumps(payload)}-36cd479b6b5-{digest}"
    
    padder = padding.PKCS7(algorithms.AES(AES_KEY).block_size).padder()
    padded_data = padder.update(params.encode()) + padder.finalize()
    
    cipher = Cipher(algorithms.AES(AES_KEY), modes.ECB())
    encryptor = cipher.encryptor()
    enc = encryptor.update(padded_data) + encryptor.finalize()
    
    encrypted_params = ''.join(hex(d)[2:].zfill(2) for d in enc)
    
    return json.loads(post_request(url, encrypted_params, cookies))

def get_song_info_v1(song_id):
    url = "https://interface3.music.163.com/api/v3/song/detail"
    data = {'c': json.dumps([{"id": song_id, "v": 0}])}
    
    try:
        response = requests.post(url, data=data, timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logging.error(f"Failed to get song info {song_id} → {str(e)}")
        raise

def get_lyrics_v1(song_id, cookies):
    url = "https://interface3.music.163.com/api/song/lyric"
    data = {
        'id': song_id,
        'cp': 'false',
        'tv': '0', 'lv': '0', 'rv': '0',
        'kv': '0', 'yv': '0', 'ytv': '0', 'yrv': '0'
    }
    
    try:
        response = requests.post(url, data=data, cookies=cookies, timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logging.error(f"Failed to get lyrics for song {song_id} → {str(e)}")
        raise

def get_playlist_details(playlist_id, cookies):
    url = 'https://music.163.com/api/v6/playlist/detail'
    data = {'id': playlist_id}
    headers = {
        'User-Agent': 'Mozilla/5.0',
        'Referer': 'https://music.163.com/'
    }
    
    try:
        response = requests.post(url, data=data, headers=headers, cookies=cookies, timeout=10)
        response.raise_for_status()
        result = response.json()
        
        if result.get('code') != 200:
            return {'status': result.get('code'), 'message': 'Error getting playlist details'}
            
        playlist = result.get('playlist', {})
        info = {
            'status': 200,
            'playlist': {
                'id': playlist.get('id'),
                'name': playlist.get('name'),
                'songs': []
            }
        }
        
        song_ids = [str(t['id']) for t in playlist.get('trackIds', [])]
        
        for i in range(0, len(song_ids), 100):
            batch = song_ids[i:i+100]
            data_batch = {'c': json.dumps([{'id': int(sid), 'v': 0} for sid in batch])}
            
            resp = requests.post(
                'https://interface3.music.163.com/api/v3/song/detail',
                data=data_batch, headers=headers, cookies=cookies, timeout=10
            )
            
            songs = resp.json().get('songs', [])
            
            for song in songs:
                info['playlist']['songs'].append({
                    'id': song['id'],
                    'name': song['name'],
                    'artists': ' & '.join(artist['name'] for artist in song['ar']),
                    'album': song['al']['name'],
                    'cover_url': song['al'].get('picUrl', '')
                })
                
        return info
        
    except requests.RequestException as e:
        logging.error(f"Error getting playlist {playlist_id} → {str(e)}")
        return {'status': 500, 'message': str(e)}

def get_album_details(album_id, cookies):
    url = f'https://music.163.com/api/v1/album/{album_id}'
    headers = {
        'User-Agent': 'Mozilla/5.0',
        'Referer': 'https://music.163.com/'
    }
    
    try:
        response = requests.get(url, headers=headers, cookies=cookies, timeout=10)
        response.raise_for_status()
        result = response.json()
        
        if 'code' not in result or result['code'] != 200:
            return {'status': result.get('code', 500), 'message': 'Error getting album details'}
            
        album = result.get('album', {})
        info = {
            'status': 200,
            'album': {
                'id': album.get('id'),
                'name': album.get('name'),
                'songs': []
            }
        }
        
        songs = result.get('songs', [])
        
        for song in songs:
            info['album']['songs'].append({
                'id': song['id'],
                'name': song['name'],
                'artists': ' & '.join(art['name'] for art in song['ar']),
                'album': album['name'],
                'cover_url': song['al'].get('picUrl', album.get('picUrl', ''))
            })
            
        return info
        
    except requests.RequestException as e:
        logging.error(f"Error getting album {album_id} → {str(e)}")
        return {'status': 500, 'message': str(e)}

def get_song_details(song_id, cookies):
    try:
        song_info = get_song_info_v1(song_id)
        if 'songs' not in song_info or not song_info['songs']:
            return {'status': 404, 'message': 'Song not found'}
        
        song = song_info['songs'][0]
        info = {
            'status': 200,
            'song': {
                'id': song['id'],
                'name': song['name'],
                'songs': [{
                    'id': song['id'],
                    'name': song['name'],
                    'artists': ' & '.join(art['name'] for art in song['ar']),
                    'album': song['al']['name'],
                    'cover_url': song['al'].get('picUrl', '')
                }]
            }
        }
        return info
    except Exception as e:
        logging.error(f"Error getting song {song_id} → {str(e)}")
        return {'status': 500, 'message': str(e)}

# Analysis Thread
class AnalysisThread(QThread):
    sig_success = pyqtSignal(list, str or None, str)
    sig_error = pyqtSignal(str)

    def __init__(self, parent, url, cookie_manager):
        super().__init__(parent)
        self.url = url
        self.cookie_manager = cookie_manager

    def extract_type_and_id(self, url):
        parsed = urllib.parse.urlparse(url)
        
        if parsed.fragment:
            fragment = parsed.fragment
            if fragment.startswith('/'):
                fragment = fragment[1:]
            parts = fragment.split('?')
            subpath = parts[0]
            subquery = urllib.parse.parse_qs(parts[1]) if len(parts) > 1 else {}
            type_ = subpath.lower()
            if 'id' in subquery:
                return type_, subquery['id'][0]
        
        else:
            subpath = parsed.path.strip('/').lower()
            type_ = subpath.split('/')[0] if '/' in subpath else subpath
            query = urllib.parse.parse_qs(parsed.query)
            if 'id' in query:
                return type_, query['id'][0]
        
        raise ValueError("Unrecognized URL. Ensure it is a valid playlist, album, or song.")

    def run(self):
        try:
            cookies = self.cookie_manager.load_cookies()
            type_, item_id = self.extract_type_and_id(self.url)
            
            if type_ == 'playlist':
                info = get_playlist_details(item_id, cookies)
                key = 'playlist'
            elif type_ == 'album':
                info = get_album_details(item_id, cookies)
                key = 'album'
            elif type_ == 'song':
                info = get_song_details(item_id, cookies)
                key = 'song'
            else:
                raise ValueError(f"Unsupported type: {type_}")
            
            if info['status'] != 200:
                self.sig_error.emit(f"Error analyzing: {info['message']}")
                return

            songs = info[key]['songs']
            name = info[key]['name']
            
            name = name.replace('/', ' - ')
            invalid_chars = '<>:"\\|?*'
            for c in invalid_chars:
                name = name.replace(c, '')
            
            content_name = None if type_ == 'song' else name
            
            self.sig_success.emit(songs, content_name, type_)
            
        except Exception as e:
            self.sig_error.emit(f"Error analyzing the URL: {str(e)}")

# Download Thread
class DownloadThread(QThread):
    sig_update_total = pyqtSignal(int, int)
    sig_update_file = pyqtSignal(float, str)
    sig_update_speed = pyqtSignal(float)
    sig_show_message = pyqtSignal(str)
    sig_finished = pyqtSignal(bool)

    def __init__(self, parent, quality, embed_lyrics, songs, content_name, type_, download_dir, cookie_manager):
        super().__init__(parent)
        self.quality = quality
        self.embed_lyrics = embed_lyrics
        self.songs = songs[:]
        self.content_name = content_name
        self.type_ = type_
        self.download_dir = download_dir
        self.cookie_manager = cookie_manager
        self.paused = False
        self.cancelled = False
        self.total_size = 0
        self.downloaded_size = 0
        self.start_time = 0
        self.current_song = ""
        self.downloaded_count = 0

    def run(self):
        try:
            cookies = self.cookie_manager.load_cookies()
            
            if self.content_name:
                dest_folder = os.path.join(self.download_dir, self.content_name)
                os.makedirs(dest_folder, exist_ok=True)
            else:
                dest_folder = self.download_dir

            self.sig_update_total.emit(0, len(self.songs))
            self.downloaded_count = 0

            for i, song in enumerate(self.songs):
                if self.cancelled:
                    return

                while self.paused:
                    time.sleep(0.1)
                    if self.cancelled:
                        return

                self.current_song = song['name']
                if self.download_song(song, cookies, dest_folder):
                    self.downloaded_count += 1
                
                self.sig_update_total.emit(i + 1, len(self.songs))

            if not self.cancelled:
                if self.downloaded_count == 0:
                    self.sig_show_message.emit("Could not download songs, possible VIP restriction or unavailable quality")
                    if self.content_name:
                        dest_folder = os.path.join(self.download_dir, self.content_name)
                        if os.path.exists(dest_folder) and not os.listdir(dest_folder):
                            os.rmdir(dest_folder)
                    self.sig_finished.emit(False)
                else:
                    logging.info(f"Download complete: {self.type_} {self.content_name or self.songs[0]['name']}")
                    self.sig_finished.emit(True)

        except Exception as e:
            self.sig_show_message.emit(f"Error during download: {str(e)}")
            logging.error(f"Error in download: {str(e)}")
            self.sig_finished.emit(False)

    def download_song(self, song, cookies, dest_folder):
        song_id = str(song['id'])
        name = song['name']

        # Clean invalid characters for file names
        name = name.replace('/', ' - ')
        song['artists'] = song['artists'].replace('/', ' & ')
        invalid_chars = '<>:"\\|?*'
        for c in invalid_chars:
            name = name.replace(c, '')
            song['artists'] = song['artists'].replace(c, '')

        try:
            song_info = get_song_info_v1(song_id)['songs'][0]
            artists = song['artists']
            album = song['album']
            album = album.replace('/', ' - ')
            for c in invalid_chars:
                album = album.replace(c, '')
            cover_url = song_info['al'].get('picUrl', '') + '?param=1024y1024'

            url_data = get_song_url_v1(song_id, self.quality, cookies)
            
            if not url_data.get('data') or not url_data['data'][0].get('url'):
                logging.warning(f"Could not get URL for {name} (possible VIP restriction or unavailable quality)")
                return False

            download_url = url_data['data'][0]['url']
            extension = '.flac' if self.quality in ['lossless', 'hires', 'sky', 'jyeffect', 'jymaster'] else '.mp3'
            file_path = os.path.join(dest_folder, f"{name} - {artists}{extension}")

            if os.path.exists(file_path):
                logging.info(f"Song already exists, skipping: {name}")
                return False

            self.download_file(download_url, file_path)

            lyrics = None
            if self.embed_lyrics:
                lyrics_data = get_lyrics_v1(song_id, cookies)
                lyrics = lyrics_data.get('lrc', {}).get('lyric', '')
                if lyrics:
                    logging.info(f"Lyrics obtained for embedding: {name}")

            self.add_metadata(file_path, name, artists, album, cover_url, extension, song_info, lyrics)
            return True

        except Exception as e:
            logging.error(f"Error downloading {name}: {str(e)}")
            return False

    def download_file(self, url, path):
        session = requests.Session()
        retries = requests.adapters.Retry(total=3, backoff_factor=1,
                                        status_forcelist=[429, 500, 502, 503, 504])
        session.mount('http://', requests.adapters.HTTPAdapter(max_retries=retries))
        session.mount('https://', requests.adapters.HTTPAdapter(max_retries=retries))

        response = session.get(url, stream=True, timeout=10)
        response.raise_for_status()

        total_size = int(response.headers.get('content-length', 0))
        self.total_size = total_size
        self.downloaded_size = 0
        self.start_time = time.time()

        with open(path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if self.cancelled:
                    if os.path.exists(path):
                        os.remove(path)
                    return
                if chunk:
                    if not self.paused:
                        f.write(chunk)
                        self.downloaded_size += len(chunk)
                        
                        if total_size > 0:
                            progress = self.downloaded_size / total_size
                            self.sig_update_file.emit(progress * 100, self.current_song)
                        
                        elapsed_time = time.time() - self.start_time
                        speed = self.downloaded_size / elapsed_time / 1024 if elapsed_time > 0 else 0
                        self.sig_update_speed.emit(speed)
                    else:
                        time.sleep(0.1)

        logging.info(f"File downloaded successfully: {path}")

    def add_metadata(self, path, title, artist, album, cover_url, extension, song_info, lyrics=None):
        try:
            tracknumber = song_info.get('no', '')
            discnumber = song_info.get('cd', '1')
            pub_time = song_info.get('publishTime', 0)
            alias = song_info.get('alia', [])
            comment = '\n'.join(alias) if alias else ''

            if pub_time:
                pub = datetime.fromtimestamp(pub_time / 1000.0)
                year = pub.strftime('%Y')
            else:
                year = ''

            if extension == '.flac':
                audio = FLAC(path)
                audio['title'] = title
                audio['artist'] = artist
                audio['album'] = album
                audio['albumartist'] = artist
                if tracknumber:
                    audio['tracknumber'] = str(tracknumber)
                if discnumber:
                    audio['discnumber'] = discnumber
                if year:
                    audio['date'] = year
                if comment:
                    audio['comment'] = comment
                if lyrics:
                    audio['lyrics'] = lyrics
                
                if cover_url:
                    resp = requests.get(cover_url, timeout=5)
                    resp.raise_for_status()
                    img = Image.open(io.BytesIO(resp.content))
                    img = img.convert('RGB')
                    
                    buffer = io.BytesIO()
                    img.save(buffer, format='JPEG')
                    img_data = buffer.getvalue()

                    from mutagen.flac import Picture
                    pic = Picture()
                    pic.type = 3  # Cover (front)
                    pic.mime = 'image/jpeg'
                    pic.desc = 'Front cover'
                    pic.data = img_data
                    audio.add_picture(pic)
                    
                audio.save()
                
            else:  # mp3
                audio = MP3(path, ID3=EasyID3)
                audio['title'] = title
                audio['artist'] = artist
                audio['album'] = album
                audio['albumartist'] = artist
                if tracknumber:
                    audio['tracknumber'] = str(tracknumber)
                if discnumber:
                    audio['discnumber'] = discnumber
                if year:
                    audio['date'] = year
                audio.save()
                
                audio_id3 = ID3(path)
                
                if cover_url:
                    resp = requests.get(cover_url, timeout=5)
                    resp.raise_for_status()
                    img = Image.open(io.BytesIO(resp.content))
                    img = img.convert('RGB')
                    
                    buffer = io.BytesIO()
                    img.save(buffer, format='JPEG')
                    img_data = buffer.getvalue()

                    audio_id3.add(APIC(encoding=3, mime='image/jpeg', type=3, desc='Cover', data=img_data))
                
                if comment:
                    audio_id3.add(COMM(encoding=3, lang='eng', desc='', text=[comment]))
                
                if lyrics:
                    audio_id3.add(USLT(encoding=3, lang='eng', desc='', text=lyrics))
                
                audio_id3.save(v1=2)

            logging.info(f"Metadata added successfully: {path}")

        except Exception as e:
            logging.error(f"Error adding metadata to {path}: {str(e)}")

# Main Application
class MusicDownloaderApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Liangyi163 - Netease Cloud Music Downloader")
        self.resize(800, 600)
        
        self.settings = QSettings("neura-neura", "neura-neura")
        
        self.cookie_manager = CookieManager(self.settings.value("cookie_file", 'cookie.txt'))
        self.download_dir = self.settings.value("download_dir", "C:\\")
        self.songs = []
        self.content_name = None
        self.type_ = None
        self.current_song = None
        self.total_size = 0
        self.downloaded_size = 0
        self.start_time = 0
        self.paused = False
        self.download_thread = None
        self.analysis_thread = None

        self.quality_keys = ['standard', 'exhigh', 'lossless', 'hires', 'sky', 'jyeffect', 'jymaster']
        self.quality_labels = {
            'standard': 'standard (128 kbps, MP3)',
            'exhigh': 'exhigh (320 kbps, MP3)',
            'lossless': 'lossless (~1411 kbps, FLAC)',
            'hires': 'hires (~4608 kbps, FLAC)',
            'sky': 'sky (Immersive Surround, FLAC)',
            'jyeffect': 'jyeffect (HD Surround, FLAC)',
            'jymaster': 'jymaster (Ultra Master, FLAC)'
        }

        self.languages = ['English', 'Español', '中文']
        self.language = self.settings.value("language", 'English')

        self.translations = {
            'English': {
                'title': "Liangyi163 - Netease Cloud Music Downloader",
                'url_label': "Playlist, Album or Song URL",
                'analyze_button': "Analyze URL",
                'quality_label': "Audio Quality:",
                'download_lyrics': "Download Lyrics",
                'select_dir_button': "Select Download Folder",
                'select_cookies_button': "Select Cookies File",
                'download_dir_text': "Download Folder: ",
                'cookies_file_text': "Cookies File: ",
                'start_download': "Start Download",
                'pause': "Pause",
                'resume': "Resume",
                'cancel': "Cancel",
                'total_progress_label': "Total Progress",
                'file_progress_label': "File Progress",
                'speed_label': "Download Speed",
                'songs_preview': "Songs Preview:",
                'error_url': "Please enter the URL",
                'playlist_type': "Playlist",
                'album_type': "Album",
                'song_type': "Song",
                'download_complete': "downloaded successfully!",
                'no_download': "Could not download songs, possible VIP restriction or unavailable quality",
                'open_folder': "Open Folder",
                'language_label': "Language:"
            },
            'Español': {
                'title': "Liangyi163 - Netease Cloud Music Downloader",
                'url_label': "URL de lista de reproducción, álbum o canción",
                'analyze_button': "Analizar URL",
                'quality_label': "Calidad de audio:",
                'download_lyrics': "Descargar letra",
                'select_dir_button': "Seleccionar carpeta de descarga",
                'select_cookies_button': "Seleccionar archivo de cookies",
                'download_dir_text': "Carpeta de descarga: ",
                'cookies_file_text': "Archivo de cookies: ",
                'start_download': "Iniciar descarga",
                'pause': "Pausar",
                'resume': "Continuar",
                'cancel': "Cancelar",
                'total_progress_label': "Progreso total",
                'file_progress_label': "Progreso del archivo",
                'speed_label': "Velocidad de descarga",
                'songs_preview': "Vista previa de canciones:",
                'error_url': "Por favor ingrese la URL",
                'playlist_type': "Lista de reproducción",
                'album_type': "Álbum",
                'song_type': "Canción",
                'download_complete': "descargado correctamente!",
                'no_download': "No se pudieron descargar canciones, posible restricción VIP o calidad no disponible",
                'open_folder': "Abrir Carpeta",
                'language_label': "Idioma:"
            },
            '中文': {
                'title': "俩仪163 - 网易云音乐下载器",
                'url_label': "播放列表、专辑或歌曲 URL",
                'analyze_button': "分析 URL",
                'quality_label': "音频质量：",
                'download_lyrics': "下载歌词",
                'select_dir_button': "选择下载文件夹",
                'select_cookies_button': "选择 Cookies 文件",
                'download_dir_text': "下载文件夹： ",
                'cookies_file_text': "Cookies 文件： ",
                'start_download': "开始下载",
                'pause': "暂停",
                'resume': "继续",
                'cancel': "取消",
                'total_progress_label': "总进度",
                'file_progress_label': "文件进度",
                'speed_label': "下载速度",
                'songs_preview': "歌曲预览：",
                'error_url': "请输入 URL",
                'playlist_type': "播放列表",
                'album_type': "专辑",
                'song_type': "歌曲",
                'download_complete': "下载成功！",
                'no_download': "无法下载歌曲，可能 VIP 限制或质量不可用",
                'open_folder': "打开文件夹",
                'language_label': "语言:"
            }
        }

        central = QWidget()
        self.setCentralWidget(central)
        self.layout = QVBoxLayout(central)

        # Language selector
        lang_row = QHBoxLayout()
        self.lang_label = QLabel(self.translations[self.language]['language_label'])
        lang_row.addStretch()
        lang_row.addWidget(self.lang_label)
        self.lang_selector = QComboBox()
        self.lang_selector.addItems(self.languages)
        self.lang_selector.setCurrentText(self.language)
        self.lang_selector.currentTextChanged.connect(self.change_language)
        lang_row.addWidget(self.lang_selector)
        self.layout.addLayout(lang_row)

        # URL row
        url_row = QHBoxLayout()
        self.url_field = QLineEdit()
        self.url_field.setPlaceholderText(self.translations[self.language]['url_label'])
        self.url_field.setFixedWidth(500)
        url_row.addWidget(self.url_field)
        self.analyze_button = QPushButton(self.translations[self.language]['analyze_button'])
        self.analyze_button.clicked.connect(self.analyze_url)
        url_row.addWidget(self.analyze_button)
        self.layout.addLayout(url_row)

        # Options row
        options_row = QHBoxLayout()
        self.quality_label = QLabel(self.translations[self.language]['quality_label'])
        options_row.addWidget(self.quality_label)
        self.quality_selector = QComboBox()
        for key in self.quality_keys:
            self.quality_selector.addItem(self.quality_labels[key])
        saved_quality = self.settings.value("quality", 'standard')
        self.quality_selector.setCurrentText(self.quality_labels.get(saved_quality, self.quality_labels['standard']))
        self.quality_selector.setFixedWidth(200)
        self.quality_selector.currentIndexChanged.connect(self.save_settings)
        options_row.addWidget(self.quality_selector)
        self.download_lyrics_checkbox = QCheckBox(self.translations[self.language]['download_lyrics'])
        self.download_lyrics_checkbox.setChecked(self.settings.value("download_lyrics", True, bool))
        self.download_lyrics_checkbox.stateChanged.connect(self.save_settings)
        options_row.addWidget(self.download_lyrics_checkbox)
        self.select_dir_button = QPushButton(self.translations[self.language]['select_dir_button'])
        self.select_dir_button.clicked.connect(self.select_download_dir)
        options_row.addWidget(self.select_dir_button)
        self.select_cookies_button = QPushButton(self.translations[self.language]['select_cookies_button'])
        self.select_cookies_button.clicked.connect(self.select_cookies_file)
        options_row.addWidget(self.select_cookies_button)
        self.layout.addLayout(options_row)

        self.download_dir_text = QLabel(self.translations[self.language]['download_dir_text'] + self.download_dir)
        self.layout.addWidget(self.download_dir_text)
        
        self.cookies_file_text = QLabel(self.translations[self.language]['cookies_file_text'] + self.cookie_manager.cookie_file)
        self.layout.addWidget(self.cookies_file_text)

        # Buttons row
        buttons_row = QHBoxLayout()
        self.start_download_button = QPushButton(self.translations[self.language]['start_download'])
        self.start_download_button.clicked.connect(self.start_download)
        self.start_download_button.setEnabled(False)
        buttons_row.addWidget(self.start_download_button)
        self.pause_button = QPushButton(self.translations[self.language]['pause'])
        self.pause_button.clicked.connect(self.pause_download)
        self.pause_button.setEnabled(False)
        buttons_row.addWidget(self.pause_button)
        self.resume_button = QPushButton(self.translations[self.language]['resume'])
        self.resume_button.clicked.connect(self.resume_download)
        self.resume_button.setEnabled(False)
        buttons_row.addWidget(self.resume_button)
        self.cancel_button = QPushButton(self.translations[self.language]['cancel'])
        self.cancel_button.clicked.connect(self.cancel_download)
        self.cancel_button.setEnabled(False)
        buttons_row.addWidget(self.cancel_button)
        self.layout.addLayout(buttons_row)

        tr = self.translations[self.language]
        self.total_progress_text = QLabel(f"{tr['total_progress_label']}: 0/0")
        self.layout.addWidget(self.total_progress_text)
        self.total_progress = QProgressBar()
        self.total_progress.setValue(0)
        self.total_progress.setFixedHeight(20)
        self.layout.addWidget(self.total_progress)

        self.file_progress_text = QLabel(f"{tr['file_progress_label']}: 0%")
        self.layout.addWidget(self.file_progress_text)
        self.file_progress = QProgressBar()
        self.file_progress.setValue(0)
        self.file_progress.setFixedHeight(20)
        self.layout.addWidget(self.file_progress)

        self.speed_text = QLabel(f"{tr['speed_label']}: 0 KB/s")
        self.layout.addWidget(self.speed_text)

        self.layout.addWidget(QLabel(self.translations[self.language]['songs_preview']))
        self.songs_list = QListWidget()
        self.layout.addWidget(self.songs_list)

    def change_language(self, lang):
        self.language = lang
        self.settings.setValue("language", lang)
        self.update_ui_language()

    def update_ui_language(self):
        tr = self.translations[self.language]
        self.setWindowTitle(tr['title'])
        self.url_field.setPlaceholderText(tr['url_label'])
        self.analyze_button.setText(tr['analyze_button'])
        self.quality_label.setText(tr['quality_label'])
        self.download_lyrics_checkbox.setText(tr['download_lyrics'])
        self.select_dir_button.setText(tr['select_dir_button'])
        self.select_cookies_button.setText(tr['select_cookies_button'])
        self.download_dir_text.setText(tr['download_dir_text'] + self.download_dir)
        self.cookies_file_text.setText(tr['cookies_file_text'] + self.cookie_manager.cookie_file)
        self.start_download_button.setText(tr['start_download'])
        self.pause_button.setText(tr['pause'])
        self.resume_button.setText(tr['resume'])
        self.cancel_button.setText(tr['cancel'])
        self.total_progress_text.setText(f"{tr['total_progress_label']}: {self.total_progress_text.text().split(':')[1].strip() if ':' in self.total_progress_text.text() else '0/0'}")
        self.file_progress_text.setText(f"{tr['file_progress_label']}: {self.file_progress_text.text().split(':')[1].strip() if ':' in self.file_progress_text.text() else '0%'}")
        self.speed_text.setText(f"{tr['speed_label']}: {self.speed_text.text().split(':')[1].strip() if ':' in self.speed_text.text() else '0 KB/s'}")
        # Update other dynamic texts if needed

    def save_settings(self):
        current_text = self.quality_selector.currentText()
        quality_key = next((key for key, label in self.quality_labels.items() if label == current_text), 'standard')
        self.settings.setValue("quality", quality_key)
        self.settings.setValue("download_lyrics", self.download_lyrics_checkbox.isChecked())

    def select_download_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Select Folder", self.download_dir)
        if path:
            self.download_dir = path
            tr = self.translations[self.language]
            self.download_dir_text.setText(tr['download_dir_text'] + path)
            self.settings.setValue("download_dir", path)

    def select_cookies_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Cookies File", "", "Text files (*.txt *.json)")
        if path:
            self.cookie_manager.cookie_file = path
            tr = self.translations[self.language]
            self.cookies_file_text.setText(tr['cookies_file_text'] + path)
            self.settings.setValue("cookie_file", path)

    def analyze_url(self):
        url = self.url_field.text().strip()
        if not url:
            tr = self.translations[self.language]
            self.show_message(tr['error_url'])
            return

        self.analyze_button.setText("Analyzing...")
        self.analyze_button.setEnabled(False)

        self.analysis_thread = AnalysisThread(self, url, self.cookie_manager)
        self.analysis_thread.sig_success.connect(self.on_analysis_success)
        self.analysis_thread.sig_error.connect(self.on_analysis_error)
        self.analysis_thread.start()

    def on_analysis_success(self, songs, content_name, type_):
        self.songs = songs
        self.content_name = content_name
        self.type_ = type_
        
        self.songs_list.clear()
        
        for song in self.songs:
            item = QListWidgetItem(f"{song['name']} - {song['artists']} ({song['album']})")
            if song['cover_url']:
                resp = requests.get(song['cover_url'])
                if resp.status_code == 200:
                    pix = QPixmap()
                    pix.loadFromData(resp.content)
                    item.setIcon(QIcon(pix.scaled(50, 50)))
            self.songs_list.addItem(item)
            
        tr = self.translations[self.language]
        self.total_progress_text.setText(f"{tr['total_progress_label']}: 0/{len(self.songs)}")
        self.start_download_button.setEnabled(True)
        self.analyze_button.setText(tr['analyze_button'])
        self.analyze_button.setEnabled(True)
        
        logging.info(f"URL analyzed successfully: {type_} {content_name or songs[0]['name']} - {len(self.songs)} songs")

    def on_analysis_error(self, message):
        self.show_message(message)
        tr = self.translations[self.language]
        self.analyze_button.setText(tr['analyze_button'])
        self.analyze_button.setEnabled(True)
        logging.error(message)

    def show_message(self, text):
        QMessageBox.information(self, "Message", text)

    def start_download(self):
        if not self.songs:
            tr = self.translations[self.language]
            self.show_message("First analyze a URL")
            return

        try:
            self.cookie_manager.load_cookies()
        except Exception as e:
            self.show_message(str(e))
            return

        self.start_download_button.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.cancel_button.setEnabled(True)
        self.paused = False
        
        current_text = self.quality_selector.currentText()
        quality_key = next((key for key, label in self.quality_labels.items() if label == current_text), 'standard')
        
        self.download_thread = DownloadThread(
            self,
            quality_key,
            self.download_lyrics_checkbox.isChecked(),
            self.songs,
            self.content_name,
            self.type_,
            self.download_dir,
            self.cookie_manager
        )
        self.download_thread.sig_update_total.connect(self.update_total_progress)
        self.download_thread.sig_update_file.connect(self.update_file_progress)
        self.download_thread.sig_update_speed.connect(self.update_speed)
        self.download_thread.sig_show_message.connect(self.show_message)
        self.download_thread.sig_finished.connect(self.on_download_finished)
        self.download_thread.start()

    def update_total_progress(self, current, total):
        tr = self.translations[self.language]
        self.total_progress_text.setText(f"{tr['total_progress_label']}: {current}/{total}")
        self.total_progress.setValue(int((current / total) * 100) if total > 0 else 0)

    def update_file_progress(self, value, song):
        tr = self.translations[self.language]
        self.file_progress.setValue(int(value))
        self.file_progress_text.setText(f"{tr['file_progress_label']}: {int(value)}% ({song})")

    def update_speed(self, speed):
        tr = self.translations[self.language]
        self.speed_text.setText(f"{tr['speed_label']}: {speed:.2f} KB/s")

    def on_download_finished(self, success):
        self.start_download_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.resume_button.setEnabled(False)
        self.cancel_button.setEnabled(False)
        if success:
            tr = self.translations[self.language]
            type_display = tr[f"{self.type_}_type"]
            
            if self.content_name:
                msg = f"{type_display} '{self.content_name}' {tr['download_complete']}"
            else:
                song = self.songs[0]
                msg = f"{type_display} '{song['name']} - {song['artists']}' {tr['download_complete']}"
            
            msg_box = QMessageBox(self)
            msg_box.setText(msg)
            open_button = msg_box.addButton(tr['open_folder'], QMessageBox.ButtonRole.ActionRole)
            msg_box.addButton(QMessageBox.StandardButton.Ok)
            msg_box.exec()
            if msg_box.clickedButton() == open_button:
                dest_folder = os.path.join(self.download_dir, self.content_name) if self.content_name else self.download_dir
                dest_folder = os.path.normpath(dest_folder)
                subprocess.Popen(f'explorer "{dest_folder}"')
        else:
            if self.content_name:
                dest_folder = os.path.join(self.download_dir, self.content_name)
                if os.path.exists(dest_folder) and not os.listdir(dest_folder):
                    os.rmdir(dest_folder)
        self.download_thread = None

    def pause_download(self):
        if self.download_thread:
            self.download_thread.paused = True
        self.pause_button.setEnabled(False)
        self.resume_button.setEnabled(True)
        logging.info("Download paused by user")

    def resume_download(self):
        if self.download_thread:
            self.download_thread.paused = False
        self.pause_button.setEnabled(True)
        self.resume_button.setEnabled(False)
        logging.info("Download resumed")

    def cancel_download(self):
        if self.download_thread:
            self.download_thread.cancelled = True
        self.songs = []
        self.reset_progresses()
        self.start_download_button.setEnabled(False)
        self.pause_button.setEnabled(False)
        self.resume_button.setEnabled(False)
        self.cancel_button.setEnabled(False)
        if self.content_name:
            dest_folder = os.path.join(self.download_dir, self.content_name)
            if os.path.exists(dest_folder) and not os.listdir(dest_folder):
                os.rmdir(dest_folder)
        self.download_thread = None
        logging.info("Download cancelled by user")

    def reset_progresses(self):
        self.total_progress.setValue(0)
        self.file_progress.setValue(0)
        tr = self.translations[self.language]
        self.total_progress_text.setText(f"{tr['total_progress_label']}: 0/0")
        self.file_progress_text.setText(f"{tr['file_progress_label']}: 0%")
        self.speed_text.setText(f"{tr['speed_label']}: 0 KB/s")

def resource_path(relative_path):
    """Gets the absolute path to the resource, works both in development and in the packaged exe."""
    try:
        # PyInstaller creates a temporary folder and stores the path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource_path('assets/img/icon.ico'))) # Set global icon for taskbar and title
    main_window = MusicDownloaderApp()
    main_window.show()
    sys.exit(app.exec())