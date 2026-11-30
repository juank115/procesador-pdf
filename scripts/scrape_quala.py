"""Scraping respetuoso del sitio público de Quala (www.quala.com.co) para contexto de mercado.

- Respeta robots.txt (consultado: permite todo) y espera entre solicitudes.
- Solo páginas de contenido (marcas, historia, estrategia, presencia); excluye formularios y políticas.
- Guarda el TEXTO CRUDO fuera del repositorio (--out). Al repo solo van notas resumidas con su URL de
  origen (data/contexto_quala/), para no redistribuir contenido de terceros.

Uso:  python scripts/scrape_quala.py --out /ruta/temporal/quala_raw.json
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

DEFAULT_BASE = "https://www.quala.com.co"
USER_AGENT = "Mozilla/5.0 (compatible; procesador-pdf-research/1.0)"
DELAY_S = 1.5
INCLUDE = re.compile(r"/(nuestras-marcas|marcas|historia|nosotros|nuestra-historia|quala-internacional|marco-estrategico|nuestra-cultura|"
                     r"nuestra-contribucion|nuestras-sedes|nuestro-equipo|informacion-de-alergenos)")
EXCLUDE = re.compile(r"(resolucion|revision/?$|thank-you|privacy|habeas|ejemplo)")
SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe"}


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag in {"p", "h1", "h2", "h3", "h4", "li", "br", "div", "section"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        out, seen = [], set()
        for line in lines:
            if len(line) < 3 or line in seen:
                continue
            seen.add(line)
            out.append(line)
        return "\n".join(out)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - URL de lista fija del sitemap
        return resp.read().decode("utf-8", errors="replace")


def sitemap_urls(base: str) -> list[str]:
    index = fetch(f"{base}/sitemap_index.xml")
    urls: list[str] = []
    for sitemap in re.findall(r"<loc>([^<]+)</loc>", index):
        if "page-sitemap" in sitemap or "post-sitemap" in sitemap:
            urls += re.findall(r"<loc>([^<]+)</loc>", fetch(sitemap.replace("http://", "https://")))
    return urls


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--base", nargs="+", default=[DEFAULT_BASE],
                        help="Sitios a recorrer, p. ej. https://www.quala.com.co https://www.quala.com.mx")
    args = parser.parse_args()
    out_path = args.out

    pages = []
    for base in args.base:
        pages += scrape_site(base.rstrip("/"))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(pages, f, ensure_ascii=False, indent=1)
    print(f"{len(pages)} páginas guardadas en {out_path}")


def scrape_site(base: str) -> list[dict]:
    robots = urllib.robotparser.RobotFileParser(f"{base}/robots.txt")
    try:
        robots.read()
        urls = [u for u in sitemap_urls(base) if INCLUDE.search(u) and not EXCLUDE.search(u)]
    except Exception as exc:  # noqa: BLE001
        print("sin sitemap:", base, exc)
        urls = []
    urls = [base + "/"] + urls
    pages = []
    for url in urls:
        if not robots.can_fetch(USER_AGENT, url):
            print("bloqueado por robots.txt:", url)
            continue
        try:
            extractor = TextExtractor()
            extractor.feed(fetch(url))
            pages.append({"url": url, "titulo": extractor.title.strip(), "texto": extractor.text(),
                          "consultado": time.strftime("%Y-%m-%d")})
            print(f"ok  {len(pages[-1]['texto']):>6} car.  {url}")
        except Exception as exc:  # noqa: BLE001
            print("error", url, exc)
        time.sleep(DELAY_S)
    return pages


if __name__ == "__main__":
    main()
