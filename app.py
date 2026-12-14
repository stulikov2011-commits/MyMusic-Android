import base64, ctypes, json, os, re, threading, time, webbrowser
from pathlib import Path
import requests, keyring, webview, yt_dlp
from yandex_music import Client

HOME = Path(os.getenv("APPDATA", Path.home())) / "Splav"; HOME.mkdir(exist_ok=True)
MUSIC = Path.home() / "Music" / "MyMusic"; OLD = MUSIC.with_name("Splav")
if OLD.exists() and not MUSIC.exists(): OLD.rename(MUSIC)
MUSIC.mkdir(parents=True, exist_ok=True)
DB = HOME / "likes.json"

def ydl(**kw):
    return yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "socket_timeout": 15, **kw})

def ya_track(t):
    a = t.artists[0] if t.artists else None
    return {"src": "ya", "id": str(t.track_id), "title": t.title, "artist": ", ".join(t.artists_name()),
            "aid": a.id if a else None, "dur": (t.duration_ms or 0) / 1000,
            "cover": "https://" + t.cover_uri.replace("%%", "400x400") if t.cover_uri else ""}

def words(x):
    return set(re.findall(r"\w+", re.sub(r"[\(\[](feat|ft|prod)[^\)\]]*[\)\]]", "", x.lower().replace("ё", "е"))))

BAD = words("remix sped speed slowed reverb nightcore cover instrumental karaoke live минус ремикс кавер")

def match(t, found):
    name, ok = words(t["title"]), []
    for e in found:
        title = words(e["title"]); all_ = title | words(e["user"]["username"])
        if (e.get("policy") not in ("SNIP", "BLOCK") and name <= all_ and not (title & BAD) - name
                and any(words(a) <= all_ for a in t["artist"].split(", "))
                and abs(e["duration"] / 1000 - t["dur"]) <= 6):
            ok.append(e)
    if not ok: return None
    e = max(ok, key=lambda e: e.get("playback_count") or 0)
    return {"src": "sc", "id": str(e["id"]), "title": e["title"], "artist": e["user"]["username"], "url": e["permalink_url"],
            "dur": e["duration"] / 1000, "cover": (e.get("artwork_url") or "").replace("-large", "-t500x500")}

class Api:
    def __init__(self):
        self._ya = None
        self._lock = threading.Lock()

    def _client(self):
        if not self._ya:
            token = keyring.get_password("splav", "yandex")
            if not token: raise RuntimeError("Войдите в Яндекс (кнопка слева)")
            self._ya = Client(token).init()
        return self._ya

    def login(self):
        def on_code(c):
            webview.windows[0].evaluate_js(f"showCode({json.dumps(c.user_code)},{json.dumps(c.verification_url)})")
        token = Client().device_auth(on_code=on_code, timeout=300)
        keyring.set_password("splav", "yandex", token.access_token)
        self._ya = None
        return self._client().me.account.display_name

    def open_url(self, url):
        webbrowser.open(url)

    def wave(self, last=None, st="user:onyourwave"):
        c = self._client()
        r = c.rotor_station_tracks(st, queue=last)
        if not last:
            c.rotor_station_feedback_radio_started(st, "web-user-onyourwave", batch_id=r.batch_id)
        return [dict(ya_track(x.track), batch=r.batch_id, st=st) for x in r.sequence if x.track]

    def stations(self):
        ids = [(x.station.id, x.station.name) for x in self._client().rotor_stations_list()]
        return [{"id": f"{i.type}:{i.tag}", "type": i.type, "name": n} for i, n in ids]

    def feedback(self, kind, t, sec=0):
        c, st, b = self._client(), t["st"], t["batch"]
        if kind == "start": c.rotor_station_feedback_track_started(st, t["id"], batch_id=b)
        elif kind == "finish": c.rotor_station_feedback_track_finished(st, t["id"], sec, batch_id=b)
        else: c.rotor_station_feedback_skip(st, t["id"], sec, batch_id=b)

    def search(self, q, src):
        if src == "ya":
            r = self._client().search(q, type_="track")
            return [ya_track(t) for t in (r.tracks.results if r and r.tracks else [])[:20]]
        if src == "local":
            return [t for t in self.local() if q.lower() in t["title"].lower()]
        with ydl(ignoreerrors=True) as y:
            info = y.extract_info(f"scsearch8:{q}", download=False)
        return [{"src": "sc", "id": str(e["id"]), "title": e.get("title", ""), "artist": e.get("uploader", ""),
                 "url": e["webpage_url"], "dur": e.get("duration") or 0, "cover": e.get("thumbnail") or ""}
                for e in (info or {}).get("entries", []) if e]

    def stream(self, t):
        key, now = (t["src"], t["id"]), time.time()
        hit = self.__dict__.setdefault("_cache", {}).get(key)
        if hit and now - hit[0] < 600: return hit[1]
        r = self._stream(t)
        if t["src"] != "local": self._cache[key] = (now, r)
        return r

    def lyrics(self, t):
        def yandex(tid):
            try: return self._client().tracks_lyrics(tid.split(":")[0], format_="LRC").fetch_lyrics()
            except Exception: return None
        q = t["title"] if " - " in t["title"] else t["artist"].split(", ")[0] + " " + t["title"]
        lrc, plain = yandex(t["id"]) if t["src"] == "ya" else None, ""
        if not lrc:
            try:
                for x in requests.get("https://lrclib.net/api/search", params={"q": q}, timeout=8).json():
                    if abs((x.get("duration") or 0) - t["dur"]) <= 3 and words(x["trackName"]) & words(t["title"]):
                        lrc, plain = x.get("syncedLyrics"), x.get("plainLyrics") or plain
                        if lrc: break
            except Exception: pass
        if not lrc and t["src"] == "sc":
            try:
                for y in self.search(q, "ya")[:5]:
                    if abs(y["dur"] - t["dur"]) <= 3 and words(y["title"]) & words(t["title"]):
                        lrc = yandex(y["id"])
                        if lrc: break
            except Exception: pass
        lines = [[int(m) * 60 + float(sec), text.strip()] for m, sec, text in re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)", lrc or "")]
        return {"lines": lines, "plain": plain}

    def _stream(self, t):
        if t["src"] == "local":
            data = (MUSIC / t["id"]).read_bytes()
            return {"url": "data:audio/*;base64," + base64.b64encode(data).decode()}
        if t["src"] == "ya":
            infos = self._client().tracks_download_info(t["id"])
            best = max(infos, key=lambda i: (not i.preview, i.bitrate_in_kbps))
            return {"url": best.get_direct_link(), "q": f"{best.codec} {best.bitrate_in_kbps} кбит/с" + (" (превью, нужен Плюс)" if best.preview else "")}
        with ydl() as y:
            fs = y.extract_info(t["url"], download=False)["formats"]
        fs = [f for f in fs if f.get("format_id") != "download"]
        f = max(fs, key=lambda f: ("preview" not in f["format_id"], f.get("abr") or 0, f.get("protocol", "").startswith("http")))
        return {"url": f["url"], "hls": "m3u8" in f.get("protocol", ""), "q": f"{f.get('ext')} {int(f.get('abr') or 0)} кбит/с"}

    def download(self, t):
        if t["src"] != "sc": return "Скачивание доступно только для треков SoundCloud, где его разрешил автор"
        try:
            with ydl(format="download", outtmpl=str(MUSIC / "%(title)s.%(ext)s"), windowsfilenames=True) as y:
                y.download([t["url"]])
        except yt_dlp.utils.DownloadError:
            return "Не скачано: автор не разрешил или нет связи"
        return f"Сохранено в {MUSIC}"

    def local(self):
        return [{"src": "local", "id": p.name, "title": p.stem, "artist": "Файл на компьютере", "dur": 0, "cover": ""}
                for p in MUSIC.iterdir() if p.suffix.lower() in (".mp3", ".flac", ".m4a", ".wav", ".ogg", ".opus")]

    def library(self):
        return json.loads(DB.read_text("utf-8")) if DB.exists() else {"tracks": [], "artists": []}

    def toggle(self, kind, item):
        with self._lock:
            db = self.library()
            key = (lambda x: (x["src"], x["id"])) if kind == "tracks" else (lambda x: (x["src"], x["artist"]))
            found = [x for x in db[kind] if key(x) == key(item)]
            if found: db[kind].remove(found[0])
            else: db[kind].insert(0, item)
            DB.write_text(json.dumps(db, ensure_ascii=False), "utf-8")
        if item["src"] == "ya":
            op = "remove" if found else "add"
            oid = item["id"] if kind == "tracks" else item["aid"]
            getattr(self._client(), f"users_likes_{kind}_{op}")(oid)
        return db

    def _full(self, ids):
        c = self._client()
        return [ya_track(t) for i in range(0, len(ids), 500) for t in c.tracks(ids[i:i + 500])]

    def convert(self):
        todo = [t for t in self.library()["tracks"] if t["src"] == "ya" and not t.get("nomatch")]
        found = {}
        with ydl() as y:
            ie = y.get_info_extractor("Soundcloud"); ie.initialize()
            for t in todo[:5]:
                q = t["artist"].split(", ")[0] + " " + t["title"]
                r = ie._call_api(ie._API_V2_BASE + "search/tracks", q, query={"q": q, "limit": 15})
                found[t["id"]] = match(t, r["collection"])
        with self._lock:
            db = self.library(); out = []; have = {x["id"] for x in db["tracks"] if x["src"] == "sc"}
            for t in db["tracks"]:
                if t["src"] == "ya" and t["id"] in found:
                    m = found[t["id"]]
                    if not m: out.append(dict(t, nomatch=True)); continue
                    db.setdefault("replaced", {})[t["id"]] = m
                    if m["id"] not in have: out.append(m); have.add(m["id"])
                else: out.append(t)
            db["tracks"] = out
            DB.write_text(json.dumps(db, ensure_ascii=False), "utf-8")
        return {"db": db, "left": max(len(todo) - 5, 0), "found": sum(1 for m in found.values() if m)}

    def restore(self):
        with self._lock:
            db = self.library(); ids = {m["id"] for m in db.pop("replaced", {}).values()}
            db["tracks"] = [t for t in db["tracks"] if not (t["src"] == "sc" and t["id"] in ids)]
            DB.write_text(json.dumps(db, ensure_ascii=False), "utf-8")
        return self.sync()

    def sync(self):
        if not keyring.get_password("splav", "yandex"): return self.library()
        c = self._client()
        tracks = self._full([t.track_id for t in (c.users_likes_tracks() or [])])
        arts = [{"src": "ya", "artist": x.artist.name, "aid": x.artist.id} for x in c.users_likes_artists() if x.artist]
        with self._lock:
            db = self.library()
            rp = db.get("replaced", {}); cur = {t["id"]: t for t in db["tracks"] if t["src"] == "sc"}
            merged = [cur.pop((rp[t["id"]] or {}).get("id"), None) if t["id"] in rp else t for t in tracks]
            db["tracks"] = [t for t in merged if t] + list(cur.values())
            db["artists"] = arts + [a for a in db["artists"] if a["src"] != "ya"]
            DB.write_text(json.dumps(db, ensure_ascii=False), "utf-8")
        return db

    def playlists(self):
        return [{"kind": p.kind, "title": p.title, "count": p.track_count} for p in self._client().users_playlists_list()]

    def playlist(self, kind):
        return self._full([t.track_id for t in self._client().users_playlists(kind).tracks])

