"""Safe JATS parsing, independent of namespace prefixes and OAI wrappers."""
import re
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as SafeET

from .models import Document, TextBlock
from .statistics import compute_statistics

MAX_XML_BYTES = 25 * 1024 * 1024
PARSER_VERSION = "jats-blocks-v1"
BLOCK_TAGS = {"p", "title", "article-title", "td", "th", "label", "disp-formula", "preformat"}
CONTAINERS = {"sec", "list", "list-item", "fig", "fig-group", "table-wrap", "table", "caption", "boxed-text", "disp-quote"}
SKIP_TAGS = {"supplementary-material", "inline-supplementary-material", "graphic", "media", "tex-math"}


class ParseError(ValueError):
    pass


def local_name(node: Element) -> str:
    return node.tag.rsplit("}", 1)[-1]


def descendants(node: Element, tag: str) -> list[Element]:
    return [n for n in node.iter() if local_name(n) == tag]


def first(node: Element, tag: str) -> Element | None:
    return next((n for n in node.iter() if local_name(n) == tag), None)


def readable(node: Element | None) -> str:
    if node is None:
        return ""
    def flatten(n: Element) -> str:
        pieces = [n.text or ""]
        for child in n:
            tag = local_name(child)
            if tag not in SKIP_TAGS:
                value = flatten(child)
                separate = tag in {"break", "td", "th", "p", "xref", "ext-link"}
                pieces.append(" " + value + " " if separate else value)
            pieces.append(child.tail or "")
        return "".join(pieces)
    return " ".join(flatten(node).split())


def parse_xml_root(raw: bytes) -> Element:
    if len(raw) > MAX_XML_BYTES:
        raise ParseError("XML 超過 25 MiB 上限")
    try:
        return SafeET.fromstring(raw, forbid_entities=True, forbid_external=True)
    except Exception as exc:
        raise ParseError(f"無法安全解析 XML：{exc}") from exc


def extract_blocks(root: Element, kind: str, section: str, seen: set[str]) -> list[TextBlock]:
    blocks = []

    def add(text: str, block_kind: str, path: str, narrative: bool) -> None:
        text = " ".join(text.split())
        if text:
            blocks.append(TextBlock("", block_kind, path, text, narrative))

    def visit(node: Element, path: str, inherited: str) -> None:
        tag = local_name(node)
        if tag in SKIP_TAGS or tag in {"sub-article", "response"}:
            return
        identity = node.get("id")
        if identity:
            if identity in seen:
                return
            seen.add(identity)
        if tag == "sec":
            heading = next((c for c in node if local_name(c) == "title"), None)
            if heading is not None:
                path = f"{path} / {readable(heading)}"
        if tag == "caption":
            inherited = "caption"
        if tag in {"td", "th"}:
            add(readable(node), "table", path, False)
            return
        is_block = tag in BLOCK_TAGS
        contains_blocks = any(local_name(n) in BLOCK_TAGS | CONTAINERS for n in node.iter() if n is not node)
        if is_block and not contains_blocks:
            block_kind = "heading" if tag in {"title", "label"} else inherited
            add(readable(node), block_kind, path, block_kind not in {"title", "heading", "table"})
            return
        # Flush mixed text around nested structural elements, exactly once.
        pending = [node.text or ""]
        for child in node:
            child_tag = local_name(child)
            if child_tag in BLOCK_TAGS | CONTAINERS or any(local_name(n) in BLOCK_TAGS for n in child.iter()):
                add("".join(pending), inherited, path, inherited not in {"title", "heading", "table"})
                pending = []
                visit(child, path, inherited)
            elif child_tag not in SKIP_TAGS:
                pending.append(readable(child))
            pending.append(child.tail or "")
        add("".join(pending), inherited, path, inherited not in {"title", "heading", "table"})

    visit(root, section, kind)
    return blocks


def parse_article(article: Element) -> Document:
    if local_name(article) != "article":
        raise ParseError("找不到 JATS article")
    front = next((c for c in article if local_name(c) == "front"), None)
    meta = first(front, "article-meta") if front is not None else None
    if meta is None:
        raise ParseError("缺少 article-meta")
    identifiers = {n.get("pub-id-type", ""): readable(n) for n in descendants(meta, "article-id")}
    pmcid = identifiers.get("pmcid", identifiers.get("pmc", "")).upper()
    if pmcid.isdigit():
        pmcid = "PMC" + pmcid
    if not re.fullmatch(r"PMC[1-9]\d*", pmcid):
        raise ParseError("缺少或無效的唯一 PMCID")
    title = readable(first(meta, "article-title"))
    if not title:
        raise ParseError(f"{pmcid} 缺少標題")
    body = next((c for c in article if local_name(c) == "body"), None)
    if body is None or not readable(body):
        raise ParseError(f"{pmcid} 缺少實際正文")
    license_node = first(meta, "license")
    license_text = readable(license_node)
    urls = []
    if license_node is not None:
        for element in license_node.iter():
            urls.extend(v for k, v in element.attrib.items() if k.rsplit("}", 1)[-1] == "href")
        urls.extend(re.findall(r"https?://creativecommons.org/[^\s<>]+", license_text))
    license_url = next((u for u in urls if "creativecommons.org/" in u), urls[0] if urls else "")
    seen: set[str] = set()
    blocks = [TextBlock("", "title", "標題", title, False)]
    for abstract in [n for n in meta if local_name(n) == "abstract"]:
        blocks.extend(extract_blocks(abstract, "abstract", "摘要", seen))
    body_blocks = extract_blocks(body, "body", "正文", seen)
    if not any(b.narrative and any(c.isalnum() for c in b.text) for b in body_blocks):
        raise ParseError(f"{pmcid} 缺少敘述正文")
    blocks.extend(body_blocks)
    for floats in [n for n in article if local_name(n) == "floats-group"]:
        blocks.extend(extract_blocks(floats, "body", "圖表", seen))
    back = next((n for n in article if local_name(n) == "back"), None)
    back_blocks = extract_blocks(back, "back", "附錄與參考文獻", set()) if back is not None else []
    for i, block in enumerate(blocks):
        block.id = f"b{i}"
    for i, block in enumerate(back_blocks):
        block.id = f"back{i}"
    pubdate = first(meta, "pub-date")
    document = Document(pmcid, title, blocks, pmid=identifiers.get("pmid", ""), doi=identifiers.get("doi", ""),
                        year=readable(first(pubdate, "year")) if pubdate is not None else "",
                        language=article.get("{http://www.w3.org/XML/1998/namespace}lang", "en"),
                        license=license_text, license_url=license_url, back_blocks=back_blocks)
    document.statistics = compute_statistics(document)
    return document


def articles_in_xml(raw: bytes) -> list[Element]:
    root = parse_xml_root(raw)
    errors = descendants(root, "error")
    if errors:
        raise ParseError("PMC API：" + "; ".join(f"{e.get('code')}: {readable(e)}" for e in errors))
    articles = [root] if local_name(root) == "article" else descendants(root, "article")
    if not articles:
        deleted = any(n.get("status") == "deleted" for n in descendants(root, "header"))
        raise ParseError("紀錄已刪除" if deleted else "XML 內沒有全文 article")
    return articles
