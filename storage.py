from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

JST = timezone(timedelta(hours=9))
MAX_IMAGE_BYTES = 5 * 1024 * 1024

SUBJECTS: dict[str, dict[str, str]] = {
    "math": {"label": "数学", "code": "MATH", "color": "#1D4ED8", "bg": "#EEF2FF"},
    "english": {"label": "英語", "code": "ENG", "color": "#B45309", "bg": "#FEF3C7"},
    "japanese": {"label": "国語", "code": "JPN", "color": "#BE123C", "bg": "#FFE4E6"},
    "science": {"label": "理科", "code": "SCI", "color": "#047857", "bg": "#D1FAE5"},
    "social": {"label": "社会", "code": "SOC", "color": "#6D28D9", "bg": "#EDE9FE"},
    "info": {"label": "情報", "code": "INFO", "color": "#0E7490", "bg": "#CFFAFE"},
    "other": {"label": "その他", "code": "ETC", "color": "#44403C", "bg": "#F5F5F4"},
}

POST_TYPES: dict[str, dict[str, str]] = {
    "note": {"label": "まとめノート", "desc": "公式や要点を整理したノート"},
    "board": {"label": "板書写真", "desc": "黒板・ホワイトボードの記録"},
    "request": {"label": "ノート求む", "desc": "休んだ日の板書やノートを募集"},
}

EXAM_TAGS: list[str] = [
    "期末テスト",
    "中間テスト",
    "小テスト",
    "模試・受験",
    "授業の板書",
    "課題・レポート",
]

GRADES: list[str] = ["高1", "高2", "高3", "非公開"]
STUDY_MINUTES_OPTIONS: list[int] = [1, 3, 5, 10]

REACTIONS: dict[str, dict[str, str]] = {
    "helpful": {"field": "helpful_count", "label": "助かった", "icon": "heart"},
    "clear": {"field": "clear_count", "label": "わかりやすい", "icon": "bulb"},
    "exam_hit": {"field": "exam_hit_count", "label": "テスト出た", "icon": "flame"},
}

ALLOWED_IMAGE_FORMATS: dict[str, tuple[str, str]] = {
    "png": (".png", "image/png"),
    "jpeg": (".jpg", "image/jpeg"),
    "gif": (".gif", "image/gif"),
    "webp": (".webp", "image/webp"),
}

_SAFE_BLOB_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def now_jst_iso() -> str:
    return datetime.now(JST).isoformat(timespec="seconds")


def make_note_row_key(offset_seconds: int = 0) -> str:
    # Reverse epoch ms keeps Table Storage query results newest-first.
    ms = int((time.time() - offset_seconds) * 1000)
    rev = max(0, 9_999_999_999_999 - ms)
    return f"{rev:013d}_{uuid.uuid4().hex[:8]}"


def make_comment_row_key(offset_seconds: int = 0) -> str:
    ms = int((time.time() - offset_seconds) * 1000)
    return f"{ms:013d}_{uuid.uuid4().hex[:6]}"


def hash_delete_pin(pin: str) -> str:
    cleaned = (pin or "").strip()
    if not cleaned:
        return ""
    return hashlib.sha256(f"houkago-note-pin:{cleaned}".encode("utf-8")).hexdigest()


def verify_delete_pin(pin: str, stored_hash: str) -> bool:
    if not stored_hash:
        return False
    return hash_delete_pin(pin) == stored_hash


def detect_image_format(data: bytes) -> str | None:
    if len(data) < 12:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def validate_image_upload(filename: str, data: bytes) -> tuple[bytes, str, str]:
    if not data:
        raise ValueError("画像ファイルが空です。")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("画像サイズは 5MB 以下にしてください。")
    fmt = detect_image_format(data)
    if fmt is None:
        raise ValueError("PNG / JPG / GIF / WebP 形式の画像ファイルをアップロードしてください。")
    ext, mime = ALLOWED_IMAGE_FORMATS[fmt]
    return data, ext, mime


def sanitize_blob_name(name: str) -> str:
    if not name or "/" in name or "\\" in name or ".." in name or not _SAFE_BLOB_RE.match(name):
        raise ValueError("不正なファイル名です。")
    return name


def parse_connection_string(conn_str: str) -> dict[str, str]:
    parts: dict[str, str] = {}
    for segment in conn_str.split(";"):
        if "=" in segment:
            key, val = segment.split("=", 1)
            parts[key.strip().lower()] = val.strip()
    return parts


def _sample_seed_notes() -> list[dict[str, Any]]:
    return [
        {
            "id": make_note_row_key(offset_seconds=1800),
            "title": "数学II 微分・積分の超頻出公式＆グラフ増減表まとめ",
            "author": "ゆい（バスケ部）",
            "grade": "高2",
            "subject": "math",
            "post_type": "note",
            "exam_tag": "期末テスト",
            "unit": "微分法と積分法",
            "study_minutes": 3,
            "summary_points": (
                "x^n の微分は [[n・x^(n-1)]]（指数を前に出して1引く）\n"
                "極値を求めるときはまず [[f'(x) = 0]] を解いて増減表を書く\n"
                "放物線と直線で囲まれた面積は [[1/6公式]] を使うと計算ミスが減る"
            ),
            "body": (
                "期末テスト範囲の微分・積分を1ページにまとめました。\n"
                "増減表は [[f'(x)]] の符号（＋なら増加、−なら減少）を見落とすと減点されやすいので注意。\n"
                "接線の方程式は点 (a, f(a)) で [[y - f(a) = f'(a)(x - a)]] にそのまま代入します。\n"
                "定積分で面積を出すときは、必ず「上のグラフ − 下のグラフ」の順で積分する。"
            ),
            "sample_image": "sample_math_note.png",
            "image_caption": "放課後に清書した図解まとめ（増減表と1/6公式）",
            "helpful_count": 18,
            "clear_count": 12,
            "exam_hit_count": 7,
            "comments": [
                {
                    "author": "はるき",
                    "body": "1/6公式すっかり抜けてた。明日のテスト前に見れて助かった！",
                },
                {
                    "author": "あおい",
                    "body": "増減表の矢印の書き方がわかりやすい。しおりに保存しました。",
                },
            ],
        },
        {
            "id": make_note_row_key(offset_seconds=5400),
            "title": "英語 関係代名詞 what / that / which の見分け方3秒ルール",
            "author": "れお",
            "grade": "高1",
            "subject": "english",
            "post_type": "note",
            "exam_tag": "小テスト",
            "unit": "関係代名詞",
            "study_minutes": 1,
            "summary_points": (
                "先行詞がないときは迷わず [[what]]（〜すること・もの）を選ぶ\n"
                "カンマ（,）の直後には [[that]] は置けない\n"
                "前置詞の直後（in / to など）には [[which]] か [[whom]] を使う"
            ),
            "body": (
                "金曜の小テストで間違えやすい関係代名詞の使い分けメモです。\n"
                "1. まず空欄の直前に [[先行詞]]（名詞）があるかを確認する。\n"
                "2. 先行詞がなければ [[what]]。ある場合は人なら who、モノなら which。\n"
                "3. 非制限用法（カンマの後ろ）では [[that]] は使えないので要注意。\n"
                "赤シートモードにして通学中に2〜3周するとそのまま点になります。"
            ),
            "sample_image": "sample_english_note.png",
            "image_caption": "関係代名詞の見分け方フローチャート",
            "helpful_count": 14,
            "clear_count": 11,
            "exam_hit_count": 5,
            "comments": [
                {
                    "author": "みく",
                    "body": "カンマの後ろにthatダメなの毎回引っかかってた。ありがとう！",
                }
            ],
        },
        {
            "id": make_note_row_key(offset_seconds=9000),
            "title": "化学基礎 酸化・還元の板書まとめ（酸化数のルール付き）",
            "author": "そうた（3組）",
            "grade": "高1",
            "subject": "science",
            "post_type": "board",
            "exam_tag": "授業の板書",
            "unit": "酸化還元反応",
            "study_minutes": 3,
            "summary_points": (
                "電子 e- を失うのが [[酸化]]、電子を受け取るのが [[還元]]\n"
                "酸化数が [[増加]] したら酸化、[[減少]] したら還元\n"
                "単体の酸化数は必ず [[0]]、化合物中の H は +1、O は -2（過酸化水素は例外 -1）"
            ),
            "body": (
                "今日の5限、部活の公欠で抜けていた人向けに黒板の板書をまとめました。\n"
                "先生曰く「[[酸化剤]] は相手を酸化して、自分自身は [[還元]] される」のひっかけ問題をテストに出すとのこと。\n"
                "写真が暗く見えたら詳細画面の補正ボタンを切り替えると見やすくなります。"
            ),
            "sample_image": "sample_science_board.png",
            "image_caption": "5限・化学基礎の黒板板書（酸化還元と酸化数ルール）",
            "helpful_count": 11,
            "clear_count": 8,
            "exam_hit_count": 4,
            "comments": [],
        },
        {
            "id": make_note_row_key(offset_seconds=12600),
            "title": "情報I「2進数と論理回路」のプリント解説ノート探してます",
            "author": "かなで",
            "grade": "高1",
            "subject": "info",
            "post_type": "request",
            "exam_tag": "中間テスト",
            "unit": "ディジタル表現と論理回路",
            "study_minutes": 5,
            "summary_points": (
                "半加算器と全加算器の [[真理値表]] の作り方があやふや\n"
                "[[XOR]]（排他的論理和）と OR の違いを図で確認したい\n"
                "補数を使った引き算の例題ノートがあれば共有お願いします"
            ),
            "body": (
                "昨日体調不良で休んでしまい、情報Iの論理回路プリントが抜けてしまいました。\n"
                "AND / OR / NOT はわかるのですが、[[半加算器]] の繰り上がり（キャリー）をどのゲートで作るのか混乱しています。\n"
                "授業ノートや板書写真を持っている人がいたら、コメントか新規投稿で共有してもらえると助かります。"
            ),
            "sample_image": "",
            "image_caption": "",
            "helpful_count": 6,
            "clear_count": 2,
            "exam_hit_count": 3,
            "comments": [
                {
                    "author": "たくみ",
                    "body": "半加算器は「和＝XOR、繰り上がり＝AND」で覚えると早いです。放課後にノート写真も上げますね。",
                }
            ],
        },
    ]


def _format_display_time(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.astimezone(JST).strftime("%m/%d %H:%M")
    except Exception:
        return iso_str[:16]


def _normalize_note(raw: dict[str, Any], image_url: str = "") -> dict[str, Any]:
    subject_key = raw.get("subject", "other")
    if subject_key not in SUBJECTS:
        subject_key = "other"
    post_type = raw.get("post_type", "note")
    if post_type not in POST_TYPES:
        post_type = "note"

    summary_raw = str(raw.get("summary_points", "") or "")
    summary_list = [line.strip() for line in summary_raw.splitlines() if line.strip()][:3]

    note_id = str(raw.get("id") or raw.get("RowKey") or "")
    created_at = str(raw.get("created_at") or now_jst_iso())

    return {
        "id": note_id,
        "title": str(raw.get("title", "")),
        "author": str(raw.get("author", "匿名") or "匿名"),
        "grade": str(raw.get("grade", "非公開") or "非公開"),
        "subject": subject_key,
        "subject_info": SUBJECTS[subject_key],
        "post_type": post_type,
        "post_type_info": POST_TYPES[post_type],
        "exam_tag": str(raw.get("exam_tag", "定期テスト") or "定期テスト"),
        "unit": str(raw.get("unit", "") or ""),
        "study_minutes": int(raw.get("study_minutes") or 3),
        "summary_points": summary_raw,
        "summary_list": summary_list,
        "body": str(raw.get("body", "")),
        "image_blob_name": str(raw.get("image_blob_name", "") or ""),
        "image_url": image_url,
        "image_caption": str(raw.get("image_caption", "") or ""),
        "helpful_count": int(raw.get("helpful_count") or 0),
        "clear_count": int(raw.get("clear_count") or 0),
        "exam_hit_count": int(raw.get("exam_hit_count") or 0),
        "comment_count": int(raw.get("comment_count") or 0),
        "has_delete_pin": bool(raw.get("delete_pin_hash")),
        "delete_pin_hash": str(raw.get("delete_pin_hash", "") or ""),
        "created_at": created_at,
        "created_display": _format_display_time(created_at),
    }


class LocalStorageBackend:
    def __init__(self, data_dir: Path, samples_dir: Path) -> None:
        self.mode = "local"
        self.status_label = "ローカル保存"
        self.is_azure = False
        self.storage_error: str | None = None
        self.data_dir = data_dir
        self.uploads_dir = data_dir / "uploads"
        self.db_path = data_dir / "notes.json"
        self.samples_dir = samples_dir
        self._lock = threading.RLock()

        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_seeded()

    def _read_db(self) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"seeded": False, "notes": [], "comments": {}}
        with self.db_path.open("r", encoding="utf-8") as fp:
            return json.load(fp)

    def _write_db(self, data: dict[str, Any]) -> None:
        tmp = self.db_path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
        tmp.replace(self.db_path)

    def _ensure_seeded(self) -> None:
        with self._lock:
            db = self._read_db()
            if db.get("seeded"):
                return
            notes: list[dict[str, Any]] = []
            comments_map: dict[str, list[dict[str, Any]]] = {}
            for idx, sample in enumerate(_sample_seed_notes()):
                blob_name = ""
                sample_img = sample.get("sample_image")
                if sample_img:
                    src = self.samples_dir / sample_img
                    if src.exists():
                        blob_name = sample_img
                        (self.uploads_dir / blob_name).write_bytes(src.read_bytes())

                note_id = sample["id"]
                created_dt = datetime.now(JST) - timedelta(minutes=30 * (idx + 1))
                sample_comments = sample.get("comments", [])
                comments_map[note_id] = [
                    {
                        "id": make_comment_row_key(offset_seconds=600 * (c_idx + 1)),
                        "author": c["author"],
                        "body": c["body"],
                        "created_at": (created_dt + timedelta(minutes=10 * (c_idx + 1))).isoformat(timespec="seconds"),
                    }
                    for c_idx, c in enumerate(sample_comments)
                ]
                notes.append(
                    {
                        "id": note_id,
                        "title": sample["title"],
                        "author": sample["author"],
                        "grade": sample["grade"],
                        "subject": sample["subject"],
                        "post_type": sample["post_type"],
                        "exam_tag": sample["exam_tag"],
                        "unit": sample["unit"],
                        "study_minutes": sample["study_minutes"],
                        "summary_points": sample["summary_points"],
                        "body": sample["body"],
                        "image_blob_name": blob_name,
                        "image_caption": sample["image_caption"],
                        "helpful_count": sample["helpful_count"],
                        "clear_count": sample["clear_count"],
                        "exam_hit_count": sample["exam_hit_count"],
                        "comment_count": len(sample_comments),
                        "delete_pin_hash": "",
                        "created_at": created_dt.isoformat(timespec="seconds"),
                    }
                )
            db["seeded"] = True
            db["notes"] = notes
            db["comments"] = comments_map
            self._write_db(db)

    def get_image_url(self, blob_name: str) -> str:
        return f"/media/{blob_name}" if blob_name else ""

    def upload_image(self, data: bytes, ext: str, content_type: str, blob_name: str | None = None) -> str:
        name = sanitize_blob_name(blob_name or f"note-{uuid.uuid4().hex}{ext}")
        (self.uploads_dir / name).write_bytes(data)
        return name

    def download_image(self, blob_name: str) -> tuple[bytes, str] | None:
        safe = sanitize_blob_name(blob_name)
        path = self.uploads_dir / safe
        if not path.exists():
            return None
        data = path.read_bytes()
        fmt = detect_image_format(data)
        mime = ALLOWED_IMAGE_FORMATS[fmt][1] if fmt else "application/octet-stream"
        return data, mime

    def delete_image(self, blob_name: str) -> None:
        if not blob_name:
            return
        try:
            path = self.uploads_dir / sanitize_blob_name(blob_name)
            if path.exists():
                path.unlink()
        except Exception:
            pass

    def list_notes(self) -> list[dict[str, Any]]:
        with self._lock:
            db = self._read_db()
            notes = sorted(db.get("notes", []), key=lambda item: item.get("id", ""))
            return [_normalize_note(n, self.get_image_url(n.get("image_blob_name", ""))) for n in notes]

    def get_note(self, note_id: str) -> dict[str, Any] | None:
        with self._lock:
            db = self._read_db()
            for n in db.get("notes", []):
                if n.get("id") == note_id:
                    return _normalize_note(n, self.get_image_url(n.get("image_blob_name", "")))
            return None

    def create_note(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            db = self._read_db()
            note_id = make_note_row_key()
            record = {
                "id": note_id,
                "title": payload["title"],
                "author": payload["author"],
                "grade": payload["grade"],
                "subject": payload["subject"],
                "post_type": payload["post_type"],
                "exam_tag": payload["exam_tag"],
                "unit": payload["unit"],
                "study_minutes": int(payload["study_minutes"]),
                "summary_points": payload["summary_points"],
                "body": payload["body"],
                "image_blob_name": payload.get("image_blob_name", ""),
                "image_caption": payload.get("image_caption", ""),
                "helpful_count": 0,
                "clear_count": 0,
                "exam_hit_count": 0,
                "comment_count": 0,
                "delete_pin_hash": payload.get("delete_pin_hash", ""),
                "created_at": now_jst_iso(),
            }
            db.setdefault("notes", []).insert(0, record)
            db.setdefault("comments", {})[note_id] = []
            self._write_db(db)
            return _normalize_note(record, self.get_image_url(record["image_blob_name"]))

    def increment_reaction(self, note_id: str, reaction_key: str) -> int | None:
        field = REACTIONS[reaction_key]["field"]
        with self._lock:
            db = self._read_db()
            for n in db.get("notes", []):
                if n.get("id") == note_id:
                    n[field] = int(n.get(field, 0)) + 1
                    self._write_db(db)
                    return n[field]
            return None

    def list_comments(self, note_id: str) -> list[dict[str, Any]]:
        with self._lock:
            db = self._read_db()
            comments = db.get("comments", {}).get(note_id, [])
            return [
                {
                    "id": c["id"],
                    "author": c.get("author", "匿名"),
                    "body": c.get("body", ""),
                    "created_at": c.get("created_at", ""),
                    "created_display": _format_display_time(c.get("created_at", "")),
                }
                for c in comments
            ]

    def add_comment(self, note_id: str, author: str, body: str) -> dict[str, Any] | None:
        with self._lock:
            db = self._read_db()
            target = next((n for n in db.get("notes", []) if n.get("id") == note_id), None)
            if target is None:
                return None
            comment = {
                "id": make_comment_row_key(),
                "author": author or "匿名",
                "body": body,
                "created_at": now_jst_iso(),
            }
            db.setdefault("comments", {}).setdefault(note_id, []).append(comment)
            target["comment_count"] = len(db["comments"][note_id])
            self._write_db(db)
            return {**comment, "created_display": _format_display_time(comment["created_at"])}

    def delete_note(self, note_id: str) -> bool:
        with self._lock:
            db = self._read_db()
            notes = db.get("notes", [])
            removed = next((n for n in notes if n.get("id") == note_id), None)
            if removed is None:
                return False
            db["notes"] = [n for n in notes if n.get("id") != note_id]
            db.get("comments", {}).pop(note_id, None)
            self._write_db(db)
            if removed.get("image_blob_name"):
                self.delete_image(removed["image_blob_name"])
            return True


class AzureStorageBackend:
    def __init__(
        self,
        connection_string: str,
        table_name: str,
        container_name: str,
        public_access: bool,
        samples_dir: Path,
    ) -> None:
        from azure.core.exceptions import ResourceExistsError
        from azure.data.tables import TableServiceClient
        from azure.storage.blob import BlobServiceClient

        self.mode = "azure"
        self.status_label = "Azure 接続中"
        self.is_azure = True
        self.storage_error: str | None = None
        self.table_name = table_name
        self.container_name = container_name
        self.public_access = public_access
        self.samples_dir = samples_dir

        parsed = parse_connection_string(connection_string)
        self.account_name = parsed.get("accountname", "")
        self.account_key = parsed.get("accountkey", "")
        self.endpoint_suffix = parsed.get("endpointsuffix", "core.windows.net")

        self.table_service = TableServiceClient.from_connection_string(conn_str=connection_string)
        self.table_client = self.table_service.create_table_if_not_exists(table_name=table_name)

        self.blob_service = BlobServiceClient.from_connection_string(conn_str=connection_string)
        self.container_client = self.blob_service.get_container_client(container_name)
        try:
            self.container_client.create_container()
        except ResourceExistsError:
            pass

        self._ensure_seeded()

    def _ensure_seeded(self) -> None:
        from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError

        try:
            self.table_client.get_entity(partition_key="META", row_key="SEEDED_V1")
            return
        except ResourceNotFoundError:
            pass

        existing = list(self.table_client.query_entities("PartitionKey eq 'NOTE'", results_per_page=1))
        if existing:
            try:
                self.table_client.create_entity({"PartitionKey": "META", "RowKey": "SEEDED_V1", "seeded_at": now_jst_iso()})
            except ResourceExistsError:
                pass
            return

        for idx, sample in enumerate(_sample_seed_notes()):
            blob_name = ""
            sample_img = sample.get("sample_image")
            if sample_img:
                src = self.samples_dir / sample_img
                if src.exists():
                    data = src.read_bytes()
                    fmt = detect_image_format(data) or "png"
                    _, mime = ALLOWED_IMAGE_FORMATS[fmt]
                    blob_name = self.upload_image(data, Path(sample_img).suffix, mime, blob_name=sample_img)

            note_id = sample["id"]
            created_dt = datetime.now(JST) - timedelta(minutes=30 * (idx + 1))
            sample_comments = sample.get("comments", [])
            entity = {
                "PartitionKey": "NOTE",
                "RowKey": note_id,
                "title": sample["title"],
                "author": sample["author"],
                "grade": sample["grade"],
                "subject": sample["subject"],
                "post_type": sample["post_type"],
                "exam_tag": sample["exam_tag"],
                "unit": sample["unit"],
                "study_minutes": int(sample["study_minutes"]),
                "summary_points": sample["summary_points"],
                "body": sample["body"],
                "image_blob_name": blob_name,
                "image_caption": sample["image_caption"],
                "helpful_count": int(sample["helpful_count"]),
                "clear_count": int(sample["clear_count"]),
                "exam_hit_count": int(sample["exam_hit_count"]),
                "comment_count": len(sample_comments),
                "delete_pin_hash": "",
                "created_at": created_dt.isoformat(timespec="seconds"),
            }
            try:
                self.table_client.create_entity(entity)
            except ResourceExistsError:
                continue

            for c_idx, c in enumerate(sample_comments):
                try:
                    self.table_client.create_entity(
                        {
                            "PartitionKey": f"COMMENT_{note_id}",
                            "RowKey": make_comment_row_key(offset_seconds=600 * (c_idx + 1)),
                            "author": c["author"],
                            "body": c["body"],
                            "created_at": (created_dt + timedelta(minutes=10 * (c_idx + 1))).isoformat(timespec="seconds"),
                        }
                    )
                except ResourceExistsError:
                    pass

        try:
            self.table_client.create_entity({"PartitionKey": "META", "RowKey": "SEEDED_V1", "seeded_at": now_jst_iso()})
        except ResourceExistsError:
            pass

    def get_image_url(self, blob_name: str) -> str:
        if not blob_name:
            return ""
        safe = sanitize_blob_name(blob_name)
        base_url = f"https://{self.account_name}.blob.{self.endpoint_suffix}/{self.container_name}/{safe}"
        if self.public_access and self.account_name:
            return base_url
        if self.account_name and self.account_key:
            from azure.storage.blob import BlobSasPermissions, generate_blob_sas

            sas = generate_blob_sas(
                account_name=self.account_name,
                container_name=self.container_name,
                blob_name=safe,
                account_key=self.account_key,
                permission=BlobSasPermissions(read=True),
                expiry=datetime.now(timezone.utc) + timedelta(hours=2),
            )
            return f"{base_url}?{sas}"
        return f"/media/{safe}"

    def upload_image(self, data: bytes, ext: str, content_type: str, blob_name: str | None = None) -> str:
        from azure.storage.blob import ContentSettings

        name = sanitize_blob_name(blob_name or f"note-{uuid.uuid4().hex}{ext}")
        self.container_client.get_blob_client(name).upload_blob(
            data,
            overwrite=True,
            content_settings=ContentSettings(
                content_type=content_type,
                cache_control="public, max-age=3600",
            ),
        )
        return name

    def download_image(self, blob_name: str) -> tuple[bytes, str] | None:
        from azure.core.exceptions import ResourceNotFoundError

        safe = sanitize_blob_name(blob_name)
        blob_client = self.container_client.get_blob_client(safe)
        try:
            props = blob_client.get_blob_properties()
            data = blob_client.download_blob().readall()
            mime = (props.content_settings.content_type if props.content_settings else None) or "application/octet-stream"
            return data, mime
        except ResourceNotFoundError:
            return None

    def delete_image(self, blob_name: str) -> None:
        from azure.core.exceptions import ResourceNotFoundError

        if not blob_name:
            return
        try:
            self.container_client.get_blob_client(sanitize_blob_name(blob_name)).delete_blob()
        except ResourceNotFoundError:
            pass

    def list_notes(self) -> list[dict[str, Any]]:
        entities = self.table_client.query_entities("PartitionKey eq 'NOTE'")
        results = [
            _normalize_note(dict(e), self.get_image_url(str(e.get("image_blob_name", "") or "")))
            for e in entities
        ]
        results.sort(key=lambda n: n["id"])
        return results

    def get_note(self, note_id: str) -> dict[str, Any] | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            entity = dict(self.table_client.get_entity(partition_key="NOTE", row_key=note_id))
            return _normalize_note(entity, self.get_image_url(str(entity.get("image_blob_name", "") or "")))
        except ResourceNotFoundError:
            return None

    def create_note(self, payload: dict[str, Any]) -> dict[str, Any]:
        note_id = make_note_row_key()
        entity = {
            "PartitionKey": "NOTE",
            "RowKey": note_id,
            "title": payload["title"],
            "author": payload["author"],
            "grade": payload["grade"],
            "subject": payload["subject"],
            "post_type": payload["post_type"],
            "exam_tag": payload["exam_tag"],
            "unit": payload["unit"],
            "study_minutes": int(payload["study_minutes"]),
            "summary_points": payload["summary_points"],
            "body": payload["body"],
            "image_blob_name": payload.get("image_blob_name", ""),
            "image_caption": payload.get("image_caption", ""),
            "helpful_count": 0,
            "clear_count": 0,
            "exam_hit_count": 0,
            "comment_count": 0,
            "delete_pin_hash": payload.get("delete_pin_hash", ""),
            "created_at": now_jst_iso(),
        }
        self.table_client.create_entity(entity)
        return _normalize_note(entity, self.get_image_url(entity["image_blob_name"]))

    def increment_reaction(self, note_id: str, reaction_key: str) -> int | None:
        from azure.core.exceptions import ResourceNotFoundError
        from azure.data.tables import UpdateMode

        field = REACTIONS[reaction_key]["field"]
        try:
            entity = self.table_client.get_entity(partition_key="NOTE", row_key=note_id)
        except ResourceNotFoundError:
            return None
        new_count = int(entity.get(field, 0)) + 1
        self.table_client.update_entity(
            entity={"PartitionKey": "NOTE", "RowKey": note_id, field: new_count},
            mode=UpdateMode.MERGE,
        )
        return new_count

    def list_comments(self, note_id: str) -> list[dict[str, Any]]:
        safe_pk = f"COMMENT_{note_id}".replace("'", "''")
        entities = self.table_client.query_entities(f"PartitionKey eq '{safe_pk}'")
        items = [
            {
                "id": str(e["RowKey"]),
                "author": str(e.get("author", "匿名")),
                "body": str(e.get("body", "")),
                "created_at": str(e.get("created_at", "")),
                "created_display": _format_display_time(str(e.get("created_at", ""))),
            }
            for e in entities
        ]
        items.sort(key=lambda c: c["id"])
        return items

    def add_comment(self, note_id: str, author: str, body: str) -> dict[str, Any] | None:
        from azure.core.exceptions import ResourceNotFoundError
        from azure.data.tables import UpdateMode

        try:
            parent = self.table_client.get_entity(partition_key="NOTE", row_key=note_id)
        except ResourceNotFoundError:
            return None

        comment_id = make_comment_row_key()
        created_at = now_jst_iso()
        entity = {
            "PartitionKey": f"COMMENT_{note_id}",
            "RowKey": comment_id,
            "author": author or "匿名",
            "body": body,
            "created_at": created_at,
        }
        self.table_client.create_entity(entity)
        self.table_client.update_entity(
            entity={"PartitionKey": "NOTE", "RowKey": note_id, "comment_count": int(parent.get("comment_count", 0)) + 1},
            mode=UpdateMode.MERGE,
        )
        return {
            "id": comment_id,
            "author": entity["author"],
            "body": body,
            "created_at": created_at,
            "created_display": _format_display_time(created_at),
        }

    def delete_note(self, note_id: str) -> bool:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            entity = self.table_client.get_entity(partition_key="NOTE", row_key=note_id)
        except ResourceNotFoundError:
            return False

        blob_name = str(entity.get("image_blob_name", "") or "")
        safe_pk = f"COMMENT_{note_id}".replace("'", "''")
        for c in self.table_client.query_entities(f"PartitionKey eq '{safe_pk}'"):
            try:
                self.table_client.delete_entity(partition_key=c["PartitionKey"], row_key=c["RowKey"])
            except ResourceNotFoundError:
                pass

        self.table_client.delete_entity(partition_key="NOTE", row_key=note_id)
        if blob_name:
            self.delete_image(blob_name)
        return True


def create_storage_backend(base_dir: Path, data_dir: Path | None = None) -> LocalStorageBackend | AzureStorageBackend:
    samples_dir = base_dir / "static" / "samples"
    conn_str = os.environ.get("AZURE_STORAGE_CONNECTION_STRING", "").strip()
    table_name = os.environ.get("AZURE_TABLE_NAME", "HoukagoNotes").strip() or "HoukagoNotes"
    container_name = os.environ.get("AZURE_BLOB_CONTAINER", "note-images").strip() or "note-images"
    public_access = os.environ.get("AZURE_BLOB_PUBLIC_ACCESS", "false").strip().lower() in {"1", "true", "yes"}

    if conn_str and not conn_str.startswith("<"):
        try:
            return AzureStorageBackend(
                connection_string=conn_str,
                table_name=table_name,
                container_name=container_name,
                public_access=public_access,
                samples_dir=samples_dir,
            )
        except Exception as exc:
            logger.exception("Azure Storage init failed: %s", exc)
            fallback = LocalStorageBackend(data_dir or (base_dir / "local_data"), samples_dir)
            fallback.storage_error = f"Azure接続エラー: {type(exc).__name__}"
            return fallback

    return LocalStorageBackend(data_dir or (base_dir / "local_data"), samples_dir)
