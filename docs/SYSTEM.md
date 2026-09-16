# 系統架構與方法

## 資料流與責任

```mermaid
flowchart LR
  A[官方 OAI-PMH 或本機 XML] --> B[JATS 解析與授權記錄]
  B --> C[保留區塊及原文位置]
  C --> D[Unicode 分詞]
  C --> E[規則分句與文件統計]
  D --> F[原詞及 Porter 兩組倒排索引]
  Q[查詢] --> G[同一分詞及正規化／可選 Porter]
  G --> H[AND 交集或 OR 聯集]
  F --> H
  H --> I[原文片段與高亮]
  E --> J[文章詳情與統計]
  I --> J
```

`corpus.py` 只處理建置語料，搜尋沒有即時 HTTP。`xml_parser.py` 產生 `Document`／`TextBlock`；`preprocessing.py` 提供唯一 tokenizer。`index.py` 建立及讀取倒排索引，`search.py` 決定候選集合，`snippets.py` 將位置映射回原文。`sentence_splitter.py` 提供帶原因的 SentenceSpan，`statistics.py` 與 UI 使用同一結果。`storage.py` 以 UTF-8 JSON/JSONL 保存，避免 pickle。

## 解析與統計範圍

正文不是僅摘要：收錄 front 的文章標題／摘要、body 的章節標題／段落／文字列表／圖說／表格儲存格，以及 floats-group 的可抽取圖表文字。back matter 另存 `back_blocks`，目前不搜尋、也不統計；沒有 OCR、外部附件或公式語意還原。

以 local-name 處理 namespace，安全 XML parser 不解析實體、也不取用外部 DTD。由上而下遍歷，對已收錄段落不再重複遍歷；巢狀結構在各結構邊界 flush 一次。相同 XML `id` 的浮動物件僅抽取一次；無 id 的相同文字不任意去重，避免刪去不同語境的合法段落。行內 italic/bold 保留原有字串銜接，引用和連結邊界補空白，避免 `TBM<xref>2</xref>` 變成 `TBM2`。

| 統計 | 定義 |
| --- | --- |
| 字元（含空白） | 區塊文字先壓縮內部連續空白，再以一個 `\n` 連接所有搜尋區塊，取 Unicode code point 數；不是位元組數 |
| 字元（不含空白） | 上述字串排除 Python `isspace()` 認定的字元 |
| 單字 | 使用 tokenizer，在任何停用詞或 stemming 之前計算；重複出現重複計數 |
| 句子 | 敘述段落／圖說／文字列表的分句單位加總；文章標題、章節標題、表格儲存格不計；非空尾段也計一個 |

例如 `IL-6` 標題加上 `Dose 3.5 mg.` 正文，以 `IL-6\nDose 3.5 mg.` 計算：17 個字元（含空白）、14 個字元（不含空白）、4 個單字、1 個句子。區塊表中的字元相加不含區塊間換行，因此會比整篇字元少 `區塊數 - 1`。

## 分詞與正規化

token 主體是 Unicode 字母、數字及其後結合符號；容許內部連字號與撇號，小數以連續數字點號作為一個 token。`IL-6`、`COVID-19`、`patient's`、`3.5` 分別是一詞。`β-catenin` 不轉寫為 beta。`1,000` 因逗號會拆詞；`TBM/HIV` 因斜線會拆詞。這些都是固定方案定義，非語言學的唯一答案。

正規化使用 NFC、casefold，將彎撇號及常見連字號變體統一；保留原文字元起終點。預設原詞模式保留停用詞、不作 stemming，因此 `therapy` 不自動匹配 `therapies`，`cancer` 不匹配 `cancerous`。文件及查詢共用 tokenizer。

可選的 Porter 模式使用 NLTK 3.9.2 `PorterStemmer(mode=PorterStemmer.MARTIN_EXTENSIONS)`，明確採作者後續修訂模式，不宣稱逐字重現 1980 原始論文。純 ASCII 英文字母 token 在正規化後套用詞幹規則，例如 `therapy`／`therapies` → `therapi`。`IL-6`、`COVID-19`、`patient's`、`3.5`、`β-catenin` 等非純英文 token 不套用 Porter。這項範圍限制是專案決策，並非 Porter 原始規定。查詢在 stemming 後去重。詞幹轉換採最多 32,768 詞的記憶體快取；不需要 NLTK 語料下載。

`PREPROCESSING` 仍描述原詞／統計規則，另以 `PORTER_PREPROCESSING` 保存詞幹模式、NLTK 版本及處理範圍。Porter 僅影響檢索詞，原文、統計與分句不變。參考：[NLTK PorterStemmer](https://www.nltk.org/api/nltk.stem.porter.html)、[作者說明](https://tartarus.org/martin/PorterStemmer/)。

## 倒排索引與 Boolean matching

資料結構：`term -> {pmcid: {tf, locations: [[block_id, start, end], ...]}}`。offset 是可閱讀原文區塊內的 Unicode 索引，起點含、終點不含。`tf` 是該篇的實際出現次數。建立索引對每個 token 插入 posting；約 O(T) 次插入，持久化 JSON 成本另計。

索引格式 v2 在同一份 `index.json` 保存 `postings`（原詞）與 `porter_postings`（詞幹）。每個 token 同時寫入兩組；多個原詞合併成同一詞幹時累加 tf 並保留每次出現的位置。一次原子寫入發布兩組，避免使用到不同語料版本。`search(..., stemming=True)`、片段及全文高亮選用同一組 postings，不修改共用索引物件。UI 開關位於搜尋表單外，切換即重新執行已提交查詢、重設分頁並關閉舊文章詳情；預設使用原詞模式。

載入時驗證 tokenizer、parser、sentence rules、索引格式與 Porter 設定版本，以及兩組 postings 是否存在；不一致時拒用。網站自動重建舊索引，Porter 設定或索引格式變更不需重新解析 XML。CLI 可用 `python -m ir_hw1.cli build` 升級，`search 'therapies' --stemming` 使用詞幹索引。

查詢詞先去重。單詞取一份 postings，AND 按文件數少到多作集合交集，可提早遇空集合停止；OR 作集合聯集。AND 的未知詞不能忽略，OR 則保留其他命中並列出未知詞。空白或純標點返回空集合及提示。最終以 PMCID 數值排序，不使用相關性分數。

合成例子：`cancer -> {PMC1, PMC2}`、`treatment -> {PMC2, PMC3}`。AND = `{PMC2}`；OR = `{PMC1, PMC2, PMC3}`。這裡的 PMC1–3 是測試代碼。

不解析片語、NOT、括號或內嵌 Boolean 語法；遇到引號、括號或全大寫 AND/OR/NOT 會顯示提示，仍按一般單詞處理。使用者應在選單選擇模式；例如輸入字串 `cancer OR treatment` 不會套用 OR 運算子。

命中片段優先挑選非標題／章節標題區塊，再按命中出現數及區塊順序選取兩處；每處取包含首個命中的句子。過長時截取附近文字，以省略號表示。先 HTML escape，再按 offset 加 `<mark>`；XML 內容不能插入任意 HTML。

## 自訂句界

1. 找 `.?!` 及跟隨的引號、閉括號；連續標點一起保留。
2. 保護數字間小數點，URL、DOI、email 內部句點；末尾語句標點保留為候選。
3. 稱謂及引導縮寫如 `Dr.`、`Fig.`、`e.g.`、`i.e.` 在區塊中不切開；圖號、姓名及菌名可接續。
4. 姓名首字母、菌名 `E. coli` 等通常接續；`et al.`、`etc.`、部分量詞和點分縮寫看後字是否大寫作啟發式判斷。
5. 引號或閉括號隨前句；只有標點的片段不計句。
6. 剩餘有字母或數字的尾段算一單位，原因為 `paragraph_end`。

回傳 `start`、`end`、`text`、`rule`，不改寫輸入字串。規則理由包含 `terminal_punctuation`、`abbreviation_context_boundary`、`paragraph_end`。

這是易於解釋的啟發式，並非完美斷句。`The U.S. Food and Drug Administration approved it.` 會在 U.S. 後誤切；縮寫後用小寫開始新句可能被合併。沒有用詞幹或模型掩飾這類歧義。句界評估以 offset precision／recall／F1 比較，不能只以句子總數相等判定正確。

## 持久化及操作界線

單次 JSON/JSONL 快照以同目錄暫存檔、flush、fsync、原子 replace 寫入。語料與索引不是跨檔案交易，但索引保存完整 corpus fingerprint，UI 不會使用不一致的組合。CLI 與網站匯入共用檔案鎖；Streamlit 載入後快取，檔案時間／大小改變才重載。manifest 是 append-only 事件紀錄，不取代文章快照；程式被強制中斷時可從 raw 重建。

`sync.py` 在網站啟動及每次 Streamlit rerun（包含重新整理、提交搜尋）檢查 `data/raw` 直下 XML 的 SHA-256。新增或內容變更者使用既有 parser 匯入；文章快照與索引不一致、缺少索引或索引格式損壞時，自動重建。每次檢查都讀取 XML 並驗證快照，適用目前的小型本機語料；沒有背景輪詢或網路下載。相同內容不重寫快照、索引或重複追加失敗事件；`raw_sync_state.json` 保存雜湊、解析規則版本及上次結果，可重新生成，不納入版本控制。

壞 XML 不會覆蓋原本成功的文章；UI 顯示檔名與原因，修正後重新整理重試。刪除 XML 也不刪除既存文章。解析／分句／分詞規則版本變更時重新解析原始檔；若無法為既存文章取得有效原始檔，會提示補回 XML，不冒用舊統計。多個使用者同時操作由 writer lock 序列化，鎖忙碌時提示稍後重新整理。

若同一資料夾有同 PMCID 的不同 XML，依匯入順序最後處理版本勝出；自動同步只處理本次變更檔案，依檔名排序。建議每個 PMCID 保留一份 XML 並直接更新該檔。大量語料時需要改為增量索引／更適合的位置壓縮與磁碟格式；目前未量測數百至百萬篇規模。

課堂方法尚未提供，核心入口為 `search.search(index, query, mode)`；後續 matching 或排名可在該模組擴充，不需改 XML 或 UI 的基本物件。若採方案的 TF-IDF，應僅在 Boolean 候選內排序，並以全文件詞向量計算範數；本次尚未實作。

## 第三方用途

Streamlit/Pandas：介面與表格；requests/truststore：HTTP 與系統信任憑證；defusedxml：安全 XML；regex：Unicode 字元屬性；NLTK：Porter 詞幹還原；filelock：CLI 寫入與下載鎖；pytest/AppTest：驗證。倒排索引、集合匹配、統計、規則斷句、高亮位置映射由本專案程式實作，未使用全文搜尋引擎或 NLP 預訓練斷句模型。

資料服務依 [PMC OAI-PMH](https://pmc.ncbi.nlm.nih.gov/tools/oai/)，XML 結構參考 [JATS article](https://jats.nlm.nih.gov/archiving/tag-library/1.4/element/article.html)，UI 測試依 [Streamlit AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest)。
