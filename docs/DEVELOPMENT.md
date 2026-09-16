# 開發與驗收紀錄

日期：2026-09-14。依根目錄 `DEVELOPMENT_PLAN.md` 與原始一頁作業 PDF 執行。使用者提供的 `DEVELOPMENT/_PLAN.md` 並不存在，因此使用已找到的根目錄方案，未改寫原方案。

## P0 對應

| 作業需求 | 完成內容 | 證據 |
| --- | --- | --- |
| R1 個人展示 | 五分鐘操作流程、方法解說及限制 | `docs/DEMO.md` |
| R2 生成式 AI 協助 | Codex 實作、測試與文件；不冒稱學生已人工覆核 | 本紀錄、句界標註 provenance |
| R3 生醫 XML | 15 篇真實 PMC 全文、CC 授權與來源 manifest | `data/raw`、`reports/corpus_inventory.json` |
| R4 關鍵字全文搜尋 | 自建倒排索引、單詞／AND／OR，涵蓋正文 | 合成測試、50 組逐篇掃描比對、body-only 驗證 |
| R5 可理解的視覺顯示 | 繁中 Streamlit、片段、轉義高亮、章節選擇、分頁 | 實際瀏覽器操作及 AppTest |
| R6 文件統計 | 含／不含空白字元、單字、句子、區塊明細 | 手算測試及 UI 數值 |
| R7 智慧句界 | 規則保護縮寫、小數、URL／DOI、引號與段落尾 | 合成測例、30 段真實參考、已知失敗案例 |
| R8 自建 matching | 自行寫 postings 及集合匹配；留獨立 search 模組 | `ir_hw1/index.py`、`ir_hw1/search.py` |
| R9 description/results/demo | 系統方法、實測結果、demo 指南 | `docs`、`reports`、README |

## 實作過程的重要修正

- codebase-memory 探索起點為空程式專案；使用 Verify 層級核對路徑及圖譜覆蓋，原始 generation 為 `2026-09-14T03:44:30Z`。新程式由 watcher 更新圖譜；程式來源與功能測試是驗證依據，乾淨 coverage 不代表形式上的完整性證明。
- 官方 OAI 可以傳回未標明 CC 的可探勘全文；下載後先檢查授權。本次排除 94 筆此類文章，保留失敗紀錄與本機 rejected 原檔，不把它們算作展示語料。達請求上限另留下 1 筆 download_failed。
- 補充使用已確認的 `aidsresther` 集合取得 11 篇 CC 全文，與先取得的 4 篇合成固定 15 篇集合。11 篇集中於 HIV／AIDS，另含 TBM、內分泌、心血管與自行車傷害／公共衛生；不宣稱具代表性抽樣。
- requests 預設 CA 在本機驗證失敗，改用 truststore 系統信任庫，保留憑證檢查。
- 解析真實引用時發現 `TBM2` 這類行內引用黏字，於引用／連結邊界補空白，重新解析 15 篇並建索引；所有正式結果使用修正後文字。
- UI 首頁頂端原有輕微裁切，調整上方留白；窄視窗側欄覆蓋內容，改為頁面內橫向導覽，正式瀏覽器重新啟動後核對。

## P1 評估與待辦

P0 已完成並優先驗證。2026-09-14 追加完成 P1 的 Porter stemming 開關與原詞／詞幹比較：採 NLTK 3.9.2 的 MARTIN_EXTENSIONS、兩組索引同檔保存、CLI `--stemming`、UI 即時切換與原文位置高亮。原方案未改寫。

停用詞設定比較、TF-IDF cosine、詞頻圖、專用搜尋 CSV 匯出保留到後續；不將既有 Streamlit 表格匯出算成完成這些功能。尚未擴充到 100–300 篇，也未做大規模效能或 relevance judgments。

交付後仍需本人處理：依課堂講義核對 basic matching scheme、人工覆核句界參考、確認課程平台提交方式／確切截止時間、進行個人展示練習。這些不阻礙現有 P0 系統在本機執行。

原始作業 PDF 說明生成式 AI 可協助實作，強調個人能展示系統；本紀錄只描述實際協助，沒有代稱學生已完成個人理解或人工評分。
