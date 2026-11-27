(() => {
  const form = document.getElementById("postForm");
  const card = document.getElementById("previewCard");
  if (!form || !card) return;

  const CLOZE = /\[\[([^\[\]\n]{1,60})\]\]/g;
  const $ = (id) => document.getElementById(id);

  const input = {
    subject: $("subject"),
    exam: $("exam_tag"),
    minutes: $("study_minutes"),
    grade: $("grade"),
    title: $("title"),
    unit: $("unit"),
    author: $("author"),
    points: $("summary_points"),
    body: $("body"),
    file: $("imageInput"),
  };

  const pv = {
    subject: $("pvSubjectLabel"),
    kind: $("pvKind"),
    exam: $("pvExam"),
    minutes: $("pvMinutes"),
    hanko: $("pvHanko"),
    title: $("pvTitle"),
    unit: $("pvUnit"),
    cloze: $("pvCloze"),
    pointsLabel: $("pvPointsLabel"),
    points: $("pvPoints"),
    media: $("pvMedia"),
    img: $("pvImg"),
    author: $("pvAuthor"),
    grade: $("pvGrade"),
  };

  function renderCloze(target, text) {
    target.replaceChildren();
    let last = 0;
    for (const m of text.matchAll(CLOZE)) {
      target.append(document.createTextNode(text.slice(last, m.index)));
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "cloze-chip";
      chip.dataset.revealed = "false";
      const ans = document.createElement("span");
      ans.className = "cloze-answer";
      ans.textContent = m[1];
      chip.append(ans);
      target.append(chip);
      last = m.index + m[0].length;
    }
    target.append(document.createTextNode(text.slice(last)));
  }

  function update() {
    const opt = input.subject.selectedOptions[0];
    if (opt) {
      card.style.setProperty("--accent", opt.dataset.color);
      card.style.setProperty("--accent-soft", opt.dataset.bg);
      pv.subject.textContent = opt.textContent.trim();
    }

    const typeInput = form.querySelector('input[name="post_type"]:checked');
    const typeKey = typeInput ? typeInput.value : "note";
    pv.kind.className = `kind-tag kind-${typeKey}`;
    pv.kind.textContent = typeInput?.closest(".type-option")?.querySelector("strong")?.textContent || "まとめノート";
    card.classList.toggle("is-request", typeKey === "request");
    pv.hanko.hidden = typeKey !== "request";

    pv.exam.textContent = input.exam.value;
    pv.minutes.textContent = `${input.minutes.value}min`;

    const title = input.title.value.trim();
    pv.title.textContent = title || "タイトルがここに表示されます";
    pv.title.classList.toggle("is-placeholder", !title);

    const unit = input.unit.value.trim();
    pv.unit.textContent = unit;
    pv.unit.hidden = !unit;

    const clozeCount = (`${input.points.value}\n${input.body.value}`.match(CLOZE) || []).length;
    pv.cloze.hidden = clozeCount === 0;
    pv.cloze.textContent = `赤シート ${clozeCount}語`;

    pv.pointsLabel.textContent = typeKey === "request" ? "知りたいポイント" : "テストに出る要点";
    const lines = input.points.value
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 3);
    pv.points.replaceChildren();
    if (lines.length) {
      lines.forEach((line) => {
        const li = document.createElement("li");
        renderCloze(li, line);
        pv.points.append(li);
      });
    } else {
      const li = document.createElement("li");
      li.className = "is-placeholder";
      li.textContent = "要点を書くとここに並びます";
      pv.points.append(li);
    }

    pv.author.textContent = input.author.value.trim() || "匿名";
    pv.grade.textContent = input.grade.value;
  }

  input.file?.addEventListener("change", () => {
    const file = input.file.files?.[0];
    if (!file || file.size > 5 * 1024 * 1024) {
      pv.media.hidden = true;
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      pv.img.src = String(reader.result || "");
      pv.media.hidden = false;
    };
    reader.readAsDataURL(file);
  });

  $("clearImageBtn")?.addEventListener("click", () => {
    pv.media.hidden = true;
    pv.img.removeAttribute("src");
  });

  form.addEventListener("input", update);
  form.addEventListener("change", update);
  update();
})();
