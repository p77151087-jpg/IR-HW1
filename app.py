"""Traditional Chinese, entirely local Streamlit demonstration."""
import html
import math
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from filelock import Timeout

from ir_hw1.index import load_snapshot
from ir_hw1.search import search
from ir_hw1.sentence_splitter import split_sentences
from ir_hw1.snippets import highlight, hit_locations, make_snippets
from ir_hw1.storage import DEFAULT_DATA, StorageError, read_manifest
from ir_hw1.sync import sync_raw_folder

st.set_page_config(page_title="BioSearch｜生醫全文搜尋", page_icon="🔬", layout="wide")
st.markdown("""<style>
.block-container{max-width:1180px;padding-top:4rem}
.eyebrow{font-size:.8rem;letter-spacing:.16em;color:#087f8c;font-weight:700}
.intro{color:#526a7a;font-size:1.03rem;margin-bottom:1.4rem}
.passage{font-family:Georgia,'Times New Roman',serif;font-size:1.06rem;line-height:1.8;color:#243d50;overflow-wrap:anywhere}
mark{background:#ffdf7e;color:#142e45;padding:1px 3px;border-radius:3px}
.result-title{font-size:1.12rem;font-weight:650;line-height:1.55;margin-bottom:.5rem}
[data-testid="stMetric"]{background:#fff;border:1px solid #dbe6ed;border-radius:10px;padding:14px}
</style>""", unsafe_allow_html=True)

DATA_DIR = Path(os.environ.get("IR_HW1_DATA_DIR", str(DEFAULT_DATA)))


@st.cache_resource(show_spinner="載入本機文章與索引…")
def cached_snapshot(data_dir: str, signature: tuple):
    return load_snapshot(Path(data_dir))


def file_signature() -> tuple:
    paths = [DATA_DIR / "processed/articles.jsonl", DATA_DIR / "index.json"]
    return tuple((p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else None for p in paths)


def text_html(text: str, locations=None) -> None:
    st.markdown('<div class="passage">' + highlight(text, locations or []) + '</div>', unsafe_allow_html=True)


def reset_search_page() -> None:
    st.session_state["result_page"] = 1
    st.session_state.pop("selected_result", None)


def show_detail(doc_id: str, terms: list[str], *, stemming: bool = False) -> None:
    document = documents[doc_id]
    st.caption(f"{document.pmcid} · {document.year or '年份未標示'} · {document.language}")
    st.subheader(document.title)
    cols = st.columns(4)
    for column, label, key in zip(cols, ["字元數（含空白）", "字元數（不含空白）", "單字數", "句子數"],
                                  ["characters", "characters_no_whitespace", "words", "sentences"]):
        column.metric(label, f"{document.statistics[key]:,}")
    st.caption("字元／單字：標題、摘要、正文與圖表文字。句子：僅敘述段落、圖說及文字列表；不含標題與表格儲存格。")
    content, sentences, metadata = st.tabs(["摘要與全文", "分句與區塊統計", "來源與授權"])
    with content:
        hits = hit_locations(index, doc_id, terms, stemming=stemming)
        only_hits = st.checkbox("只顯示命中區塊", key=f"hits_{doc_id}", disabled=not bool(terms))
        selected = [b for b in document.blocks if b.kind != "title" and (not only_hits or b.id in hits)]
        sections = list(dict.fromkeys(b.section for b in selected))
        section = st.selectbox("閱讀章節", ["全部章節"] + sections, key=f"section_{doc_id}")
        previous = ""
        for block in selected:
            if section != "全部章節" and block.section != section:
                continue
            if block.section != previous:
                st.markdown("**" + html.escape(block.section) + "**")
                previous = block.section
            if block.kind == "heading":
                st.caption(block.text)
            else:
                text_html(block.text, hits.get(block.id))
                st.write("")
    with sentences:
        st.caption("位置為區塊內 Unicode 字元索引，起點含、終點不含；非空尾段以 paragraph_end 計入。")
        narrative = [b for b in document.blocks if b.narrative]
        block_id = st.selectbox("敘述區塊", [b.id for b in narrative],
                                format_func=lambda bid: next(f"{b.id} · {b.section} · {b.text[:65]}…" for b in narrative if b.id == bid),
                                key=f"sentence_block_{doc_id}")
        block = next(b for b in narrative if b.id == block_id)
        for number, sentence in enumerate(split_sentences(block.text), 1):
            st.markdown(f"**{number}.** `{sentence.start}:{sentence.end}` · `{sentence.rule}`")
            st.text(sentence.text)
        st.dataframe(pd.DataFrame(document.statistics["blocks"]).rename(columns={"block_id": "區塊", "kind": "類型", "section": "章節", "characters": "字元", "words": "單字", "sentences": "句子", "narrative": "敘述"}), hide_index=True)
    with metadata:
        st.link_button("查看 PMC 原始文章", f"https://pmc.ncbi.nlm.nih.gov/articles/{doc_id}/")
        st.text("授權：" + (document.license or "未提供"))
        if document.license_url.startswith(("https://", "http://")):
            st.link_button("閱讀授權條款", document.license_url)
        st.json({"PMCID": doc_id, "PMID": document.pmid, "DOI": document.doi,
                 "來源 URL": document.source_url, "取得時間 UTC": document.acquired_at,
                 "原始 XML": document.raw_path, "SHA-256": document.sha256})
        st.caption("參考文獻與其他 back matter 另行保存，目前不納入搜尋及統計；不含圖片 OCR、外部補充檔。")


st.markdown('<div class="eyebrow">IR HW1 · LOCAL BIOMEDICAL LIBRARY</div>', unsafe_allow_html=True)
st.title("生醫文章全文搜尋")
st.markdown('<div class="intro">從關鍵字找到文章，再回到原文核對。以 PMC 開放全文建立的本機搜尋系統。</div>', unsafe_allow_html=True)
try:
    try:
        synced = sync_raw_folder(DATA_DIR)
        if synced.rebuilt:
            st.success(f"已自動更新搜尋索引（新增 {synced.imported} 篇、更新 {synced.updated} 篇）。")
            st.session_state.pop("result_page", None)
            st.session_state.pop("selected_result", None)
        if synced.errors:
            st.warning("部分 XML 未能匯入；已保存的文章仍可搜尋。")
            with st.expander("查看未匯入的檔案與原因"):
                for error in synced.errors:
                    st.text(error)
    except Timeout:
        st.info("文章正在由另一個程序更新，稍後重新整理即可載入最新內容。")
    documents, index = cached_snapshot(str(DATA_DIR), file_signature())
except (StorageError, OSError) as exc:
    st.warning(str(exc))
    st.info("把 PMC 全文 XML 放進下方資料夾，重新整理網頁即可自動匯入並建立索引。")
    st.code(str(DATA_DIR / "raw"), language=None)
    st.stop()

with st.container(border=True):
    view = st.radio("功能導覽", ["搜尋文章", "文章詳情", "語料概覽"], key="view", horizontal=True)
    st.caption(f"本機文章 {len(documents)} 篇 · 索引詞彙 {len(index['postings']):,} · 資料已保存，可離線搜尋")
    st.caption("範圍：標題、摘要、正文與圖表文字。不分大小寫、保留停用詞；可切換原詞或 Porter 詞幹比對。")
    st.caption("新增文章：將 PMC XML 放進 data/raw，再重新整理網頁；系統會自動匯入與更新索引。")

if view == "搜尋文章":
    use_stemming = st.toggle("Porter 詞幹還原", key="stemming", on_change=reset_search_page,
                             help="合併英文詞形，例如 therapy／therapies。切換後立即更新已提交的查詢；可能增加不相關結果。")
    st.caption("目前使用 Porter 詞幹比對，原文與字數統計保持原樣。" if use_stemming
               else "目前使用原詞比對；例如 therapy 與 therapies 分開搜尋。")
    with st.form("search_form"):
        col_query, col_mode = st.columns([4, 1])
        query = col_query.text_input("輸入英文關鍵字", placeholder="例如：cancer treatment 或 mitochondria", key="query", max_chars=2000)
        mode = col_mode.selectbox("匹配模式", ["AND", "OR"], key="mode")
        st.caption("AND：全部詞都要出現；OR：任一詞出現。僅接受一般關鍵字，不解析引號片語、NOT 或括號。")
        submitted = st.form_submit_button("搜尋", type="primary")
    if submitted:
        st.session_state["active_search"] = (query, mode)
        reset_search_page()
    if "active_search" not in st.session_state:
        st.info("輸入一個或多個英文關鍵字，開始探索本機全文。")
        st.markdown("**你可以在這裡核對**：命中的正文片段、每篇文章的字元與單字數，以及規則判斷的句界。")
    else:
        active_query, active_mode = st.session_state["active_search"]
        response = search(index, active_query, active_mode, stemming=use_stemming)
        if response.warning:
            st.warning(response.warning)
        if not response.terms:
            st.info("請輸入至少一個有效關鍵字；空白或只有標點不會搜尋全部文章。")
        else:
            a, b, c = st.columns(3)
            a.metric("符合文章", len(response.document_ids))
            b.metric("搜尋耗時", f"{response.elapsed_ms:.2f} ms")
            c.metric("匹配模式", active_mode)
            term_label = "Porter 查詢詞幹：" if response.stemming else "正規化查詢詞："
            st.caption(term_label + " · ".join(response.terms) + "　｜　文章編號排序（非相關性排名）")
            if response.missing_terms:
                st.warning("語料中沒有的詞：" + "、".join(response.missing_terms))
            if not response.document_ids:
                st.info("找不到符合條件的文章。可減少關鍵字，或改用 OR。")
            else:
                page_count = math.ceil(len(response.document_ids) / 5)
                page = st.number_input("結果頁碼", min_value=1, max_value=page_count, step=1, key="result_page")
                for doc_id in response.document_ids[(page - 1) * 5:page * 5]:
                    document = documents[doc_id]
                    with st.container(border=True):
                        st.caption(f"{doc_id} · {document.year} · {document.statistics['words']:,} 個單字")
                        st.markdown('<div class="result-title">' + html.escape(document.title) + '</div>', unsafe_allow_html=True)
                        for snippet in make_snippets(document, index, response.terms, stemming=response.stemming):
                            st.caption(snippet["section"])
                            st.markdown('<div class="passage">' + snippet["html"] + '</div>', unsafe_allow_html=True)
                        if st.button("開啟文章 " + doc_id, key="open_" + doc_id):
                            st.session_state["selected_result"] = doc_id
                selected = st.session_state.get("selected_result")
                if selected in response.document_ids:
                    st.divider()
                    st.markdown("### 已開啟的文章")
                    show_detail(selected, response.terms, stemming=response.stemming)
elif view == "文章詳情":
    doc_id = st.selectbox("選擇文章", list(documents), format_func=lambda key: f"{key} · {documents[key].title}")
    show_detail(doc_id, [])
else:
    st.subheader("語料概覽")
    a, b, c = st.columns(3)
    a.metric("有效全文", len(documents))
    b.metric("總單字數", f"{sum(d.statistics['words'] for d in documents.values()):,}")
    c.metric("總句子數", f"{sum(d.statistics['sentences'] for d in documents.values()):,}")
    st.caption("固定本機快照；載入時間不包含在搜尋耗時。全文及統計僅使用本機檔案。")
    rows = [{"PMCID": d.pmcid, "標題": d.title, "年份": d.year, "字元": d.statistics["characters"],
             "單字": d.statistics["words"], "句子": d.statistics["sentences"], "授權": d.license_url,
             "取得時間": d.acquired_at} for d in documents.values()]
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.markdown("#### 匯入紀錄")
    try:
        records = read_manifest(DATA_DIR)
        latest = {}
        for record in records:
            latest[record.get("pmcid") or record.get("source_url")] = record
        successful = sum(r["status"] in {"imported", "updated", "duplicate"} for r in latest.values())
        failed = sum(r["status"] in {"failed", "download_failed", "deleted"} for r in latest.values())
        st.caption(f"各來源最新狀態：成功／重複 {successful} 筆，失敗／排除 {failed} 筆。歷次事件共 {len(records)} 筆。")
        st.dataframe(pd.DataFrame(records), hide_index=True)
    except StorageError as exc:
        st.warning(str(exc))
    with st.expander("統計定義與限制"):
        st.write("字元以 Unicode code point 計數，區塊內空白壓成一格，區塊間加入一個換行。單字採 Unicode 字母／數字、內部連字號與撇號，小數算一詞。")
        st.write("句子以 . ? ! 與段落結尾判定，保護小數、URL、DOI、姓名首字母與常見縮寫。縮寫句尾具有歧義，規則法可能誤判。")
        st.write("參考文獻、其他 back matter、圖片內文字與外部補充檔不在搜尋範圍。未加入語意或同義詞搜尋。")
