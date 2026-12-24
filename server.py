#!/usr/bin/env python3
"""Bas Akor Yürüyüşü yerel web sunucusu ve akor arama servisi."""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from html import unescape
import base64
import json
import os
from pathlib import Path
import re
import threading
import urllib.parse
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent
SONGS_FILE = ROOT_DIR / "songs.json"
SONGS_LOCK = threading.Lock()
DEFAULT_SONGS = [
    {"id": "ex-1", "title": "Örnek: Em - D - C - Am", "chords": ["Em", "D", "C", "Am"], "lyrics": ""},
    {"id": "ex-2", "title": "Örnek: Cm - Fm - G - Cm", "chords": ["Cm", "Fm", "G"], "lyrics": ""},
]
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)
CHORD_TOKEN_RE = re.compile(
    r"^[A-G][#♯b♭]?(?:maj7|m7b5|m7|m6|dim7|dim|aug|sus2|sus4|add9|m|7|6|5|9)?(?:/[A-G][#♯b♭]?)?$"
)


def fetch_url(url: str, timeout: int = 8) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def strip_html(raw_html: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", "\n", raw_html)
    cleaned = re.sub(r"(?i)<br\s*/?>", "\n", cleaned)
    cleaned = re.sub(r"(?i)</(p|div|li|h[1-6]|tr|pre)>", "\n", cleaned)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = unescape(cleaned)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def extract_chords_from_text(text: str) -> list[str]:
    seen: set[str] = set()
    found: list[str] = []
    for line in text.splitlines():
        words = line.strip().split()
        if not words:
            continue
        line_chords = []
        for w in words:
            token = w.strip("(),.;:!?[]")
            if token and CHORD_TOKEN_RE.match(token):
                line_chords.append(token)
        if line_chords and len(line_chords) / len(words) >= 0.5:
            for c in line_chords:
                if c not in seen:
                    seen.add(c)
                    found.append(c)
    return found


TR_MAP = str.maketrans("ıİçÇüÜöÖğĞşŞ", "iiccuuooggss")


def to_slug(text: str) -> str:
    s = text.translate(TR_MAP).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def search_repertuarim_urls(query: str) -> list[str]:
    slug = to_slug(query)
    if not slug:
        return []
    words = [w for w in slug.split("-") if len(w) >= 2]
    candidates: list[str] = []
    search_slugs = [slug]
    # Eğer "sanatci - sarki" gibiyse sadece son kelimelerle de dene
    if len(words) >= 3:
        search_slugs.append("-".join(words[1:]))

    seen: set[str] = set()
    for s_slug in search_slugs:
        try:
            page = fetch_url(f"https://www.repertuarim.com/ara/{s_slug}/", timeout=8)
        except Exception:
            continue
        # Yalnızca gerçek arama sonuçları bloğunu al (yan menüdeki popüler şarkıları hariç tut)
        blk = re.search(r'(?is)<div class="list-list[^"]*">(.*?)</ul>', page)
        if not blk:
            continue
        links = re.findall(r'href=["\'](https://www\.repertuarim\.com/akor/[^"\']+)["\']', blk.group(1))
        for ln in links:
            if ln not in seen:
                seen.add(ln)
                candidates.append(ln)

    # Sorgu kelimeleriyle en çok eşleşenleri öne al
    scored: list[tuple[int, str]] = []
    for ln in candidates:
        low = ln.lower()
        score = sum(1 for w in words if w in low)
        scored.append((score, ln))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [ln for _, ln in scored[:6]]


def search_duckduckgo_urls(query: str) -> list[str]:
    try:
        search_q = f"{query} akor"
        url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus(search_q)
        page = fetch_url(url, timeout=8)
        raw_links = re.findall(r'uddg=([^"&]+)', page)
        urls: list[str] = []
        for link in raw_links:
            decoded = urllib.parse.unquote(link)
            if decoded.startswith("http") and "duckduckgo.com" not in decoded:
                urls.append(decoded)
        return urls[:6]
    except Exception:
        return []


def find_song_chords(query: str) -> dict:
    urls = search_repertuarim_urls(query)
    if not urls:
        urls = search_duckduckgo_urls(query)
    if not urls:
        return {"error": "Aramada uygun akor sayfası bulunamadı. Şarkı sözü+akor metnini yapıştırarak ayıklayabilirsiniz."}

    for url in urls:
        try:
            page_html = fetch_url(url, timeout=8)
        except Exception:
            continue
        title_match = re.search(r"(?is)<title>(.*?)</title>", page_html)
        raw_title = unescape(title_match.group(1)).strip() if title_match else query
        clean_title = re.split(r"\s*[|•]\s*|\s+akor\b", raw_title, maxsplit=1, flags=re.I)[0].strip() or query

        pre_match = re.search(r"(?is)<pre[^>]*>(.*?)</pre>", page_html)
        text = strip_html(pre_match.group(1)) if pre_match else strip_html(page_html)
        chords = extract_chords_from_text(text)
        if len(chords) >= 2:
            snippet_lines = text.splitlines()[:120]
            return {
                "title": clean_title,
                "chords": chords,
                "lyrics": "\n".join(snippet_lines),
                "source": urllib.parse.urlparse(url).netloc,
            }

    return {"error": "Sayfalar tarandı ancak net akor dizilimi çıkarılamadı. Söz/akor metnini yapıştırabilirsiniz."}


def search_youtube_ids(query: str) -> list[str]:
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
    page = fetch_url(url, timeout=8)
    ids = list(dict.fromkeys(re.findall(r'"videoId":"([a-zA-Z0-9_-]{11})"', page)))
    return ids[:5]


def fetch_lyrics_lrclib(query: str) -> dict:
    url = "https://lrclib.net/api/search?q=" + urllib.parse.quote_plus(query)
    req = urllib.request.Request(url, headers={"User-Agent": "BasAkorYuruyusu/1.9"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        items = json.loads(resp.read().decode("utf-8", errors="replace"))
    for item in items:
        plain = (item.get("plainLyrics") or "").strip()
        if not plain and item.get("syncedLyrics"):
            plain = re.sub(r"\[\d{2}:\d{2}\.\d{2,3}\]\s*", "", item["syncedLyrics"]).strip()
        if plain:
            artist = (item.get("artistName") or "").strip()
            track = (item.get("trackName") or "").strip()
            title = f"{artist} - {track}".strip(" -") or query
            return {"title": title, "lyrics": plain, "source": "lrclib.net"}
    return {"error": "Söz bulunamadı."}


def load_songs_file() -> list[dict]:
    if not SONGS_FILE.exists():
        return list(DEFAULT_SONGS)
    try:
        data = json.loads(SONGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else list(DEFAULT_SONGS)
    except Exception:
        return list(DEFAULT_SONGS)


def save_songs_file(songs: list[dict]) -> None:
    SONGS_FILE.write_text(json.dumps(songs, ensure_ascii=False, indent=2), encoding="utf-8")


class AppHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT_DIR), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.endswith("/api/search"):
            params = urllib.parse.parse_qs(parsed.query)
            q = (params.get("q") or [""])[0].strip()
            if not q:
                self._send_json(400, {"error": "Şarkı adı boş olamaz."})
                return
            try:
                result = find_song_chords(q)
                status = 200 if "chords" in result else 404
                self._send_json(status, result)
            except Exception as exc:
                self._send_json(502, {"error": f"Akor araması sırasında bağlantı hatası: {exc}"})
            return
        if parsed.path.endswith("/api/yt"):
            params = urllib.parse.parse_qs(parsed.query)
            q = (params.get("q") or [""])[0].strip()
            if not q:
                self._send_json(400, {"error": "Şarkı adı boş olamaz."})
                return
            try:
                ids = search_youtube_ids(q)
                if not ids:
                    self._send_json(404, {"error": "YouTube'da uygun video bulunamadı."})
                    return
                self._send_json(200, {"ids": ids, "query": q})
            except Exception as exc:
                self._send_json(502, {"error": f"YouTube araması başarısız: {exc}"})
            return
        if parsed.path.endswith("/api/lyrics"):
            params = urllib.parse.parse_qs(parsed.query)
            q = (params.get("q") or [""])[0].strip()
            if not q:
                self._send_json(400, {"error": "Şarkı adı boş olamaz."})
                return
            try:
                result = fetch_lyrics_lrclib(q)
                status = 200 if "lyrics" in result else 404
                self._send_json(status, result)
            except Exception as exc:
                self._send_json(502, {"error": f"Söz araması başarısız: {exc}"})
            return
        if parsed.path.endswith("/api/songs"):
            with SONGS_LOCK:
                self._send_json(200, {"songs": load_songs_file()})
            return
        if parsed.path.endswith("/favicon.ico") or parsed.path.endswith("/favicon.png"):
            html = (ROOT_DIR / "index.html").read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"data:image/png;base64,([A-Za-z0-9+/=]+)", html)
            if m:
                data = base64.b64decode(m.group(1))
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(data)
                return
        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if not parsed.path.endswith("/api/songs"):
            self._send_json(404, {"error": "Bilinmeyen uç"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            payload = json.loads(raw) if raw else {}
        except Exception as exc:
            self._send_json(400, {"error": f"Geçersiz JSON: {exc}"})
            return
        incoming = payload.get("songs") if isinstance(payload.get("songs"), list) else ([payload.get("song")] if isinstance(payload.get("song"), dict) else [])
        with SONGS_LOCK:
            current = load_songs_file()
            by_id = {s.get("id"): s for s in current if s.get("id")}
            for item in incoming:
                sid = item.get("id")
                if sid and sid not in by_id:
                    current.insert(0, item)
                    by_id[sid] = item
                elif sid:
                    by_id[sid].update(item)
            save_songs_file(current)
            self._send_json(200, {"songs": current})

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        if not parsed.path.endswith("/api/songs"):
            self._send_json(404, {"error": "Bilinmeyen uç"})
            return
        params = urllib.parse.parse_qs(parsed.query)
        sid = (params.get("id") or [""])[0].strip()
        if not sid:
            self._send_json(400, {"error": "Şarkı id gerekli"})
            return
        with SONGS_LOCK:
            current = [s for s in load_songs_file() if s.get("id") != sid]
            save_songs_file(current)
            self._send_json(200, {"songs": current})

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    print(f"Bas Akor Yürüyüşü sunucusu çalışıyor: http://127.0.0.1:{port}")
    server.serve_forever()
