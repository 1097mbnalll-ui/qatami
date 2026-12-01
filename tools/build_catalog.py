#!/usr/bin/env python3
"""Build the app's catalog.json from the «نبأ عظيم» website data.

The site keeps every recording in a JSON block inside index.html:
    <script type="application/json" id="qdata">[ ...collections... ]</script>
This script reads that block, cleans it, and writes a smaller, typed catalog
for the iPhone app: short Arabic titles, surah numbers, chapters, absolute URLs.

Usage:
    python3 tools/build_catalog.py <path-or-url-of-index.html> [output.json]

Default output: NabaAzim/Resources/catalog.json
The site is only a data source: nothing else from it is used.
"""
import datetime
import json
import os
import re
import sys
import urllib.request

SITE = "https://nasser-qatami.github.io/qatami/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(ROOT, "NabaAzim", "Resources", "catalog.json")

AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
EN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
AUDIO_EXT = (".mp3", ".m4a", ".mp4", ".aac", ".ogg")
WEEKDAYS = ["السبت", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"]
PRAYERS = {"فجر": "الفجر", "مغرب": "المغرب", "عشاء": "العشاء"}
HIJRI_MONTHS = ["محرم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة",
                "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة", "ذو الحجة"]


def ar(n):
    return str(n).translate(AR_DIGITS)


def norm(s):
    """Arabic normalisation for matching only (never for display)."""
    s = re.sub("[ً-ٰٟۖ-ۭـ]", "", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ٱ", "ا")
    s = s.replace("ى", "ي").replace("ة", "ه")
    return s


def load_html(src):
    if re.match(r"https?://", src):
        with urllib.request.urlopen(src, timeout=60) as r:
            return r.read().decode("utf-8")
    with open(src, encoding="utf-8") as f:
        return f.read()


def surah_names(html):
    m = re.search(r'const NAMES = "([^"]+)"', html)
    if not m:
        sys.exit("Could not find the surah names in index.html")
    names = m.group(1).split("،")
    if len(names) != 114:
        sys.exit(f"Expected 114 surah names, found {len(names)}")
    return names


def build_matchers(names):
    """Patterns to find surah names inside free text.

    Short names (ص، ق، طه، يس) and names that are also common words
    (الحج، النور، الفتح، الملك…) only count after «سورة/سورتي/سورتا»
    or inside a «الليلة ٢٧: …» list, to avoid false hits.
    """
    common = {"الحج", "النور", "الفتح", "الملك", "النصر", "الفجر", "العصر", "الليل", "الضحى",
              "القدر", "الناس", "الفلق", "الروم", "الجن", "الحديد", "القلم", "الحشر", "النجم",
              "القمر", "الطور", "الشمس", "الدخان", "الرحمن", "التوبة", "الماعون", "الكوثر"}
    out = []
    for i, name in enumerate(names, start=1):
        n = norm(name)
        strict = len(n) <= 3 or name in common
        out.append((i, name, n, strict))
    # longest first so «آل عمران» wins over shorter overlaps
    out.sort(key=lambda t: -len(t[2]))
    return out


def surahs_in_text(text, matchers):
    t = norm(text)
    # «صلاة الفجر» is the prayer, not Surat al-Fajr
    t = re.sub(r"صلاه\s+(ال)?(فجر|مغرب|عشاء)", " ", t)
    t = re.sub(r"(ال)?(فجريه|عشائيه|مغربيه)", " ", t)
    t = re.sub(r"(ال)?فجر\s+(" + "|".join(norm(w) for w in WEEKDAYS + ["الأثنين"]) + ")", " ", t)
    # «الجمعة» is usually the weekday; it is the surah only after «سورة»
    t = re.sub(r"(?<!سوره )الجمعه", " ", t)
    found = []
    # explicit lists: «سورة X»، «سورتا X و Y»، or after a colon «الليلة ٢٧: X، Y»
    zones = re.findall(r"(?:سوره|سورتا|سورتي)\s+([^–\-|()]+)", t)
    zones += re.findall(r":\s*([^–\-|()]+)", t)
    zone_text = " ، ".join(zones)
    for i, name, n, strict in matchers:
        hay = zone_text if strict else t
        if re.search(rf"(?<![\w]){re.escape(n)}(?![\w])", hay):
            pos = hay.find(n)
            found.append((pos if hay is t else pos + 10_000, i))
    # keep text order, unique
    seen, result = set(), []
    for _, i in sorted(found):
        if i not in seen:
            seen.add(i)
            result.append(i)
    return result


def chapter_surah(label, matchers):
    if "دعاء" in label:
        return None
    clean = re.sub(r"^(تتمة|فواتح|خواتيم|مطلع|من)\s+", "", label.strip())
    clean = re.sub(r"^سورة\s+", "", clean)
    n = norm(clean)
    for i, name, nn, _ in matchers:
        if n == nn:
            return i
    return None


def join_ar(items):
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) <= 3:
        return "، ".join(items[:-1]) + " و" + items[-1]
    return f"من {items[0]} إلى {items[-1]}"


JUNK = [
    r"للشيخ\s+ناصر\s+القطامي", r"الشيخ\s+ناصر\s+القطامي", r"ناصر\s+القطامي", r"بصوت",
    r"للشيخ", r"\(\s*مرئي\s*\)", r"\bتلاوة\b\s*(?=$)",
]


def clean_title(title):
    s = title
    for j in JUNK:
        s = re.sub(j, " ", s)
    s = re.sub(r"\d{1,2}\s*[-/]\s*\d{1,2}\s*[-/]\s*\d{4}\s*هـ?", " ", s)   # 12-1-1442هـ
    s = re.sub(r"(من\s+)?رمضان\s+\d{4}\s*هـ?", " ", s)
    s = re.sub(r"\b\d{4}\s*هـ\b", " ", s)
    s = s.translate(AR_DIGITS)
    s = re.sub(r"(من\s+)?رمضان\s+[٠-٩]{4}\s*هـ?", " ", s)
    s = re.sub(r"[٠-٩]{4}\s*هـ", " ", s)
    s = re.sub(r"^(فروض|رمضان|تسجيلات)\s+[٠-٩]{4}\s+", "", s)
    s = re.sub(r"\(\s*([^()]*?)\s*\)", lambda m: f"({m.group(1)})" if m.group(1) else "", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"^[\s\-–|،:]+|[\s\-–|،:]+$", "", s)
    s = re.sub(r"\s*[–\-|]\s*$", "", s)
    return s.strip() or title.strip()


# Words that start the uploader's praise after the actual ayah/surah in many titles
# («ومن يعش عن ذكر الرحمن عشائية مؤثرة بمقام الصبا»). The app shows only the part before them.
DESCRIPTORS = ["عشائية", "فجرية", "بترتيل", "ترتيل", "تراتيل", "بمقام", "بنبرة", "تلاوة", "خاشعة",
               "مؤثرة", "باكية", "خطاب", "من أخشع", "يحبرها", "تفوق", "بالأداء", "بأداء", "صلاة",
               "يلامس", "تخشع", "الشهير", "بهذا", "يستفتح", "يتألق", "عذبة", "رائعة", "روحاني"]


def short_title(title):
    s = clean_title(title)
    s = re.sub("|".join(WEEKDAYS + ["الأثنين"]) + r"\s*$", "", s).strip()
    words = s.split()
    for i, w in enumerate(words):
        if any(w.startswith(d.split()[0]) for d in DESCRIPTORS) and i >= 2:
            s = " ".join(words[:i])
            break
    return s.strip(" -–،") or clean_title(title)


def part_of(title):
    t = title
    has_t = "تراويح" in t
    has_q = "تهجد" in t or "قيام" in t
    if has_t and has_q:
        return None
    if has_q:
        return "التهجد"
    if has_t:
        return "التراويح"
    return None


def weekday_in(title):
    for w in WEEKDAYS:
        if w in title:
            return w
    return None


def kind_of(col):
    k = col.get("kind")
    title = col.get("title", "")
    cats = {t.get("cat") for t in col.get("tracks", [])}
    if k == "ليالٍ":
        return "ramadan"
    if k == "إصدارات":
        return "release"
    if title.startswith("فروض") or title.startswith("فجريات") or cats == {"fard"}:
        return "fard"
    if title.startswith("رمضان") and all(t.get("surah") for t in col["tracks"]):
        return "mushaf"
    return "misc"


def absolute(url):
    if re.match(r"https?://", url):
        return url
    return SITE + url.lstrip("./")


def build(html):
    data = json.loads(re.search(r'<script type="application/json" id="qdata">(.*?)</script>',
                                html, re.S).group(1))
    names = surah_names(html)
    matchers = build_matchers(names)
    collections, skipped = [], []

    for col in data:
        kind = kind_of(col)
        year = col.get("year")
        tracks = []
        for t in col.get("tracks", []):
            url = t.get("url", "")
            yt = t.get("yt")
            if yt:
                # Exists only on YouTube: the app plays it in YouTube's embedded player.
                url = f"https://www.youtube.com/watch?v={yt}"
            elif not url or "youtube" in url or "youtu.be" in url or not url.lower().split("?")[0].endswith(AUDIO_EXT):
                skipped.append(f"{col['id']}/{t['id']}: {url[:60]}")
                continue
            raw = t.get("title", "")
            chapters = []
            for c in t.get("idx") or []:
                label = c[1]
                chapters.append({
                    "start": int(c[0]),
                    "title": (names[chapter_surah(label, matchers) - 1] if chapter_surah(label, matchers)
                              else ("الدعاء" if "دعاء" in label else label)),
                    "surah": chapter_surah(label, matchers),
                    "approximate": len(c) > 2,
                })
            surahs = [c["surah"] for c in chapters if c["surah"]]
            if not surahs and t.get("surah"):
                surahs = [t["surah"]]
            if not surahs:
                surahs = surahs_in_text(raw, matchers)
            surahs = list(dict.fromkeys(surahs))
            surah_text = join_ar([names[i - 1] for i in surahs])

            night = t.get("night")
            prayer = t.get("prayer")
            date = t.get("date")
            item = {
                "id": f"{col['id']}.{t['id']}",
                "url": absolute(url),
                "duration": int(t.get("d") or 0),
                "surahs": surahs,
            }
            if night:
                item["night"] = night
                if t.get("nightTo"):
                    item["nightTo"] = t["nightTo"]
                    item["title"] = f"الليالي {ar(night)}–{ar(t['nightTo'])}"
                else:
                    item["title"] = f"الليلة {ar(night)}"
                p = part_of(raw)
                if p:
                    item["part"] = p
                item["subtitle"] = surah_text or ("من يوتيوب" if yt and re.fullmatch(r"الليلة\s+[٠-٩0-9]+", raw.strip()) else clean_title(raw))
            elif prayer or date:
                if prayer:
                    item["prayer"] = PRAYERS.get(prayer, prayer)
                if date:
                    item["hijriDay"], item["hijriMonth"] = int(date[0]), int(date[1])
                item["title"] = ("سورة " + surah_text) if len(surahs) == 1 else (surah_text or short_title(raw))
                if re.match(r"^(صلاة|تلاوة|فجرية|عشائية)", item["title"]) and date:
                    item["title"] = f"{PRAYERS.get(prayer, prayer) or 'صلاة'} {ar(date[0])} {HIJRI_MONTHS[int(date[1]) - 1]}"
                when = " ".join(x for x in [PRAYERS.get(prayer, prayer) if prayer else None, weekday_in(raw)] if x)
                if when:
                    item["subtitle"] = when
            else:
                item["title"] = clean_title(raw)
                if surah_text and surah_text not in item["title"]:
                    item["subtitle"] = surah_text
            if t.get("year"):
                item["year"] = t["year"]
            if chapters:
                item["chapters"] = chapters
            if yt:
                item["youtubeID"] = yt
            elif t.get("v"):
                item["videoURL"] = t["v"]
            if not yt and (t.get("vid") or url.lower().endswith(".mp4")):
                item["isVideo"] = True
            tracks.append(item)

        if not tracks:
            continue
        out = {
            "id": col["id"],
            "kind": kind,
            "title": col.get("title", "").translate(AR_DIGITS).replace("١٤24", "١٤٢٤"),
            "tracks": tracks,
        }
        if year:
            out["year"] = year
        if col.get("desc"):
            out["summary"] = col["desc"]
        src = col.get("src") or {}
        if src.get("name"):
            out["sourceName"] = src["name"]
        if src.get("url"):
            out["sourceURL"] = src["url"]
        collections.append(out)

    kind_order = {"ramadan": 0, "fard": 1, "release": 2, "mushaf": 3, "misc": 4}
    collections.sort(key=lambda c: (kind_order[c["kind"]], -(c.get("year") or 0), c["id"]))
    catalog = {
        "version": 1,
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": SITE,
        "surahNames": names,
        "surahAyat": [int(x) for x in re.search(r"const AYAT = \[([^\]]+)\]", html).group(1).split(",")],
        "madani": sorted(int(x) for x in re.search(r"const MADANI = new Set\(\[([^\]]+)\]\)", html).group(1).split(",")),
        "collections": collections,
    }
    return catalog, skipped


def build_nafahat(reels, track_ids):
    """«نفحات»: short clips with word timings and التفسير الميسر, from the site's reels.json."""
    out = []
    for r in reels:
        if r.get("video"):
            continue  # video clips are not part of the audio app
        track_id = (r.get("key") or "").replace(":", ".")
        out.append({
            "id": r["k"],
            "surah": r["surah"],
            "range": r["range"],
            "source": r.get("src", "").translate(AR_DIGITS),
            "duration": round(float(r.get("dur") or 0), 2),
            "audioURL": absolute(r.get("aud") or f"audio/reels/{r['k']}.mp3"),
            "trackID": track_id if track_id in track_ids else None,
            "offset": round(float(r.get("off") or 0), 2),
            "added": r.get("add"),
            "ayat": [{
                "number": a["n"],
                "start": a["t"],
                "text": a["text"],
                "words": a.get("w") or [],
                "tafsir": a.get("tf") or "",
            } for a in r["ay"]],
        })
    out.sort(key=lambda x: x.get("added") or "", reverse=True)
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUT
    catalog, skipped = build(load_html(sys.argv[1]))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, separators=(",", ":"))
    n = sum(len(c["tracks"]) for c in catalog["collections"])
    print(f"wrote {out}: {len(catalog['collections'])} collections, {n} tracks, skipped {len(skipped)}")
    for s in skipped:
        print("  skipped", s)

    # نفحات live next to index.html on the site
    src = sys.argv[1]
    reels_src = re.sub(r"index\.html$", "reels.json", src)
    try:
        reels = json.loads(load_html(reels_src))
    except Exception as e:  # noqa: BLE001 - optional data
        print("no reels.json:", e)
        return
    ids = {t["id"] for c in catalog["collections"] for t in c["tracks"]}
    nafahat = build_nafahat(reels, ids)
    nout = os.path.join(os.path.dirname(out), "nafahat.json")
    with open(nout, "w", encoding="utf-8") as f:
        json.dump(nafahat, f, ensure_ascii=False, separators=(",", ":"))
    linked = sum(1 for n in nafahat if n["trackID"])
    print(f"wrote {nout}: {len(nafahat)} clips, {linked} linked to their full recitation")


if __name__ == "__main__":
    main()
