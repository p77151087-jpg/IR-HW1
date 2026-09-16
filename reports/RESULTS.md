# 實測結果與限制

測試日期：2026-09-14（Asia/Taipei）。所有數字來自本機實際執行；合成測例、真實語料與句界參考分開記錄。

## 完成狀態

P0 已完成：官方 PMC XML 下載、本機匯入、全文解析、來源／授權 manifest、分詞、倒排索引、單詞／AND／OR、片段高亮、全文閱讀、統計、句子清單、語料概覽、錯誤處理、重載與離線展示。

P1 的 Porter 開關已追加實作，驗證見文末。停用詞選項、TF-IDF 排名、詞頻圖、專用搜尋 CSV 匯出尚未實作。下文既有測速與索引大小是原詞單索引版本的歷史結果；未聲稱相關性排名、語意搜尋或課堂方法已最終核對。

## 功能測試

**54 passed**。原環境與依 `requirements.txt` 全新安裝的 `tmp/repro-venv` 均通過；最終介面版本的全新環境重跑為 2.56 秒。`pip check`：No broken requirements found。機器可讀結果為 [pytest-results.xml](pytest-results.xml) 與 [pytest-clean-env.xml](pytest-clean-env.xml)。

| 測試類型 | 實際結果 |
| --- | --- |
| 合成 AND／OR | D1=癌症詞、D2=癌症與治療、D3=治療；AND 只有 D2，OR 全部三篇 |
| 查詢邊界 | 大小寫、重複詞、AND 含未知詞、OR 含未知詞、空白、純標點、無結果均符合定義 |
| 統計手算 | `IL-6\nDose 3.5 mg.` = 17 字元／14 不含空白／4 單字／1 句 |
| 合成分句 | 稱謂、小數、Fig.、E. coli、et al. 非句尾／句尾、URL／DOI、姓名、引號、括號、連續標點、段落尾 |
| XML | namespace、OAI 包裝、巢狀段落、inline markup、引用黏字、floats 重複 id、表格、back matter 分離 |
| 匯入與下載 | 重複／更新、壞 XML、缺正文、PMCID 不符、外部實體拒絕、未知授權隔離、timeout、429／503 退避、永久 HTTP 錯誤、請求上限、resumptionToken 接續與失敗保留進度 |
| 保存 | JSON 快照重載、語料變更或前處理版本不一致時拒絕舊索引、缺資料／壞索引提示 |
| Streamlit | 合成及真實查詢→開啟文章→全文統計→語料概覽；空查詢、無結果、沒有資料情境 |
| 離線與重啟 | 全封鎖 socket.connect 的 AppTest、新 Python 程序、實際停止服務後重啟並用瀏覽器查詢 |

下載重試與若干異常情境用 mock HTTP 測試，未對 PMC 發送故意的 429、5xx 或大量失敗請求。合成 fixture 與暫存 corpus 不混入真實 `data/raw`。

## 真實語料

| 項目 | 實測 |
| --- | ---: |
| 有效全文 XML | 15 篇 |
| CC BY 4.0／CC BY-NC 4.0 | 14／1 篇 |
| 原始 XML 總大小 | 1,394,785 bytes |
| 索引詞數 | 7,707 |
| 總單字數 | 55,164 |
| 總句子單位 | 2,242 |
| JSON 索引大小 | 1,528,112 bytes |

每篇均有可解析正文，原始檔 SHA、來源 URL、PMCID、授權及取得時間已核對。[語料清單](corpus_inventory.json) 保留每篇授權全文及各項統計。固定 corpus fingerprint：`dc786090172376eaf94e8c965304670e89a8af5340dd30e7820677d8b79fe34a`。

首批 pmc-open 篩選有 94 筆未提供本工具接受的 CC URL，已記為 failed 並置於本機 `data/rejected`；它們不在交付的 15 篇搜尋集合中，也不隨版本控制分發。另 1 筆因到達每次執行 100 次請求上限而留下 download_failed。這些是實際資料準備歷史，並非語料中有 95 篇壞文章。15 篇初次 imported，引用文字修正後又有 15 筆 updated。

11 篇來自 AIDS Research and Therapy，其他包含 TBM、心血管、內分泌與自行車傷害／公共衛生。屬小型方便展示的集合，不是均衡、隨機或完整生醫語料。

## 搜尋正確性與正文專屬詞

25 個固定查詢 × 2 模式，共 **50 組**，均與採相同 tokenizer 的逐篇掃描集合一致。逐篇掃描獨立於倒排索引集合運算，但共享 tokenizer，故此比對不單獨證明 tokenizer 的正確性；tokenizer 另有手算測例。

| 真實查詢 | 模式 | 結果 |
| --- | --- | --- |
| `cancer treatment` | AND | 1 篇：PMC7617276 |
| `cancer treatment` | OR | 13 篇 |
| `therapies` | AND | 1 篇：PMC7616680 |
| `nonexistentxyz` | AND／OR | 0 篇 |
| 空字串或 `...` | AND／OR | 0 篇及輸入提示 |

`therapies` 在 **全部 15 篇的標題與摘要中均不存在**，但在 PMC7616680 的正文 b4（Introduction）出現，offset 為 `[358, 367)`；搜尋片段及文章高亮均能定位。其他文章的獨立正文詞也保存在 [verification.json](verification.json) 的 body_only 欄位。

## 效能

Windows 11 build 26200、Python 3.13.14、Intel64 Family 6 Model 183。這次測速使用修正後的相同固定資料，沒有額外大型語料。

| 指標 | 實測 |
| --- | ---: |
| 建立倒排索引（不含下載及 XML 匯入） | 0.1223 秒 |
| 本程序首次讀取及完整 corpus 檢查 | 72.04 ms |
| 新 Python 程序載入（含 import；3 次） | 160.76 / 161.68 / 156.79 ms |
| 載入後 matching median | 0.00490 ms |
| 載入後 matching p95 | 0.00700 ms |
| 載入後 matching 樣本數 | 1,000 |

warm matching 不包含高亮、片段、UI rendering 或瀏覽器傳輸，不能把它當成整個網頁回應時間。新程序載入沒有清除 OS 磁碟快取，不稱為真正冷磁碟量測。以上數值僅對這台電腦的 15 篇資料成立；再次執行會有時序變動。

## 句界評估

參考集為 15 篇中每篇選第一段與最後一段符合條件的正文（180–700 字元、至少兩個句點），共 30 段；10 段 development、20 段 test。**標註由 AI 閱讀原文後輸入，並非獨立人工金標；需學生覆核。** 規則在選樣標註前已固定，未依這 20 段結果修改規則。段落級拆分仍可能同文章出現在兩邊，且選樣偏好較短、結構清楚的段落。

| 集合與方法 | 段落 | Boundary P | Boundary R | Boundary F1 | 句數絕對誤差總和 |
| --- | ---: | ---: | ---: | ---: | ---: |
| development 規則法 | 10 | 1.0000 | 1.0000 | 1.0000 | 0 |
| development 每個句點切分 | 10 | 0.8158 | 1.0000 | 0.8986 | 7 |
| test 規則法 | 20 | 1.0000 | 1.0000 | 1.0000 | 0 |
| test 每個句點切分 | 20 | 0.8649 | 1.0000 | 0.9275 | 10 |

精確句界以區塊內終點 offset 比較，連段落末端也計入；同時記錄多切／漏切，沒有只比較句數。規則法在這組小型 AI 參考上無錯誤，不表示達到 100% 一般準確率。完整原文、參考終點、分割及 provenance 在 [sentence_gold.json](sentence_gold.json)，分項 TP／FP／FN 在 [sentence_evaluation.json](sentence_evaluation.json)。

另保留兩個**合成的已知失敗例**：`The U.S. Food and Drug Administration approved it.` 預期 1 句，規則切成 2 句；刻意以小寫開新句的 `Read the label etc. next we tested it.` 預期 2 句，規則合成 1 句。這兩個不混入真實段落評分。

## 真實瀏覽器與離線流程

Codex 內建瀏覽器實際操作本機 8501，已確認：AND 1 篇、OR 13 篇、結果第二頁、body-only 搜尋、開啟文章、摘要／正文、分句與區塊統計、語料概覽及匯入歷史。可閱讀原文中的高亮與頁面統計均有核對。

先停止原 Streamlit 程序，再執行 `scripts/run_offline_demo.py` 啟動新程序，保留完全相同的磁碟資料。該程序只允許 loopback socket.connect／connect_ex；對保留測試位址 192.0.2.1 的兩種連線方法均在實際呼叫前被阻擋。瀏覽器重新載入後仍能查 `therapies`，開啟 PMC7616680 並看到 42,505／36,372 字元、6,069 單字及 237 句。

這是**應用程序層的離線測試**，不是關閉整台 Windows 的網卡；沒有變更使用者網路或防火牆。外部來源按鈕不屬於離線功能。AppTest 另全封鎖 socket.connect，並由獨立 Python 程序證明不依賴記憶體快取。

最終 UI 改為頁面內橫向導覽，避免窄視窗側欄覆蓋內容；原環境功能結果、全新環境 54 項測試與最終離線瀏覽器流程均已通過。實際畫面：[首頁](screenshots/offline-home.png)、[正文命中](screenshots/offline-search.png)、[文章統計](screenshots/offline-detail.png)；文字快照：[離線 UI](ui-offline-snapshot.txt)。

## 剩餘事項與適用界線

- 2026-09-14 已追加「放 XML 到 data/raw、重新整理自動匯入建索引」功能；驗證細節見下節。
- 課堂 matching scheme 尚未提供，現採方案指定倒排索引＋AND／OR，需與講義核對。
- 請本人覆核句界標註並練習個人展示；未冒稱已完成人工評測。
- 搜尋預設不作 stemming，可開啟 Porter；尚無同義詞／基因名正規化、片語或語意匹配，依 PMCID 排序。
- 參考文獻及其他 back matter 不納入搜尋，沒有圖片 OCR、外部補充檔或公式語意。
- 句界縮寫與特殊大小寫仍有歧義；原 XML 的斷字、公式或標點缺失也會影響文字與統計。
- 未擴充到 100–300 篇、未量測大規模效能或檢索相關性，不宣稱 precision@k／recall。
- 已有的 `.venv` 僅供本機；移到其他電腦須依 README 重建環境。

## 2026-09-14 自動匯入與建索引追加驗證

原環境完整測試：`python -X utf8 -m pytest -q --junitxml=reports/pytest-results.xml`，**65 passed in 4.40s**。本次新增 11 項案例；上文的全新環境 54 項是先前版本的歷史結果，本次沒有重新安裝依賴。

合成測資全部放在 pytest 暫存資料夾，驗證 raw-only 啟動、AND 結果、相同大小與修改時間但內容不同的更新、無變更時不重寫快照／索引／manifest、既存語料來源資訊保留、缺少／損壞／舊索引修復、壞 XML 不覆蓋成功文章與不重複寫失敗紀錄、修復後重新匯入、重複 PMCID、檔案大小上限、規則版本變更及 writer lock。AppTest 驗證放入新 XML 後 rerun 可找到新增文章、開啟統計，以及新工作階段沿用保存資料。同步單元案例封鎖 socket.connect，確認不需要網路。

實際瀏覽器另外使用獨立暫存語料目錄及 8502 測試程序，沒有在正式語料加入合成文章：

1. 只複製真實 `PMC7616680.xml` 到暫存 `raw`，沒有 processed 或 index；開啟網站後自動顯示新增 1 篇、1,618 詞。
2. 加入真實 `PMC7617276.xml`，只重新整理網頁，自動變成 2 篇、2,498 詞。
3. AND 搜尋 `cancer treatment` 命中剛加入的 PMC7617276；開啟全文顯示 4,685 單字、245 句。
4. 關閉 8502 程序並啟動全新程序，重新整理後仍為 2 篇、2,498 詞，沒有再次匯入或重建提示；[重啟 UI 紀錄](ui-raw-sync-restart.txt)。測試完成後關閉此臨時程序。
5. 正式 8501 已重新啟動離線 demo 並載入新介面，顯示 15 篇、7,707 詞及「放進 data/raw，再重新整理」提示。

操作界線：目前接受 PMC/JATS 全文 XML，非 PDF 或 Word；不遞迴子資料夾、不在背景持續監看。放檔後要重新整理或重啟。刪除原始 XML 不會自動刪除已保存文章；多份同 PMCID 的變更檔案按檔名處理，建議每篇保留一份 XML。每次 rerun 都會讀取 raw 雜湊並檢查快照；大量語料效能尚未量測。

## 2026-09-14 Porter 開關追加驗證

原環境完整測試：`python -X utf8 -m pytest -q --junitxml=reports/pytest-porter.xml`，**85 passed in 6.56s**。[測試紀錄](pytest-porter.xml)。新增依賴 NLTK 3.9.2 及其依賴，版本已列入 `requirements.txt`；`pip check` 通過。本次沒有重新驗證全新安裝環境，上文的 54 項全新環境結果屬歷史版本。

新增案例驗證：原詞／Porter 的 AND、OR、未知詞、空查詢、詞幹去重、tf 合併；混合字元及生醫連字號 token 保留；原文位置高亮與 HTML 轉義、統計不變；v1 或缺少／設定不相容的詞幹索引可自動重建且不重解析文章；raw 更新時同步更新兩組；CLI 開關；UI 即時切換、重設分頁、文章詳情與離線新工作階段。真實語料另有 7 查詢 × 2 匹配模式 × 2 詞形模式，共 28 組，與逐篇掃描詞集合一致；oracle 共用前處理，不代表獨立驗證 Porter 演算法。新 Python 程序在封鎖 socket.connect 後仍能執行兩種查詢。

原詞 postings 與擴充前完整相等，15 篇文章的所有既有統計相等。另逐一核對 **55,164 個詞幹 postings 位置**，切出的原文字串經相同正規化／Porter 規則後均符合詞幹，且每筆 tf 等於位置筆數。原詞索引 7,707 詞，詞幹索引 5,846 詞；兩組同檔為 **2,943,698 bytes**，先前單索引為 1,528,112 bytes。文章快照及 corpus fingerprint 不變。來源為 [Porter 比較資料](porter_comparison.json)。

| 查詢（AND） | 原詞模式篇數 | Porter 模式篇數 |
| --- | ---: | ---: |
| `therapies` | 1 | 10 |
| `patient` | 8 | 11 |
| `patients` | 10 | 11 |
| `treatments` | 1 | 13 |
| `connect` | 0 | 4 |
| `cancer treatment` | 1 | 1 |

這些數值只比較詞形匹配範圍，沒有人工判斷新增結果是否相關，因此不宣稱 precision／recall 或速度提升。兩組索引已建好，切換不寫入索引、不複製文章。Porter 規則與使用範圍見 [系統方法](../docs/SYSTEM.md)，操作方式見 [展示流程](../docs/DEMO.md)。

實際瀏覽器已在重啟後的本機離線展示程序驗證：Porter 關閉時 `therapies` 為 1 篇；直接開啟後變為 10 篇、查詢詞幹為 `therapi`，新增結果中的原字詞 `therapy` 正常高亮。開關、搜尋表單及結果在窄視窗可操作。
