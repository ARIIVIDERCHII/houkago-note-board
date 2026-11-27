"""Automated tests for 放課後ノート共有ボード."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from app import create_app, render_cloze_html

# Minimal valid 1x1 PNG bytes
VALID_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("AZURE_STORAGE_CONNECTION_STRING", raising=False)
    app = create_app(
        {
            "TESTING": True,
            "LOCAL_DATA_DIR": str(tmp_path / "local_data"),
        }
    )
    with app.test_client() as test_client:
        yield test_client


def test_index_and_seeded_notes(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "放課後ノート共有ボード" in html
    assert "数学II 微分・積分の超頻出公式" in html
    assert "関係代名詞" in html
    assert "酸化・還元" in html


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["storage_mode"] == "local"


def test_cloze_filter_escapes_html_xss():
    raw = "<script>alert(1)</script> 公式は [[f'(x) = 0]] だよ"
    rendered = str(render_cloze_html(raw))
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert 'class="cloze-chip"' in rendered
    assert "f&#39;(x) = 0" in rendered


def test_create_note_with_image_upload_reaction_comment_and_delete(client):
    res = client.post(
        "/post/new",
        data={
            "post_type": "board",
            "subject": "japanese",
            "exam_tag": "中間テスト",
            "study_minutes": "3",
            "unit": "古文 助動詞",
            "author": "テスト太郎",
            "grade": "高2",
            "title": "古文 助動詞『る・らる』の4つの意味まとめ",
            "summary_points": "意味は [[受身]]・[[尊敬]]・[[自発]]・[[可能]] の4つ",
            "body": "下に打消が来たら [[可能]] のことが多い！",
            "image_caption": "黒板の表を撮影",
            "delete_pin": "2468",
            "image": (io.BytesIO(VALID_PNG), "board.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "古文 助動詞『る・らる』の4つの意味まとめ" in html
    assert "テスト太郎" in html
    assert "黒板の表を撮影" in html
    assert "/media/note-" in html

    # Grab created note id from reaction button attribute
    marker = 'data-react-note="'
    start = html.index(marker) + len(marker)
    note_id = html[start : html.index('"', start)]

    # Verify uploaded media is served properly
    img_marker = 'src="/media/'
    img_start = html.index(img_marker) + len('src="')
    img_url = html[img_start : html.index('"', img_start)]
    media_res = client.get(img_url)
    assert media_res.status_code == 200
    assert media_res.mimetype == "image/png"
    assert media_res.data == VALID_PNG

    # Reaction endpoint
    react_res = client.post(f"/api/post/{note_id}/react/helpful")
    assert react_res.status_code == 200
    assert react_res.get_json() == {"ok": True, "reaction": "helpful", "count": 1}

    # Comment endpoint
    comment_res = client.post(
        f"/post/{note_id}/comment",
        data={"author": "花子", "body": "助動詞の覚え方ありがとう！"},
        follow_redirects=True,
    )
    assert comment_res.status_code == 200
    assert "助動詞の覚え方ありがとう！" in comment_res.get_data(as_text=True)

    # Wrong PIN should not delete
    wrong_del = client.post(
        f"/post/{note_id}/delete",
        data={"delete_pin": "0000"},
        follow_redirects=True,
    )
    assert "削除パスコードが一致しません" in wrong_del.get_data(as_text=True)

    # Correct PIN deletes note and image
    ok_del = client.post(
        f"/post/{note_id}/delete",
        data={"delete_pin": "2468"},
        follow_redirects=True,
    )
    assert "投稿を削除しました" in ok_del.get_data(as_text=True)
    assert client.get(f"/post/{note_id}").status_code == 404
    assert client.get(img_url).status_code == 404


def test_reject_invalid_image_upload(client):
    res = client.post(
        "/post/new",
        data={
            "subject": "info",
            "title": "不正ファイルテスト",
            "body": "テキストファイルを画像として送るテスト",
            "image": (io.BytesIO(b"<svg><script>alert(1)</script></svg>"), "fake.png"),
        },
        content_type="multipart/form-data",
    )
    assert res.status_code == 400
    assert "PNG / JPG / GIF / WebP" in res.get_data(as_text=True)


def test_subject_and_search_filtering(client):
    res = client.get("/?subject=math&q=微分")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "微分・積分" in html
    assert "見分け方3秒ルール" not in html
    assert "酸化・還元" not in html


def test_parse_connection_string_and_sas_url_generation():
    import base64
    from storage import AzureStorageBackend, parse_connection_string

    dummy_key = base64.b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    conn = f"DefaultEndpointsProtocol=https;AccountName=testacct;AccountKey={dummy_key};EndpointSuffix=core.windows.net"
    parsed = parse_connection_string(conn)
    assert parsed["accountname"] == "testacct"
    assert parsed["accountkey"] == dummy_key

    # Test SAS URL generation helper without hitting network
    backend = object.__new__(AzureStorageBackend)
    backend.account_name = "testacct"
    backend.account_key = dummy_key
    backend.container_name = "note-images"
    backend.endpoint_suffix = "core.windows.net"
    backend.public_access = False

    url = backend.get_image_url("sample_math_note.png")
    assert url.startswith("https://testacct.blob.core.windows.net/note-images/sample_math_note.png?")
    assert "sp=r" in url
    assert "sig=" in url



def test_build_flashcards_one_card_per_blank():
    from app import build_flashcards

    cards = build_flashcards(
        {
            "summary_points": "電子を失うのが [[酸化]]、受け取るのが [[還元]]",
            "body": "単体の酸化数は [[0]]\n[[0]] になる理由",
        }
    )
    assert cards[0] == {"before": "電子を失うのが ", "answer": "酸化", "after": "、受け取るのが 還元"}
    assert cards[1] == {"before": "電子を失うのが 酸化、受け取るのが ", "answer": "還元", "after": ""}
    assert len(cards) == 4


def test_detail_page_renders_flashcards_and_preview_page(client):
    html = client.get("/").get_data(as_text=True)
    marker = 'data-react-note="'
    start = html.index(marker) + len(marker)
    note_id = html[start : html.index('"', start)]

    detail = client.get(f"/post/{note_id}").get_data(as_text=True)
    assert 'id="flashcardData"' in detail
    assert "data-flash-open" in detail

    composer = client.get("/post/new").get_data(as_text=True)
    assert 'id="previewCard"' in composer
    assert "composer.js" in composer
