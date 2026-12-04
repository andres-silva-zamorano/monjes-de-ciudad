"""Reescribe la lista del blog con el feed público de Substack."""

import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

FEED = "https://monjesdeciudad.substack.com/feed"
PAGINA = Path(__file__).resolve().parents[1] / "bitacora" / "index.html"
INICIO = "<!-- posts -->"
FIN = "<!-- /posts -->"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
AVATAR = "2855780b-726c-4155-9dbc-6113b2162c8b"
MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
PORTADAS = {
    "psicologia-profunda-y-bioenergetica": "imagenes/01.jpg",
    "la-cruz-de-buda-tecnologia-bioenergetica": "imagenes/02.jpg",
    "el-arte-del-refinamiento-del-alma": "imagenes/03.jpg",
    "7-revelaciones-insospechadas-sobre": "imagenes/04.jpg",
    "el-arte-de-apagar-el-overthinking": "imagenes/05.jpg",
    "mas-alla-del-ayuno-por-que-comer": "imagenes/06.jpg",
}


def texto_plano(valor):
    limpio = re.sub(r"<[^>]+>", " ", valor or "")
    limpio = html.unescape(limpio).replace("\u200b", "")
    limpio = re.sub(r"\s+", " ", limpio)
    return re.sub(r"\s+([.,;:!?])", r"\1", limpio).strip()


def primer_parrafo(valor):
    for parte in re.findall(r"<p\b[^>]*>(.*?)</p>", valor or "", flags=re.IGNORECASE | re.DOTALL):
        plano = texto_plano(parte)
        if len(plano) >= 40:
            return plano
    return texto_plano(valor)


def frase_incompleta(frase):
    return bool(re.search(r"\b(vs|ej|dr)\.$", frase, flags=re.IGNORECASE))


def primera_frase(plano):
    if not plano:
        return ""
    coincidencia = re.match(r"^(.+?[.!?])(?:\s|$)", plano)
    if coincidencia and len(coincidencia.group(1)) <= 280 and not frase_incompleta(coincidencia.group(1)):
        return coincidencia.group(1)
    if len(plano) <= 240 and not frase_incompleta(plano):
        return plano
    corte = plano.rfind(" ", 0, 240)
    return plano[: corte if corte > 40 else 240].rstrip(".,;:") + "…"


def resumen(item):
    descripcion = texto_plano(item.findtext("description"))
    cerrada = descripcion.endswith((".", "!", "?")) or (
        20 <= len(descripcion) <= 160 and not descripcion.endswith((",", ";", ":"))
    )
    if cerrada and not frase_incompleta(descripcion):
        frase = primera_frase(descripcion)
        if frase and not frase.endswith("…"):
            return frase
    return primera_frase(primer_parrafo(item.findtext(CONTENT) or descripcion))


def portada(enlace, enclosure):
    slug = enlace.rstrip("/").rsplit("/", 1)[-1]
    if slug in PORTADAS:
        return PORTADAS[slug]
    if enclosure is None:
        return ""
    url = enclosure.get("url") or ""
    tipo = enclosure.get("type") or ""
    if not url or AVATAR in url or not tipo.startswith("image/"):
        return ""
    return url


def ficha(item):
    enlace = (item.findtext("link") or "").strip()
    titulo = texto_plano(item.findtext("title"))
    if not enlace or not titulo:
        return ""
    fecha = parsedate_to_datetime(item.findtext("pubDate"))
    imagen = portada(enlace, item.find("enclosure"))
    bloque = ['        <article class="border-b border-stone-200 py-12">']
    if imagen:
        bloque.append(
            f'          <a href="{html.escape(enlace, quote=True)}" target="_blank" rel="noopener noreferrer">'
        )
        bloque.append(
            f'            <img class="aspect-[16/9] w-full object-cover" src="{html.escape(imagen, quote=True)}" alt="" />'
        )
        bloque.append("          </a>")
        clase_fecha = "mt-6 block text-sm tracking-wide text-stone-500"
    else:
        clase_fecha = "block text-sm tracking-wide text-stone-500"
    visible = f"{fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"
    bloque.append(
        f'          <time class="{clase_fecha}" datetime="{fecha.strftime("%Y-%m-%d")}">{visible}</time>'
    )
    bloque.append(
        '          <h2 class="mt-3 font-serif text-2xl leading-snug md:text-3xl">'
        f'<a class="transition-colors duration-300 hover:text-stone-500" href="{html.escape(enlace, quote=True)}" target="_blank" rel="noopener noreferrer">{html.escape(titulo)}</a></h2>'
    )
    presentacion = resumen(item)
    if presentacion:
        bloque.append(
            f'          <p class="mt-4 leading-relaxed text-stone-600">{html.escape(presentacion)}</p>'
        )
    bloque.append("        </article>")
    return "\n".join(bloque)


def leer_feed():
    pedido = urllib.request.Request(
        FEED,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; MonjesDeCiudad/1.0; +https://monjesdeciudad.org/)",
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(pedido, timeout=30) as respuesta:
        raiz = ET.fromstring(respuesta.read())
    canal = raiz.find("channel")
    if canal is None:
        raise SystemExit("El feed de Substack no tiene canal.")
    fichas = [ficha(item) for item in canal.findall("item")]
    fichas = [item for item in fichas if item]
    if not fichas:
        raise SystemExit("El feed de Substack no trae posts.")
    return "\n".join(fichas)


def main():
    pagina = PAGINA.read_text(encoding="utf-8")
    if INICIO not in pagina or FIN not in pagina:
        raise SystemExit("No están las marcas de la lista del blog.")
    nuevo = leer_feed()
    actualizado = re.sub(
        re.escape(INICIO) + r".*?" + re.escape(FIN),
        INICIO + "\n" + nuevo + "\n        " + FIN,
        pagina,
        count=1,
        flags=re.DOTALL,
    )
    if actualizado != pagina:
        PAGINA.write_text(actualizado, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
