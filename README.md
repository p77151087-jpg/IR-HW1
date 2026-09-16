# IR-HW1 生醫文章全文搜尋

Python + Streamlit 的本機全文搜尋系統，繁體中文介面、英文 PMC 文章。自行實作 Unicode 分詞、倒排索引、Boolean AND／OR、原文位置高亮及規則斷句。

搜尋頁提供 **「Porter 詞幹還原」開關**，預設關閉。先搜尋 `therapies`，再切換開關：固定 15 篇語料由原詞模式的 1 篇變為詞幹模式的 10 篇。切換會立即更新已提交的查詢；改動搜尋框後仍需按「搜尋」。結果增加代表匹配範圍擴大，不代表相關性一定提高。

原詞與 Porter 兩組索引一併保存在 `data/index.json`，切換不重建；新增／更新文章時同步建立。文章只保存一份，高亮顯示原字詞，字元、單字及句子統計保持原定義。Porter 使用 NLTK 3.9.2 的 `MARTIN_EXTENSIONS`，不需下載語料或模型；只處理純英文字母 token，數字、連字號詞、撇號詞及非 ASCII 詞維持原詞。既有單索引在網站下次重新整理時自動升級；CLI 使用者先執行 `build`。

交付包含 **15 篇真實、有 Creative Commons 授權的全文 XML**、文章快照及已建好的索引。準備好 Python 環境後，不必再下載資料即可展示。主要搜尋涵蓋標題、摘要、正文、圖說與表格文字。

## 快速開始（Windows PowerShell）

在 Python 3.13 環境驗證；本次實測為 Python 3.13.14、Windows 11。所有直接與間接依賴版本鎖定於 `requirements.txt`。

```powershell
Set-Location -LiteralPath 'C:\成大專案\IR-HW1'
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

開啟 <http://127.0.0.1:8501>。使用終端機的 `Ctrl+C` 關閉；再次執行最後一行便可重啟。無須啟用 PowerShell 虛擬環境腳本，也無須改 ExecutionPolicy。若 8501 已在執行本系統，直接開啟網址即可；可用 `--server.port 8502` 指定另一埠。

本次交付由 Codex 在背景啟動離線 demo；如需關閉這個背景程序，可執行 `scripts\stop_demo.ps1`（會核對 PID、專案 Python 路徑及啟動命令才停止），或請 Codex 停止。自行從終端機啟動的程序使用 `Ctrl+C`。

本機已建立 `.venv`；交付或搬移專案時**不要搬移 `.venv`**，應以上述指令重新建立。程式依 `app.py` 的位置定位資料，並支援環境變數 `IR_HW1_DATA_DIR` 改用其他資料目錄。

## 資料下載

展示使用隨附固定清單。下載至另一個目錄可避免改動既有 demo：

```powershell
$demoIds = Get-Content -LiteralPath resources\demo_pmcids.txt
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli --data-dir data-new download --count 15 --pmcids $demoIds
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli --data-dir data-new build
```

下載器會自動匯入成功文章。網站啟動或重新整理時會自動更新索引；若只使用 CLI 搜尋，則執行上面的 `build`。使用 `data-new` 時，先設定 `$env:IR_HW1_DATA_DIR = 'data-new'` 再啟動網站。既有 PMCID 預設跳過；`--refresh` 重新取得並更新該文章。

也可利用官方 OAI 集合探索資料，例如本次已驗證的 AIDS Research and Therapy 期刊集合：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli download --count 10 --set aidsresther --from-date 2024-01-01 --until-date 2025-12-31
```

不指定 `--set` 時使用 `pmc-open`。日期是 **OAI 更新日期**，不是出版日期。`download_state.json` 保存集合、日期、待處理 PMCID 與 resumptionToken；相同查詢接續執行。若伺服器 token 過期，先備份並移走該狀態檔，再重新探索；成功的文章會去重。

遵循 [PMC 開發者規範](https://pmc.ncbi.nlm.nih.gov/tools/developers/) 與 [OAI-PMH 文件](https://pmc.ncbi.nlm.nih.gov/tools/oai/)（核對日期 2026-09-14）：使用目前的 `https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/`、`metadataPrefix=pmc`；單線、至多每秒一請求，gzip/deflate，429／5xx／連線錯誤最多三次嘗試，遵守 Retry-After，單次執行最多 100 次 HTTP 嘗試。以每個作業系統使用者的檔案鎖避免同時啟動多個下載器。

官方要求超過 100 次請求的批次避開美東週一至週五 05:00–21:00，不能透過重複啟動小批次規避；若擴充到數百篇，請自行安排離峰。本次超過 100 次的資料準備在美東離峰完成。未使用舊 FTP 或 OA Web Service；它們已於 [2026 年 8 月服務變更](https://pmc.ncbi.nlm.nih.gov/tools/cloud/)中淘汰。

CLI 使用作業系統憑證庫 `truststore`，保留 TLS 驗證。若仍有憑證錯誤，應修正 OS／組織 CA 設定；不要關閉憑證驗證。

## 本機 XML 匯入與重建

一般使用只要兩步：

1. 把 PMC 全文 `.xml` 檔直接放進專案的 `data/raw`，也就是 `C:\成大專案\IR-HW1\data\raw`。
2. 重新整理網頁（F5），或啟動／重啟網站。系統自動匯入新增、內容變更的 XML，必要時建立索引。

不需要另外建立 `C:\my-articles`，也不需要手動執行匯入或建索引指令。網站執行期間不持續監看資料夾；放好檔案後請重新整理。此流程完全使用本機檔案，不會自動下載文章。

只讀取 `data/raw` 直下的 XML（不遞迴；副檔名不分大小寫），目前不接受 PDF、Word 或一般文字檔。未變更的內容會略過；損壞檔案顯示原因，修正後重新整理即可重試。刪除原始 XML 不會自動刪除已保存的文章。

若需要從其他資料夾匯入，或只使用 CLI，可選擇以下進階指令：

```powershell
# 匯入一個檔案或資料夾中的 *.xml（不遞迴）
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli import data\raw
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli build
```

支援 JATS、OAI 包裝、namespace、多篇包裝、巢狀段落、行內標籤與獨立 floats-group。必須有唯一 PMCID、標題與實際正文。拒絕外部實體、外部 DTD 存取及超過 25 MiB 的 XML。壞檔案列入 manifest，成功文章保留。相同 PMCID 與內容去重，內容更新則替換後重建索引。

外部本機 XML 會複製至 `data/raw/local-<hash>.xml`；使用者應確認匯入檔案的使用權利。缺授權的本機檔案可匯入，但 manifest 會記錄提醒。**官方下載的主要 demo 語料**則需有可辨識的 CC 授權 URL 與英文正文，未通過的檔案放在 `data/rejected`，不納入搜尋，也不隨版本控制分發。

每篇成功文章保留原始 XML SHA-256、來源 API URL、PMCID、PMID／DOI（若有）、授權全文及 URL、取得時間、語言。`manifest.jsonl` 保存歷次匯入／重複／更新／失敗事件。未知授權、缺正文、已刪除、無效 XML、下載失敗不會變成空文章。

## 指令與測試

```powershell
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli search 'cancer treatment' --mode AND
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli search 'cancer treatment' --mode OR
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli search 'therapies' --stemming
.\.venv\Scripts\python.exe -X utf8 -m ir_hw1.cli stats
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --junitxml=reports\pytest-results.xml
.\.venv\Scripts\python.exe -X utf8 scripts\verify_corpus.py
.\.venv\Scripts\python.exe -X utf8 scripts\evaluate_sentences.py
.\.venv\Scripts\python.exe -m pip check
```

`tests/fixtures/synthetic.xml` 的 PMC1–PMC3 **是合成識別碼，並非真實 PMC 文章**，只在測試的暫存資料夾使用。真實語料測試依賴交付的 15 篇固定集合；若更換語料，相關預期值必須重新評估。

`verify_corpus.py` 核對 SHA、來源、解析結果、統計、50 組搜尋與逐篇掃描結果，產生實測時序與正文專屬詞；不會下載文章。測速只量 matching，片段、Streamlit rendering 與網頁傳輸不在 warm query 時間內。新程序載入量測包含 Python 模組載入，但沒有清除作業系統檔案快取。

`reports/sentence_gold.json` 是 **AI 閱讀標註的參考集，待學生人工覆核**。30 段依固定條件選取，10 段 development、20 段 test；分割單位是段落，不是文章。規則凍結後才建立標註及量測，沒有用這 20 段調參。它不是獨立人工金標，不可推論整體生醫文章的斷句準確率。`annotate_sentence_sample.py` 會覆蓋標註，人工修改後不要重跑它；只重跑評估器。

## 離線展示

資料準備完成後，正常啟動程式即不需網路。另提供可重現的測試啟動方式，阻擋該 Python 程序對 loopback 以外的 socket 連線：

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts\run_offline_demo.py
```

這不變更 Windows 防火牆或其他程式的連線。搜尋、全文、統計與斷句仍可操作；外部 PMC／授權連結需瀏覽器有網路。正式驗證也在全封鎖 socket.connect 的 AppTest 與新 Python 程序中完成。初次安裝套件及下載資料仍需網路。

## 文件與專案結構

- `app.py`：三個檢視——搜尋、文章詳情、語料概覽。
- `ir_hw1/`：XML 解析、分詞、斷句、統計、索引、匹配、高亮、持久化及 CLI。
- `data/raw/`、`data/processed/articles.jsonl`、`data/index.json`：可離線重載的固定資料。
- `resources/demo_pmcids.txt`：固定真實語料清單。
- [系統架構與方法](docs/SYSTEM.md)：演算法、統計範圍、規則與調整點。
- [實測結果與限制](reports/RESULTS.md)：合成測試、真實語料、效能與 UI 實測。
- [五分鐘個人 demo](docs/DEMO.md)：逐步操作與解說重點。
- [開發與 AI 協助紀錄](docs/DEVELOPMENT.md)：完成範圍、方案對應與後續事項。

原方案實際檔名是根目錄的 `DEVELOPMENT_PLAN.md`；本次遵照該檔與作業 PDF 執行，原方案未覆寫。所有 P0 及 P1 的 Porter 開關已實作。停用詞設定、TF-IDF、詞頻圖及專用搜尋結果 CSV 匯出暫緩；Streamlit 資料表內建的 CSV 下載可使用，但不宣稱完成 P1 搜尋匯出。
