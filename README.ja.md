# catalog-price-monitor

他店の商品カタログを表計算用のファイルに取り込み、前回の実行から変わった点
（値上げ・値下げ・新商品・取扱終了）を一覧にするツールです。

ポートフォリオ用のデモです。取得先は、スクレイピング練習用として公開されている
[books.toscrape.com](https://books.toscrape.com) です（[行儀のよい取得](#行儀のよい取得responsible-scraping)を参照）。

[English README](README.md)

## 課題（Problem）

小規模な小売事業者が、他店のカタログ（商品名・価格・在庫・評価）を Excel や
Google スプレッドシートで見たいとします。毎週ページを手で確認するのは手間がかかります。
役に立つのは全件の一覧よりも差分、つまり「何が値上がりし、何が値下がりし、
何が新しく出て、何がなくなったか」です。

## できること（What it does）

- **取得**: カテゴリ一覧 → 各カテゴリの一覧ページを全ページ（「next」リンクをたどる）
  → 必要なら各商品ページ（`--details`）。
- **項目**: `title`、`category`、`price_gbp`（数値）、`rating`（1〜5）、`availability`、
  `stock_count`、`upc`、`product_url`、`scraped_at`（UTC）。
  `stock_count` と `upc` は商品ページにしかないため、`--details` を付けたときに入ります。
- **出力**: CSV（BOM 付き UTF-8。Excel と Google スプレッドシートでそのまま開ける）と
  XLSX（見出しは太字で固定、フィルター付き、列幅を調整、価格は £ 表示の数値）。
  表計算ソフトが数式として実行してしまう文字列（先頭が `=`・`+`・`-`・`@`・タブ・復帰で、
  単なる数値ではないもの）には先頭に `'` を付けます。数値の列は数値のままです。
- **差分**: 2つのスナップショットを比べて `price_changes.csv` / `.xlsx` を出力します。
  分類は `new`・`removed`・`price_up`・`price_down` で、前後の価格と差額（£ と %）が入ります。
- **行儀**: robots.txt の確認、1件ずつ順番に取得、リクエスト間隔は1秒以上、
  タイムアウト、回数上限つきで間隔を延ばしながら再試行、汎用の User-Agent。
- **要約**: 実行ごとに件数・失敗数・所要時間を画面と `price_monitor.log` に出します。

## すぐ試す（Quick start）

Python 3.10〜3.13 に対応しています。開発と動作確認は Python 3.13（Windows 11）で行いました。
プロジェクトのフォルダで実行してください。

**Windows（PowerShell）**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m price_monitor scrape --categories "Travel,Poetry" --output output --name current
.\.venv\Scripts\python.exe -m price_monitor compare --previous sample_data/previous_snapshot_travel_poetry.csv --current output/current.csv --output output
```

（`py` ランチャーがない場合は、1行目を `python -m venv .venv` にしてください。）

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest
python -m price_monitor scrape --categories "Travel,Poetry" --output output --name current
python -m price_monitor compare --previous sample_data/previous_snapshot_travel_poetry.csv --current output/current.csv --output output
```

取得の手順で送るリクエストは4回（robots.txt、トップページ、カテゴリ2ページ）で、
約5秒かかります。`output/current.csv`、`output/current.xlsx`、`output/price_changes.csv`、
`output/price_changes.xlsx`、`output/price_monitor.log` ができます。

ほかの例:

```bash
python -m price_monitor categories                       # カテゴリ名の一覧
python -m price_monitor scrape --output output           # 全カタログ（一覧ページのみ、約80ページ、約2分）
python -m price_monitor scrape --categories "Mystery" --max-pages 1 --details --output output
```

## 出力例（Sample output）

[`sample_output/`](sample_output) の中身は、2026-11-27 に実際に実行した結果です。

**データの出典:** 見本のデータは、スクレイピング練習用に公開されているサンプルサイト
books.toscrape.com から取得しました。書名とカテゴリはサイトの掲載どおりです。価格と評価は
サイトが無作為に付けたもので（トップページにその旨の記載があります）、実際の意味はありません。


| ファイル | コマンド | 結果 |
| --- | --- | --- |
| `books_all_listing.csv` / `.xlsx` | `scrape --output sample_output --name books_all_listing` | 1,000件、50カテゴリ、一覧80ページ、リクエスト82回、失敗0、117.0秒 |
| `books_details_travel_poetry.csv` / `.xlsx` | `scrape --categories "Travel,Poetry" --details --output sample_output --name books_details_travel_poetry` | 30件、一覧2ページ＋商品30ページ、リクエスト34回、失敗0、45.4秒 |
| `price_changes.csv` / `.xlsx` | `compare --previous sample_data/previous_snapshot_travel_poetry.csv --current sample_output/books_details_travel_poetry.csv --output sample_output` | price_up 2、price_down 2、new 2、removed 1、変化なし 24 |
| `price_monitor.log` | 上記の実行ログ | |

`books_details_travel_poetry.csv` の先頭（URL はここでは短縮）:

| title | category | price_gbp | rating | availability | stock_count | upc | product_url | scraped_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| It's Only the Himalayas | Travel | 45.17 | 2 | In stock | 19 | a22124811bfa8350 | …/its-only-the-himalayas_981/index.html | 2026-11-27T07:42:06Z |
| Full Moon over Noah’s Ark: An Odyssey to Mount Ararat and Beyond | Travel | 49.43 | 4 | In stock | 15 | ce60436f52c5ee68 | …/full-moon-over-noahs-ark-…_811/index.html | 2026-11-27T07:42:07Z |
| See America: A Celebration of Our National Parks & Treasured Sites | Travel | 48.87 | 3 | In stock | 14 | f9705c362f070608 | …/see-america-…_732/index.html | 2026-11-27T07:42:08Z |

`price_changes.csv`:

| change_type | title | category | previous_price_gbp | current_price_gbp | price_diff_gbp | price_diff_pct |
| --- | --- | --- | --- | --- | --- | --- |
| price_up | A Light in the Attic | Poetry | 46.52 | 51.77 | 5.25 | 11.3 |
| price_up | It's Only the Himalayas | Travel | 42.17 | 45.17 | 3.0 | 7.1 |
| price_down | Olio | Poetry | 25.98 | 23.88 | -2.1 | -8.1 |
| price_down | The Great Railway Bazaar | Travel | 35.04 | 30.54 | -4.5 | -12.8 |
| new | Booked | Poetry | | 17.49 | | |
| new | Under the Tuscan Sun | Travel | | 37.33 | | |
| removed | Discontinued Demo Title (invented for the demo) | Poetry | 19.99 | | | |

**「前回分」スナップショットについて:** この練習用サイトは価格が変わらないため、
実際に2回取得して比べても差分は出ません。そこで
`sample_data/previous_snapshot_travel_poetry.csv` は、実際の取得結果を
[`scripts/make_demo_previous_snapshot.py`](scripts/make_demo_previous_snapshot.py)
で**意図的に加工したもの**です（価格4件を変更、2件を削除、架空の1件を追加、日付を1週間前に変更）。
比較の「今回分」は実データです。

## 構成（Project structure）

```
catalog-price-monitor/
├── price_monitor/
│   ├── __main__.py      # python -m price_monitor
│   ├── cli.py           # scrape / compare / categories コマンド、ログ、実行の要約
│   ├── config.py        # 取得先URL、User-Agent、間隔、タイムアウト、再試行、列の設定
│   ├── fetcher.py       # robots.txt の確認、リクエスト間隔、タイムアウト、再試行
│   ├── parsers.py       # カテゴリ・一覧・商品ページの BeautifulSoup セレクター
│   ├── scraper.py       # カテゴリ → ページ →（必要なら）商品ページの順に取得
│   ├── export.py        # CSV（BOM 付き UTF-8）と書式付き XLSX
│   └── compare.py       # スナップショットの差分: new / removed / price_up / price_down
├── tests/               # pytest（ネットワーク不要）。fixtures/ は手書きの小さな HTML
├── sample_data/         # 差分の実演用に加工した「前回分」
├── sample_output/       # 上記の実行で得た実際の出力
├── scripts/             # 実演用スナップショットを作る補助スクリプト
├── .github/workflows/ci.yml
├── pytest.ini           # pytest の設定
├── requirements.txt     # 実行に必要なライブラリ（バージョン固定）
└── requirements-dev.txt # ＋ pytest
```

## 設定（Configuration）

コマンドラインのオプション（`python -m price_monitor <コマンド> --help` で全部表示）:

| オプション | コマンド | 既定値 | 意味 |
| --- | --- | --- | --- |
| `--output` | scrape, compare | `output` | 出力フォルダ（なければ作成） |
| `--name` | scrape | `catalog_<UTC時刻>` | 拡張子なしのファイル名 |
| `--categories` | scrape | すべて | カンマ区切りのカテゴリ名（大文字小文字は区別しない） |
| `--max-pages` | scrape | すべて | **カテゴリごとの**一覧ページ数の上限 |
| `--details` | scrape | なし | 各商品ページも開く（`upc`・`stock_count` が入る。1商品につき1リクエスト増える） |
| `--delay` | scrape, categories | `1.0` | リクエスト間隔（秒）。1未満は受け付けない。robots.txt の `Crawl-delay` の方が大きければそちらを使う |
| `--timeout` | scrape, categories | `15` | タイムアウト（秒） |
| `--retries` | scrape, categories | `3` | タイムアウト・接続エラー・429・5xx のときの追加試行回数（待ち時間 2秒・4秒・8秒。`Retry-After` があれば従う。最大60秒） |
| `--previous`, `--current` | compare | 必須 | 比べるスナップショット（`scrape` で作った CSV か XLSX） |
| `--log-level` | 全コマンド（コマンド名の前に指定） | `INFO` | `DEBUG`・`INFO`・`WARNING`・`ERROR` |

取得先URLや User-Agent などの固定値は `price_monitor/config.py` にあります。

`scrape` の終了コード: `0` 成功、`2` 完了したが一部のリクエストが失敗したか解析できない項目があった
（ファイルは出力し、詳細はログに記録）、`1` 1件も取れなかったか中断。
cron や Windows のタスク スケジューラから実行して通知につなげやすくしています。

スナップショット間の商品の対応付けは `product_url` で行います。

## テスト（Tests）

```bash
python -m pytest
```

66件。ネットワークにはアクセスしません。偽の HTTP セッションが、`tests/fixtures/` にある
手書きの小さな HTML（対象サイトの構造＝クラス名とリンクだけをまねたもの）を返します。
確認している内容: 価格・評価・在庫の解析（`Â£` の文字化けや桁区切りを含む）、ページ送り、
カテゴリの絞り込み、`--max-pages`、商品ページの情報の統合、再試行と待ち時間、`Retry-After`、
リクエスト間隔、robots.txt による拒否・403・Crawl-delay、他ホストへのアクセス拒否、
リダイレクト（同じホスト内だけ・robots.txt を確認・回数に上限）、CSV の文字コードと引用符、
数式の無効化、XLSX の書式、出力ファイルが開かれているときのエラー表示、差分の4分類。

CI（`.github/workflows/ci.yml`）は同じテストを Ubuntu 上の Python 3.10・3.11・3.12・3.13 で実行します。
CI から対象サイトへはアクセスしません。

## 行儀のよい取得（Responsible scraping）

取得前に **2026-11-27（UTC 07:32）** に確認した内容:

- books.toscrape.com のトップページに次の表示があります: *"Warning! This is a demo website for web
  scraping purposes. Prices and ratings here were randomly assigned and have no real meaning."*
  （スクレイピング用のデモサイトであり、価格と評価は無作為に付けたもので意味はない、という趣旨）
- `https://books.toscrape.com/robots.txt` は **HTTP 404**（robots.txt は公開されていない）でした。
  RFC 9309 と Python の `urllib.robotparser` では、4xx の応答は取得の制限なしとして扱います。
  `Crawl-delay` の指定もありません。

ツールの動き:

- 最初に robots.txt を取得し、各ページの前に `urllib.robotparser` で可否を確認します。
  robots.txt が 401・403・5xx を返すか到達できない場合は、何も取得しません。
- 並列にせず1件ずつ、1秒以上の間隔で取得します。
- タイムアウトを設け、再試行は回数に上限をつけて、間隔を延ばしながら行います。
- User-Agent は汎用の `catalog-price-monitor-demo/1.0` で、個人情報は含みません。
- 設定したホスト以外の URL は取得しません。リダイレクトは自動では追いません。行き先が同じホストで、
  robots.txt で許可されている場合だけ追い（連続5回まで）、それ以外は取得せずに失敗として数えます。
- 商品ページは `--details` を付けたときだけ開きます。上の出力例では2カテゴリ（30ページ）だけで行い、
  全商品の詳細は取得していません。

**他のサイトに使う前に、** そのサイトの利用規約と robots.txt を読み、データを集めてよいことを確認し、
間隔は1秒以上を保ち、必要な分だけを取得してください。公式の API やデータ提供があればそちらを優先してください。

## 制限事項（Limitations）

- 解析部分は books.toscrape.com のページ構造に合わせています。他のサイトではセレクターの書き換えが必要です
  （下記参照）。構造が変わって解析できない商品は、処理を止めずに飛ばして「skipped items」として数えます。
- JavaScript で商品を表示するページには対応していません（ヘッドレスブラウザは使っていません）。
- Google スプレッドシートへの直接書き込みは含めていません（Google の資格情報が必要なため）。
  CSV はそのまま Google スプレッドシートに取り込めます（ファイル → インポート）。
- 練習用サイトの評価・在庫表示・価格は無作為で、実行ごとに変わりません。
- 商品は URL で対応付けます。サイトが商品の URL を変えると、その商品は removed と new に分かれて出ます。
- 定期実行の仕組みは含めていません。cron や Windows のタスク スケジューラから実行してください。
- 出力ファイルを Excel で開いたままにしていると、Windows では上書きできません。その場合は1行のメッセージを
  表示して終了コード `1` で止まります。ファイルを閉じてから実行し直してください。
- Windows でプロジェクトを非常に深いフォルダに置くと、パス長の制限で `.venv` 内の一部のライブラリが
  読み込めないことがあります。`C:\work\catalog-price-monitor` のような短いパスに置いてください。

## 自分のサイト向けに変える（Adapting this to your site）

1. 対象サイトの規約と robots.txt を確認する（上記参照）。
2. `price_monitor/config.py` の `BASE_URL` を設定する。
3. `price_monitor/parsers.py` の先頭にある CSS セレクター（`SEL_CATEGORY_LINKS`、`SEL_PRODUCT`、
   `SEL_PRICE`、`SEL_NEXT_PAGE` など）を書き換え、必要なら通貨の形式に合わせて `parse_price` を直す。
4. 新しいページの構造をまねた小さな HTML を手で作って `tests/fixtures/` に置き、解析のテストを直す。
5. `--categories` や `--max-pages` で小さく取得し、数件をサイトの表示と見比べる。

拡張案: サービスアカウントを使った Google スプレッドシートへの書き込み（`gspread`）、
`price_changes.csv` が空でないときのメールや Slack への通知、履歴グラフのための SQLite への保存、
URL ではなく SKU や UPC での対応付け。

## ライセンス

MIT。[LICENSE](LICENSE) を参照してください。
