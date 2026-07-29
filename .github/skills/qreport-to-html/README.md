# qreport-to-html Skill

品質分析レポート Markdown（`qreport-*.md`）を、ビジュアルリッチな HTML レポートに変換する Skill です。

KPI メトリクスカード・SVG 折れ線グラフ・機能別/担当者障害区分テーブル・根本原因アコーディオン・推奨アクション2分類を含む、サイドバーナビ付きの HTML を生成します。

---

## 前提条件

| 項目 | 要件 | 補足 |
|------|------|------|
| Python | **3.8 以上** | 追加の `pip install` は不要（標準ライブラリのみ使用） |
| GitHub Copilot CLI | インストール済み | Skill として呼び出す場合に必要 |
| 入力ファイルの文字コード | **UTF-8** | `qreport-*.md` が UTF-8 で保存されていること |
| OS | Windows / macOS / Linux | いずれも動作可 |

### Python バージョン確認

```powershell
python --version
# Python 3.8.x 以上であればOK
```

---

## 移植方法

このフォルダ（`qreport-to-html/`）を、移植先リポジトリの `.github/skills/` 以下にそのままコピーするだけです。

### コピーするファイル

```
.github/
└── skills/
    └── qreport-to-html/        ← このフォルダごとコピー
        ├── README.md            ← 本ファイル
        ├── SKILL.md             ← Skill 定義（Copilot CLI が読み込む）
        └── convert.py           ← 変換スクリプト本体
```

### 手順

```powershell
# 移植先リポジトリのルートで実行
# 1. フォルダ作成
New-Item -ItemType Directory -Force -Path ".github\skills\qreport-to-html"

# 2. ファイルをコピー（コピー元パスは環境に合わせて変更）
Copy-Item ".\path\to\qreport-to-html\*" ".github\skills\qreport-to-html\" -Recurse
```

> **注意:** `SKILL.md` と `convert.py` の両方が揃っていないと動作しません。

---

## Skill 実行方法

### 方法 1: Copilot CLI から呼び出す（推奨）

Copilot CLI のチャットで `/skills add` でこの Skill を登録し、`/skills list` で確認後に呼び出します。

```
# ① Skill を登録
/skills add

# ② 登録済み Skill を確認（一覧に qreport-to-html が表示されればOK）
/skills list

# ③ Skill を呼び出す
qreport-to-html を使って qreport-20260603220800694.md を HTML に変換して
```

### 方法 2: Python スクリプトを直接実行する

```powershell
# 基本（出力先はスクリプトが自動決定）
python .github\skills\qreport-to-html\convert.py <入力ファイル.md>

# 例
python .github\skills\qreport-to-html\convert.py qreport-20260603220800694.md

# 出力先を明示的に指定する場合
python .github\skills\qreport-to-html\convert.py qreport-20260603220800694.md output.html
```

### 方法 3: VS Code の GitHub Copilot Chat から実行する

VS Code に GitHub Copilot 拡張機能がインストールされている場合、Copilot Chat から直接呼び出せます。

**① Copilot Chat を開く**

```
Ctrl + Alt + I  （Windows / Linux）
Cmd  + Shift + I （macOS）
```

または メニュー → **View → GitHub Copilot Chat**

**② チャットで Skill を呼び出す**

Copilot Chat のプロンプトに以下のように入力します。

```
qreport-to-html を使って qreport-20260603220800694.md を HTML に変換して
```

> **補足:** `.github/skills/qreport-to-html/SKILL.md` がワークスペースに存在する場合、
> Copilot はその定義を参照して `convert.py` の実行手順を自動的に判断します。
> ファイルパスは VS Code で開いているフォルダ（ワークスペースルート）からの相対パスで指定してください。

**③ ターミナルで実行確認**

Copilot が提案するコマンドを VS Code 内蔵ターミナル（`` Ctrl + ` ``）で実行し、出力 HTML をブラウザで確認します。

### 出力ファイル

| 項目 | 内容 |
|------|------|
| 出力先 | 入力ファイルと同じディレクトリ |
| ファイル名 | 入力ファイル名の拡張子を `.html` に変えたもの |
| 文字コード | UTF-8 |

**例:** `qreport-20260603220800694.md` → `qreport-20260603220800694.html`

---

## 生成される HTML の構成

| セクション | 内容 |
|-----------|------|
| サイドバー | ページ内ナビゲーション（全セクションへスムーズスクロール） |
| 総合見解 | 品質状況バッジ（△/○/×）・見出し・リード文 |
| 工程数値 | KPI メトリクスカード × 4（達成率バー付き・色分け） |
| 重点問題 | 真の問題点・特異点・推奨対策の 3 カード |
| 集計表 | 機能別バグ総数・担当者障害区分（2カラム）＋原因区分別構成（full-width） |
| 時系列 | SVG 折れ線グラフ（新規=実線/継続=破線/解消=点線）＋傾向分析 |
| 根本原因 | 開閉式アコーディオン（特異点ごとの原因と対策） |
| 直近分析 | 集計テーブル（2カラム）・根本原因アコーディオン・対策案の3ブロック |
| 推奨アクション | 最優先（即時実行）・仕組み化の 2 カラム分類 |
| 分析上の注意 | 未入力情報・判定の見方（評価結果の理由を含む） |

### 折れ線グラフの凡例

| 線種 | 色 | 意味 |
|------|----|------|
| 実線 | 🔵 青 | 新規バグ |
| 破線 | 🟡 琥珀 | 継続バグ |
| 点線 | 🟢 緑 | 解消バグ |

---

## トラブルシューティング

| 症状 | 原因 | 対処 |
|------|------|------|
| `Error: File not found` | 入力ファイルのパスが間違っている | ファイルパスを確認する |
| 文字化け | 入力ファイルが UTF-8 以外 | ファイルを UTF-8 で保存し直す |
| セクションが「データなし」 | Markdown の構造が異なる | `qreport-*.md` は Copilot 品質分析エージェント（02_quality-analysis）が出力したものを使用する |
| `SyntaxError` / `python: command not found` | Python 3.8 未満、または未インストール | Python 3.8 以上をインストールする |
