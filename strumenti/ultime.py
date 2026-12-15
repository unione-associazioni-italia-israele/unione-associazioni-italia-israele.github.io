"""Ultime da Israele: legge i feed RSS/Atom delle fonti e scrive ultime.json.

Uso: python3 ultime.py [ultime.json]
Solo libreria standard. Per ogni fonte prova gli indirizzi in ordine e tiene il primo che risponde con un feed valido.
"""
import json, re, sys, html
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# Solo notizie su Israele: si prova prima la sezione "Israele" del feed (se la testata ce l'ha),
# poi il feed generale; in ogni caso passano solo i titoli (o le categorie) che parlano di Israele.
ISRAELE = (r"israel|gerusalemme|jerusalem|tel aviv|haifa|eilat|negev|galilea|galilee|cisgiordania|west bank|giudea|judea|samaria"
           r"|gaza|hamas|hezbollah|houthi|idf|tsahal|knesset|netanyahu|herzog|kibbutz|mossad|shin bet|iron dome|intifada"
           r"|ebraico di stato|stato ebraico|jewish state|aliyah|beer ?sheva|ashkelon|ashdod|sderot|golan")
FONTI = [
    # nome, lingua, indirizzi da provare (prima le sezioni Israele)
    ("Pagine Ebraiche", "it", ["https://moked.it/category/israele/feed/", "https://moked.it/tag/israele/feed/", "https://moked.it/feed/"]),
    ("Shalom", "it", ["https://www.shalom.it/category/israele/feed/", "https://www.shalom.it/israele/feed/", "https://www.shalom.it/feed/"]),
    ("Mosaico", "it", ["https://www.mosaico-cem.it/category/attualita/israele/feed/", "https://www.mosaico-cem.it/category/israele/feed/", "https://www.mosaico-cem.it/feed/"]),
    ("Informazione Corretta", "it", ["https://www.informazionecorretta.com/feed/", "https://www.informazionecorretta.com/rss.xml"]),
    ("Progetto Dreyfus", "it", ["https://www.progettodreyfus.com/category/israele/feed/", "https://www.progettodreyfus.com/feed/"]),
    ("ANSA", "it", ["https://www.ansa.it/sito/notizie/mondo/mondo_rss.xml"]),
    ("The Times of Israel", "en", ["https://www.timesofisrael.com/israel-and-the-region/feed/", "https://www.timesofisrael.com/feed/"]),
    ("The Jerusalem Post", "en", ["https://www.jpost.com/rss/rssfeedsisraelnews.aspx", "https://www.jpost.com/rss/rssfeedsfrontpage.aspx"]),
    ("Ynetnews", "en", ["https://www.ynetnews.com/Integration/StoryRss3082.xml"]),
    ("i24NEWS", "en", ["https://www.i24news.tv/en/rss"]),
    ("Israel Hayom", "en", ["https://www.israelhayom.com/feed/"]),
    ("JNS", "en", ["https://www.jns.org/category/israel-news/feed/", "https://www.jns.org/category/israel/feed/", "https://www.jns.org/feed/"]),
]
PER_FONTE = 4
MAX = 36
UA = "Mozilla/5.0 (compatible; UAII-notizie/1.0; +https://unione-associazioni-italia-israele.github.io/)"

def scarica(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()

def testo(el):
    if el is None:
        return ""
    t = "".join(el.itertext()) if len(el) else (el.text or "")
    t = re.sub(r"<[^>]+>", "", html.unescape(t))
    return re.sub(r"\s+", " ", t).strip()

def data(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)

def leggi(xml):
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        # alcuni feed hanno "&" non codificati: si correggono e si riprova
        t = xml.decode("utf-8", "replace").lstrip("\ufeff \r\n\t")
        t = re.sub(r"&(?!#?\w+;)", "&amp;", t)
        root = ET.fromstring(t.encode("utf-8"))
    tag = lambda e: e.tag.rsplit("}", 1)[-1]
    voci = []
    for e in root.iter():
        if tag(e) not in ("item", "entry"):
            continue
        t = link = quando = None
        cat = []
        for c in e:
            n = tag(c)
            if n == "category":
                cat.append(c.get("term") or testo(c))
            elif n == "title":
                t = testo(c)
            elif n == "link":
                link = c.get("href") or (c.text or "").strip() or link
            elif n in ("pubDate", "published", "updated", "date") and not quando:
                quando = data(c.text)
        if t and link:
            voci.append({"t": t, "link": link, "d": quando, "cat": " ".join(x for x in cat if x)})
    return voci

def main(out):
    notizie, esito = [], []
    for nome, lingua, urls in FONTI:
        ok = None
        for u in urls:
            try:
                voci = leggi(scarica(u))
                if voci:
                    ok = (u, voci)
                    break
                print(f"  {nome}: {u} senza notizie")
            except Exception as e:
                print(f"  {nome}: {u} -> {type(e).__name__}: {str(e)[:120]}")
        if not ok:
            print(f"NO  {nome}")
            esito.append({"fonte": nome, "ok": False})
            continue
        u, voci = ok
        tot = len(voci)
        voci = [v for v in voci if re.search(ISRAELE, v["t"] + " " + v["cat"], re.I)]
        limite = datetime.now(timezone.utc).timestamp() - 7 * 86400
        voci = [v for v in voci if not v["d"] or v["d"].timestamp() >= limite]
        voci = sorted(voci, key=lambda v: v["d"] or datetime(1970, 1, 1, tzinfo=timezone.utc), reverse=True)[:PER_FONTE]
        print(f"OK  {nome}: {u} ({len(voci)} su Israele, {tot} nel feed)")
        esito.append({"fonte": nome, "ok": True, "feed": u, "n": len(voci)})
        for v in voci:
            notizie.append({"t": v["t"][:180], "link": v["link"], "fonte": nome, "lingua": lingua,
                            "data": v["d"].isoformat() if v["d"] else None})
    notizie.sort(key=lambda v: v["data"] or "", reverse=True)
    # alterna le fonti, così la striscia non mostra cinque titoli di fila dalla stessa
    gruppi = {}
    for v in notizie:
        gruppi.setdefault(v["fonte"], []).append(v)
    mix = []
    while any(gruppi.values()) and len(mix) < MAX:
        for f in list(gruppi):
            if gruppi[f]:
                mix.append(gruppi[f].pop(0))
    json.dump({"aggiornato": datetime.now(timezone.utc).isoformat(timespec="seconds"), "fonti": esito, "notizie": mix},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(mix)} notizie da {sum(1 for e in esito if e['ok'])} fonti su {len(esito)}")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "ultime.json")
