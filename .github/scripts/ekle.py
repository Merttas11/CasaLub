"""Issue icindeki BH1- kodunu topluluk.json dosyasina ekler."""
import base64
import json
import os
import re
import sys
import zlib

with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
    issue = json.load(f)["issue"]
bulunan = re.search(r"BH1-[A-Za-z0-9_-]{10,60000}", issue.get("body") or "")
if not bulunan:
    sys.exit("Issue içinde kod yok.")
kod = bulunan.group(0)
govde = kod[4:]
cozucu = zlib.decompressobj()
veri = cozucu.decompress(base64.urlsafe_b64decode(govde + "=" * (-len(govde) % 4)), 300_000)
if cozucu.unconsumed_tail or not isinstance(json.loads(veri), dict):
    sys.exit("Kod geçersiz.")

with open("topluluk.json", encoding="utf-8") as f:
    liste = json.load(f)
if any(x.get("kod") == kod for x in liste):
    sys.exit("Bu config zaten listede.")
ad = issue.get("title", "").removeprefix("[config]").strip()[:40] or "İsimsiz"
liste.append({"ad": ad, "yazar": issue["user"]["login"][:24], "kod": kod})
with open("topluluk.json", "w", encoding="utf-8") as f:
    json.dump(liste[-200:], f, ensure_ascii=False, indent=1)
