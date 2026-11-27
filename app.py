from __future__ import annotations

import os
import re
import secrets
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from markupsafe import Markup, escape

from storage import (
    EXAM_TAGS,
    GRADES,
    MAX_IMAGE_BYTES,
    POST_TYPES,
    REACTIONS,
    STUDY_MINUTES_OPTIONS,
    SUBJECTS,
    create_storage_backend,
    hash_delete_pin,
    sanitize_blob_name,
    validate_image_upload,
    verify_delete_pin,
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

_CLOZE_PATTERN = re.compile(r"\[\[([^\[\]\n]{1,60})\]\]")


def render_cloze_html(text: str) -> Markup:
    escaped = str(escape(text or ""))

    def _wrap(match: re.Match[str]) -> str:
        word = match.group(1)
        return (
            '<button type="button" class="cloze-chip" data-revealed="false" '
            'title="タップで赤シートをめくる">'
            f'<span class="cloze-answer">{word}</span>'
            "</button>"
        )

    html = _CLOZE_PATTERN.sub(_wrap, escaped)
    html = html.replace("\r\n", "\n").replace("\n", "<br>")
    return Markup(html)


def count_cloze_words(note: dict[str, Any]) -> int:
    combined = f"{note.get('summary_points', '')}\n{note.get('body', '')}"
    return len(_CLOZE_PATTERN.findall(combined))


def build_flashcards(note: dict[str, Any], limit: int = 30) -> list[dict[str, str]]:
    # One card per [[blank]]; the rest of the line stays as context.
    def unwrap(s: str) -> str:
        return _CLOZE_PATTERN.sub(lambda m: m.group(1), s)

    cards: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    text = f"{note.get('summary_points', '')}\n{note.get('body', '')}"
    for raw_line in text.splitlines():
        line = raw_line.strip()
        for m in _CLOZE_PATTERN.finditer(line):
            card = (unwrap(line[: m.start()]), m.group(1), unwrap(line[m.end():]))
            if card in seen:
                continue
            seen.add(card)
            cards.append({"before": card[0], "answer": card[1], "after": card[2]})
            if len(cards) >= limit:
                return cards
    return cards


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
    app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_BYTES + 256 * 1024

    if test_config:
        app.config.update(test_config)

    data_dir = Path(app.config["LOCAL_DATA_DIR"]) if "LOCAL_DATA_DIR" in app.config else None
    app.extensions["storage"] = create_storage_backend(BASE_DIR, data_dir=data_dir)

    app.jinja_env.filters["cloze"] = render_cloze_html
    app.jinja_env.filters["cloze_count"] = count_cloze_words

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        st = app.extensions["storage"]
        return {
            "SUBJECTS": SUBJECTS,
            "POST_TYPES": POST_TYPES,
            "EXAM_TAGS": EXAM_TAGS,
            "GRADES": GRADES,
            "STUDY_MINUTES_OPTIONS": STUDY_MINUTES_OPTIONS,
            "REACTIONS": REACTIONS,
            "storage_mode": st.mode,
            "storage_is_azure": st.is_azure,
            "storage_status_label": st.status_label,
            "storage_error": st.storage_error,
        }

    @app.errorhandler(413)
    def request_entity_too_large(_err: Any) -> Any:
        flash("画像サイズが大きすぎます（5MB以下のPNG/JPG/GIF/WebPを選択してください）。", "error")
        return redirect(url_for("new_post"))

    @app.route("/")
    def index() -> str:
        st = app.extensions["storage"]
        all_notes = st.list_notes()

        subject = request.args.get("subject", "all").strip()
        post_type = request.args.get("type", "all").strip()
        exam_tag = request.args.get("exam", "all").strip()
        max_min = request.args.get("minutes", "all").strip()
        query = request.args.get("q", "").strip()
        sort_by = request.args.get("sort", "newest").strip()

        filtered = all_notes
        if subject != "all" and subject in SUBJECTS:
            filtered = [n for n in filtered if n["subject"] == subject]
        if post_type != "all" and post_type in POST_TYPES:
            filtered = [n for n in filtered if n["post_type"] == post_type]
        if exam_tag != "all" and exam_tag in EXAM_TAGS:
            filtered = [n for n in filtered if n["exam_tag"] == exam_tag]
        if max_min.isdigit():
            limit = int(max_min)
            filtered = [n for n in filtered if n["study_minutes"] <= limit]
        if query:
            q_lower = query.lower()
            filtered = [
                n
                for n in filtered
                if q_lower in n["title"].lower()
                or q_lower in n["unit"].lower()
                or q_lower in n["summary_points"].lower()
                or q_lower in n["body"].lower()
                or q_lower in n["author"].lower()
                or q_lower in n["subject_info"]["label"].lower()
            ]

        if sort_by == "helpful":
            filtered = sorted(
                filtered,
                key=lambda n: (n["helpful_count"] + n["clear_count"] + n["exam_hit_count"], n["created_at"]),
                reverse=True,
            )
        elif sort_by == "exam_hit":
            filtered = sorted(
                filtered,
                key=lambda n: (n["exam_hit_count"], n["helpful_count"]),
                reverse=True,
            )

        stats = {
            "total_notes": len(all_notes),
            "photo_notes": sum(1 for n in all_notes if n["image_blob_name"]),
            "total_helpful": sum(n["helpful_count"] + n["clear_count"] + n["exam_hit_count"] for n in all_notes),
            "subject_counts": {key: sum(1 for n in all_notes if n["subject"] == key) for key in SUBJECTS},
        }

        return render_template(
            "index.html",
            notes=filtered,
            stats=stats,
            filters={
                "subject": subject,
                "type": post_type,
                "exam": exam_tag,
                "minutes": max_min,
                "q": query,
                "sort": sort_by,
            },
        )

    @app.route("/post/new", methods=["GET", "POST"])
    def new_post() -> Any:
        st = app.extensions["storage"]
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            author = request.form.get("author", "").strip() or "匿名"
            grade = request.form.get("grade", "非公開").strip()
            subject = request.form.get("subject", "other").strip()
            post_type = request.form.get("post_type", "note").strip()
            exam_tag = request.form.get("exam_tag", "期末テスト").strip()
            unit = request.form.get("unit", "").strip()
            study_minutes_raw = request.form.get("study_minutes", "3").strip()
            summary_points = request.form.get("summary_points", "").strip()
            body = request.form.get("body", "").strip()
            image_caption = request.form.get("image_caption", "").strip()
            delete_pin = request.form.get("delete_pin", "").strip()

            errors: list[str] = []
            if not title or len(title) > 100:
                errors.append("タイトルは1〜100文字で入力してください。")
            if len(author) > 30:
                errors.append("ニックネームは30文字以内で入力してください。")
            if subject not in SUBJECTS:
                subject = "other"
            if post_type not in POST_TYPES:
                post_type = "note"
            if grade not in GRADES:
                grade = "非公開"
            if exam_tag not in EXAM_TAGS:
                exam_tag = EXAM_TAGS[0]
            try:
                study_minutes = int(study_minutes_raw)
                if study_minutes not in STUDY_MINUTES_OPTIONS:
                    study_minutes = 3
            except ValueError:
                study_minutes = 3
            if not body and not summary_points:
                errors.append("本文またはテストに出る要点を入力してください。")
            if len(body) > 3000:
                errors.append("本文は3000文字以内で入力してください。")
            if delete_pin and (not delete_pin.isdigit() or len(delete_pin) != 4):
                errors.append("削除用パスコードは半角数字4桁にしてください。")

            image_blob_name = ""
            uploaded = request.files.get("image")
            if uploaded and uploaded.filename:
                raw_bytes = uploaded.read()
                try:
                    valid_bytes, ext, mime = validate_image_upload(uploaded.filename, raw_bytes)
                    if not errors:
                        image_blob_name = st.upload_image(valid_bytes, ext, mime)
                except ValueError as exc:
                    errors.append(str(exc))

            if errors:
                for msg in errors:
                    flash(msg, "error")
                return render_template("new_post.html", form_data=request.form), 400

            note = st.create_note(
                {
                    "title": title,
                    "author": author,
                    "grade": grade,
                    "subject": subject,
                    "post_type": post_type,
                    "exam_tag": exam_tag,
                    "unit": unit,
                    "study_minutes": study_minutes,
                    "summary_points": summary_points,
                    "body": body,
                    "image_blob_name": image_blob_name,
                    "image_caption": image_caption[:120],
                    "delete_pin_hash": hash_delete_pin(delete_pin),
                }
            )
            flash("ノートをボードに公開しました。", "success")
            return redirect(url_for("post_detail", note_id=note["id"]))

        return render_template("new_post.html", form_data={})

    @app.route("/post/<note_id>")
    def post_detail(note_id: str) -> str:
        st = app.extensions["storage"]
        note = st.get_note(note_id)
        if note is None:
            abort(404)
        comments = st.list_comments(note_id)
        return render_template(
            "detail.html",
            note=note,
            comments=comments,
            flashcards=build_flashcards(note),
        )

    @app.route("/post/<note_id>/comment", methods=["POST"])
    def post_comment(note_id: str) -> Any:
        st = app.extensions["storage"]
        author = request.form.get("author", "").strip()[:30] or "匿名"
        body = request.form.get("body", "").strip()
        if not body or len(body) > 500:
            flash("コメントは1〜500文字で入力してください。", "error")
            return redirect(url_for("post_detail", note_id=note_id))
        if st.add_comment(note_id, author, body) is None:
            abort(404)
        flash("コメントを投稿しました。", "success")
        return redirect(url_for("post_detail", note_id=note_id) + "#comments")

    @app.route("/api/post/<note_id>/react/<reaction_type>", methods=["POST"])
    def react_to_post(note_id: str, reaction_type: str) -> Any:
        if reaction_type not in REACTIONS:
            return jsonify({"ok": False, "error": "Invalid reaction"}), 400
        count = app.extensions["storage"].increment_reaction(note_id, reaction_type)
        if count is None:
            return jsonify({"ok": False, "error": "Not found"}), 404
        return jsonify({"ok": True, "reaction": reaction_type, "count": count})

    @app.route("/post/<note_id>/delete", methods=["POST"])
    def delete_post(note_id: str) -> Any:
        st = app.extensions["storage"]
        note = st.get_note(note_id)
        if note is None:
            abort(404)
        if not note["has_delete_pin"]:
            flash("この投稿はパスコード未設定のため削除できません。", "error")
            return redirect(url_for("post_detail", note_id=note_id))
        pin = request.form.get("delete_pin", "").strip()
        if not verify_delete_pin(pin, note["delete_pin_hash"]):
            flash("削除パスコードが一致しません。", "error")
            return redirect(url_for("post_detail", note_id=note_id))
        st.delete_note(note_id)
        flash("投稿を削除しました。", "success")
        return redirect(url_for("index"))

    @app.route("/media/<path:blob_name>")
    def serve_media(blob_name: str) -> Response:
        try:
            safe = sanitize_blob_name(blob_name)
        except ValueError:
            abort(404)
        result = app.extensions["storage"].download_image(safe)
        if result is None:
            abort(404)
        data, mime = result
        return Response(data, mimetype=mime, headers={"Cache-Control": "public, max-age=3600"})

    @app.route("/health")
    def health() -> Any:
        st = app.extensions["storage"]
        return jsonify(
            {
                "status": "ok",
                "app": "放課後ノート共有ボード",
                "storage_mode": st.mode,
                "azure_connected": st.is_azure,
                "storage_error": st.storage_error,
            }
        )

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG", "0") == "1")
