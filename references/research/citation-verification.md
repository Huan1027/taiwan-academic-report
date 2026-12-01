# 文獻與主張查證

優先用 DOI 註冊記錄、出版方與官方指引。以 [書目範例](../../assets/examples/citations.example.json) 送入 `verify_citations.py`，預設離線。連線依授權加 `--online --public-bibliography`，只送 DOI、PMID 或 arXiv ID。工具查詢 [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)、[DataCite](https://support.datacite.org/docs/api-get-doi)、[PubMed E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25501/) 或 [arXiv API](https://arxiv.org/help/api/user-manual)。可按任務查 [OpenAlex](https://docs.openalex.org/)、[DOI resolver](https://doi.org/) 及出版方。保留實際端點與查核時間。

核對標題、作者順序、年份、期刊、卷期、頁碼／文章編號、DOI 與撤稿更新。書目真實性和主張支持分開。人工主張評估附來源位置與摘要／全文範圍，資料未取得即 Unverified。兩家註冊機構查無紀錄、無 DOI、連線失敗均保留各自狀態。作者縮寫或線上先刊造成差異時列出來源與版本。
