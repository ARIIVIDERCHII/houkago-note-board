# 📓 放課後ノート共有ボード（Houkago Note Board）

高校生が放課後・テスト前・欠席時に、授業のまとめノートや黒板写真を気軽にシェアして復習できる Web 掲示板アプリです。  
**Flask × Azure App Service × Azure Table Storage × Azure Blob Storage** で構築しています。

## 主な特徴（高校生向けの工夫）
- **📕 赤シート暗記モード**：投稿文中の `[[キーワード]]` を赤いマスクで隠し、タップで1つずつ答え合わせができます。
- **✨ 板書「くっきり補正」＆全画面拡大**：暗い教室で撮った黒板写真も見やすく補正・拡大できます。
- **🔍 教科カラー × テスト区分 × 復習目安時間フィルタ**：通学中のスキマ時間に「1分〜3分で復習」ノートをすぐ探せます。
- **🙋 「ノート求む！」リクエスト対応**：「まとめノート」「板書写真」だけでなく、休んだ日のノート募集も投稿できます。
- **🙏 3種の学習リアクション＆コメント＆しおり**：「助かった！」「わかりやすい」「テスト出た！」リアクションと補足コメントを Azure Table Storage に保存します。

## 対応レベル
- 必須 1：要件定義（[requirements.md](requirements.md)）
- 必須 2：Azure App Service での公開
- 発展 3：Azure Blob Storage からの画像表示（パブリックアクセス無効環境でも安全な短期読み取り専用 SAS URL を自動生成）
- 発展 4：GitHub push による Azure App Service 自動公開（CI/CD）
- 発展 5：Flask による動的掲示板アプリケーション
- 発展 6：Azure Table Storage への投稿・リアクション・コメント永続化
- 発展 7：ノート・板書画像のアップロード機能（PNG/JPG/GIF/WebP・最大5MB・ファイル形式検証付き）

## セキュリティについて
本リポジトリは Public（公開）ですが、**接続文字列・SASトークン・発行プロファイル・シークレットキーは一切含めていません**。  
すべての接続情報は Azure App Service の「環境変数」またはローカルの `.env`（`.gitignore` 対象）から読み込みます。

## ローカル実行手順

```bash
python -m venv .venv
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

ブラウザで `http://127.0.0.1:5000` を開きます。  
`AZURE_STORAGE_CONNECTION_STRING` が未設定の場合は自動的にローカル保存モード（`local_data/`）で動作します。

## Azure App Service デプロイ設定

Azure Portal の App Service → **設定 → 環境変数** に以下を設定してください。

| 環境変数名 | 値 | 必須 |
| --- | --- | --- |
| `AZURE_STORAGE_CONNECTION_STRING` | Storage Account のアクセスキーにある接続文字列 | Azure保存時に必須 |
| `AZURE_TABLE_NAME` | `HoukagoNotes`（省略可） | 任意 |
| `AZURE_BLOB_CONTAINER` | `note-images`（省略可） | 任意 |
| `AZURE_BLOB_PUBLIC_ACCESS` | `false`（匿名アクセス無効のまま安全に表示） | 任意 |
| `FLASK_SECRET_KEY` | 任意のランダム文字列 | 推奨 |

> 初回起動時に Table と Blob コンテナを自動作成し、初期サンプルノートとサンプル画像（Blob Storage 保存）を自動投入します。

### スタートアップコマンド（任意）
通常は Azure App Service (Python Linux) が `app.py` を自動検出して起動しますが、明示する場合は「構成 → 全般設定 → スタートアップコマンド」に以下を指定できます：

```bash
gunicorn --bind=0.0.0.0:8000 --timeout 120 --workers 2 app:app
```
