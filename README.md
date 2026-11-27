# 放課後ノート共有ボード

高校生向けのノート・板書共有掲示板アプリです。
Flask、Azure App Service、Azure Table Storage、Azure Blob Storage で構成しています。

## 主な機能

- 教科・投稿タイプ・テスト区分・復習目安時間による絞り込みとキーワード検索
- `[[キーワード]]` 記法による赤シート暗記モードと暗記カード練習
- Azure Table Storage への投稿・リアクション・コメント保存
- Azure Blob Storage へのノート・板書画像アップロードと表示（くっきり補正・拡大対応）
- テスト本番カウントダウン付箋と投稿ライブプレビュー

## ローカル実行

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

起動後、`http://127.0.0.1:5000` にアクセスします。
`AZURE_STORAGE_CONNECTION_STRING` が未設定の場合は `local_data/` にローカル保存されます。

## Azure App Service の環境変数

| 変数名 | 内容 |
| --- | --- |
| `AZURE_STORAGE_CONNECTION_STRING` | Storage Account の接続文字列 |
| `AZURE_TABLE_NAME` | Table 名（省略時は `HoukagoNotes`） |
| `AZURE_BLOB_CONTAINER` | Blob コンテナ名（省略時は `note-images`） |
| `AZURE_BLOB_PUBLIC_ACCESS` | `false`（読み取り専用 SAS URL を自動生成） |
| `FLASK_SECRET_KEY` | Flask セッション用のランダム文字列 |

スタートアップコマンドを明示する場合：

```bash
gunicorn --bind=0.0.0.0:8000 --timeout 120 --workers 2 app:app
```
