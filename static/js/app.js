(() => {
  const KEYS = {
    bookmarks: "houkago_bookmarks_v1",
    redsheet: "houkago_redsheet_v1",
    reacted: "houkago_reacted_v1",
  };

  const FILTER_PRESETS = [
    { label: "補正: 標準", cls: "" },
    { label: "補正: 黒板くっきり", cls: "filter-mode-1" },
    { label: "補正: 鉛筆ノート強調", cls: "filter-mode-2" },
  ];

  const toastEl = document.getElementById("toast");
  let toastTimer = null;

  function notify(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add("is-visible");
    toastEl.setAttribute("aria-hidden", "false");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toastEl.classList.remove("is-visible");
      toastEl.setAttribute("aria-hidden", "true");
    }, 2200);
  }

  function readSet(store, key) {
    try {
      const raw = store.getItem(key);
      return new Set(raw ? JSON.parse(raw) : []);
    } catch {
      return new Set();
    }
  }

  function writeSet(store, key, set) {
    try {
      store.setItem(key, JSON.stringify([...set]));
    } catch {
      // Storage unavailable
    }
  }

  // Red-sheet study mode
  const switchBtn = document.getElementById("globalRedSheetBtn");
  const drawer = document.getElementById("redSheetDrawer");
  const progressWrap = document.getElementById("clozeProgress");
  const progressCount = document.getElementById("clozeRevealedCount");

  function syncClozeProgress() {
    if (!progressWrap || !progressCount) return;
    const on = document.body.classList.contains("redsheet-active");
    progressWrap.hidden = !on;
    const revealed = document.querySelectorAll('.paper-sheet .cloze-chip[data-revealed="true"]').length;
    progressCount.textContent = String(revealed);
  }

  function setRedSheet(active, announce = false) {
    document.body.classList.toggle("redsheet-active", active);
    if (switchBtn) switchBtn.setAttribute("aria-pressed", String(active));
    if (drawer) {
      drawer.classList.toggle("is-open", active);
      drawer.setAttribute("aria-hidden", String(!active));
    }
    if (!active) {
      document.querySelectorAll(".cloze-chip").forEach((chip) => {
        chip.setAttribute("data-revealed", "false");
      });
    }
    try {
      sessionStorage.setItem(KEYS.redsheet, active ? "1" : "0");
    } catch {
      // ignore
    }
    syncClozeProgress();
    if (announce) {
      notify(active ? "赤シート暗記モードをONにしました" : "赤シート暗記モードをOFFにしました");
    }
  }

  try {
    if (sessionStorage.getItem(KEYS.redsheet) === "1") setRedSheet(true, false);
  } catch {
    // ignore
  }

  switchBtn?.addEventListener("click", () => {
    setRedSheet(!document.body.classList.contains("redsheet-active"), true);
  });

  document.querySelectorAll("[data-toggle-redsheet]").forEach((btn) => {
    btn.addEventListener("click", () => {
      setRedSheet(!document.body.classList.contains("redsheet-active"), true);
    });
  });

  document.querySelectorAll("[data-cloze-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.clozeAction;
      if (action === "turn-off") {
        setRedSheet(false, true);
        return;
      }
      if (!document.body.classList.contains("redsheet-active")) setRedSheet(true, false);
      const reveal = action === "reveal-all";
      document.querySelectorAll(".cloze-chip").forEach((chip) => {
        chip.setAttribute("data-revealed", reveal ? "true" : "false");
      });
      syncClozeProgress();
    });
  });

  document.addEventListener("click", (ev) => {
    const chip = ev.target.closest(".cloze-chip");
    if (!chip) return;
    if (!document.body.classList.contains("redsheet-active")) {
      setRedSheet(true, true);
      return;
    }
    const revealed = chip.getAttribute("data-revealed") === "true";
    chip.setAttribute("data-revealed", revealed ? "false" : "true");
    syncClozeProgress();
  });

  // Bookmarks
  const bookmarks = readSet(localStorage, KEYS.bookmarks);
  const bmFilterBtn = document.getElementById("bookmarkFilterBtn");
  const bmBadge = document.getElementById("bookmarkCountBadge");
  const bmEmpty = document.getElementById("bookmarkEmptyState");
  const clearBmBtn = document.getElementById("clearBookmarkFilterBtn");
  let filterBookmarksOnly = false;

  function renderBookmarks() {
    if (bmBadge) bmBadge.textContent = String(bookmarks.size);
    document.querySelectorAll("[data-bookmark-id]").forEach((btn) => {
      const saved = bookmarks.has(btn.dataset.bookmarkId);
      btn.setAttribute("aria-pressed", String(saved));
      const label = btn.querySelector(".bookmark-label");
      if (label) label.textContent = saved ? "しおり保存済み" : "しおりに保存";
    });

    if (bmFilterBtn) {
      bmFilterBtn.setAttribute("aria-pressed", String(filterBookmarksOnly));
      let visible = 0;
      document.querySelectorAll("#notesGrid .note-card").forEach((card) => {
        const show = !filterBookmarksOnly || bookmarks.has(card.dataset.noteId);
        card.hidden = !show;
        if (show) visible += 1;
      });
      if (bmEmpty) bmEmpty.hidden = !(filterBookmarksOnly && visible === 0);
    }
  }

  document.addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-bookmark-id]");
    if (!btn) return;
    const id = btn.dataset.bookmarkId;
    if (bookmarks.has(id)) {
      bookmarks.delete(id);
      notify("しおりから外しました");
    } else {
      bookmarks.add(id);
      notify("しおりに保存しました");
    }
    writeSet(localStorage, KEYS.bookmarks, bookmarks);
    renderBookmarks();
  });

  bmFilterBtn?.addEventListener("click", () => {
    filterBookmarksOnly = !filterBookmarksOnly;
    renderBookmarks();
  });

  clearBmBtn?.addEventListener("click", () => {
    filterBookmarksOnly = false;
    renderBookmarks();
  });

  renderBookmarks();

  // Reactions with tactile stamp animation
  const reacted = readSet(localStorage, KEYS.reacted);

  function syncReactions() {
    document.querySelectorAll("[data-react-note]").forEach((btn) => {
      const key = `${btn.dataset.reactNote}:${btn.dataset.reactType}`;
      btn.classList.toggle("reacted", reacted.has(key));
    });
  }
  syncReactions();

  function spawnSpark(btn) {
    const spark = document.createElement("span");
    spark.className = "stamp-spark";
    spark.textContent = "+1";
    btn.appendChild(spark);
    spark.addEventListener("animationend", () => spark.remove(), { once: true });
  }

  document.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-react-note]");
    if (!btn) return;
    const noteId = btn.dataset.reactNote;
    const reactionType = btn.dataset.reactType;
    const key = `${noteId}:${reactionType}`;
    if (reacted.has(key)) {
      notify("リアクション済みです");
      return;
    }

    btn.disabled = true;
    try {
      const res = await fetch(
        `/api/post/${encodeURIComponent(noteId)}/react/${encodeURIComponent(reactionType)}`,
        { method: "POST", headers: { "X-Requested-With": "XMLHttpRequest" } }
      );
      if (!res.ok) throw new Error("request failed");
      const payload = await res.json();
      if (payload.ok) {
        reacted.add(key);
        writeSet(localStorage, KEYS.reacted, reacted);
        document
          .querySelectorAll(`[data-react-note="${CSS.escape(noteId)}"][data-react-type="${CSS.escape(reactionType)}"]`)
          .forEach((el) => {
            el.classList.add("reacted", "just-stamped");
            const countEl = el.querySelector(".react-count");
            if (countEl) countEl.textContent = String(payload.count);
            el.addEventListener("animationend", () => el.classList.remove("just-stamped"), { once: true });
          });
        spawnSpark(btn);
      }
    } catch {
      notify("送信に失敗しました");
    } finally {
      btn.disabled = false;
    }
  });

  // Photo enhancement presets (detail page & lightbox)
  function applyFilterPreset(imgEl, btnEl, labelEl, nextMode) {
    if (!imgEl || !btnEl) return;
    imgEl.classList.remove("filter-mode-1", "filter-mode-2");
    const preset = FILTER_PRESETS[nextMode] || FILTER_PRESETS[0];
    if (preset.cls) imgEl.classList.add(preset.cls);
    btnEl.dataset.filterMode = String(nextMode);
    if (labelEl) labelEl.textContent = preset.label;
  }

  const detailFilterBtn = document.getElementById("detailFilterBtn");
  const detailFilterLabel = document.getElementById("detailFilterLabel");
  const detailImg = document.getElementById("detailNoteImage");

  detailFilterBtn?.addEventListener("click", () => {
    const next = (Number(detailFilterBtn.dataset.filterMode || 0) + 1) % FILTER_PRESETS.length;
    applyFilterPreset(detailImg, detailFilterBtn, detailFilterLabel, next);
  });

  // Lightbox with zoom and presets
  const lightbox = document.getElementById("imageLightbox");
  const lbImg = document.getElementById("lightboxImg");
  const lbCaption = document.getElementById("lightboxCaption");
  const lbFilterBtn = document.getElementById("lightboxFilterBtn");
  const lbFilterLabel = document.getElementById("lightboxFilterLabel");
  const lbZoomBtn = document.getElementById("lightboxZoomBtn");
  const lbZoomLabel = document.getElementById("lightboxZoomLabel");

  function setLightboxZoom(zoomed) {
    if (!lbImg) return;
    lbImg.classList.toggle("is-zoomed", zoomed);
    lbZoomBtn?.setAttribute("aria-pressed", String(zoomed));
    if (lbZoomLabel) lbZoomLabel.textContent = zoomed ? "145%" : "100%";
  }

  function openLightbox(src, caption) {
    if (!lightbox || !lbImg) return;
    lbImg.src = src;
    applyFilterPreset(lbImg, lbFilterBtn, lbFilterLabel, 0);
    setLightboxZoom(false);
    if (lbCaption) lbCaption.textContent = caption || "ノート画像";
    lightbox.classList.add("is-open");
    lightbox.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
  }

  function closeLightbox() {
    if (!lightbox) return;
    lightbox.classList.remove("is-open");
    lightbox.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
  }

  lbFilterBtn?.addEventListener("click", () => {
    const next = (Number(lbFilterBtn.dataset.filterMode || 0) + 1) % FILTER_PRESETS.length;
    applyFilterPreset(lbImg, lbFilterBtn, lbFilterLabel, next);
  });

  lbZoomBtn?.addEventListener("click", () => {
    setLightboxZoom(!lbImg?.classList.contains("is-zoomed"));
  });

  lbImg?.addEventListener("click", () => {
    setLightboxZoom(!lbImg.classList.contains("is-zoomed"));
  });

  document.addEventListener("click", (ev) => {
    const trigger = ev.target.closest("[data-lightbox-src]");
    if (trigger) {
      openLightbox(trigger.dataset.lightboxSrc, trigger.dataset.lightboxCaption);
      return;
    }
    if (ev.target.closest("[data-lightbox-close]")) closeLightbox();
  });

  // Keyboard shortcuts: / for search, R for red sheet, Esc for lightbox
  const searchInput = document.getElementById("boardSearchInput");
  document.addEventListener("keydown", (ev) => {
    if (document.body.classList.contains("flash-open")) return;
    if (ev.key === "Escape" && lightbox?.classList.contains("is-open")) {
      closeLightbox();
      return;
    }
    const tag = document.activeElement?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || ev.metaKey || ev.ctrlKey || ev.altKey) {
      return;
    }
    if (ev.key === "/" && searchInput) {
      ev.preventDefault();
      searchInput.focus();
      searchInput.select();
    } else if (ev.key.toLowerCase() === "r") {
      setRedSheet(!document.body.classList.contains("redsheet-active"), true);
    }
  });

  // Post composer: cloze wrapper and drag-drop upload preview
  document.querySelectorAll("[data-wrap-target]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const textarea = document.getElementById(btn.dataset.wrapTarget);
      if (!textarea) return;
      const start = textarea.selectionStart;
      const end = textarea.selectionEnd;
      const selected = textarea.value.slice(start, end) || "重要語句";
      textarea.value = `${textarea.value.slice(0, start)}[[${selected}]]${textarea.value.slice(end)}`;
      textarea.focus();
      textarea.setSelectionRange(start + 2, start + 2 + selected.length);
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
      notify("赤シート用の穴埋めを挿入しました");
    });
  });

  const dropzone = document.getElementById("uploadDropzone");
  const fileInput = document.getElementById("imageInput");
  const uploadPrompt = document.getElementById("uploadPrompt");
  const uploadPreview = document.getElementById("uploadPreview");
  const previewImg = document.getElementById("previewImg");
  const previewName = document.getElementById("previewName");
  const clearImageBtn = document.getElementById("clearImageBtn");

  function showPreview(file) {
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      notify("画像サイズは 5MB 以下にしてください");
      if (fileInput) fileInput.value = "";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (previewImg) previewImg.src = String(reader.result || "");
      if (previewName) previewName.textContent = `${file.name} (${Math.round(file.size / 1024)} KB)`;
      if (uploadPrompt) uploadPrompt.hidden = true;
      if (uploadPreview) uploadPreview.hidden = false;
    };
    reader.readAsDataURL(file);
  }

  fileInput?.addEventListener("change", () => {
    if (fileInput.files?.[0]) showPreview(fileInput.files[0]);
  });

  if (dropzone) {
    ["dragenter", "dragover"].forEach((evName) => {
      dropzone.addEventListener(evName, (ev) => {
        ev.preventDefault();
        dropzone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach((evName) => {
      dropzone.addEventListener(evName, (ev) => {
        ev.preventDefault();
        dropzone.classList.remove("dragover");
      });
    });
    dropzone.addEventListener("drop", (ev) => {
      const file = ev.dataTransfer?.files?.[0];
      if (file && fileInput) {
        const dt = new DataTransfer();
        dt.items.add(file);
        fileInput.files = dt.files;
        fileInput.dispatchEvent(new Event("change", { bubbles: true }));
      }
    });
  }

  clearImageBtn?.addEventListener("click", (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    if (fileInput) fileInput.value = "";
    if (previewImg) previewImg.src = "";
    if (uploadPreview) uploadPreview.hidden = true;
    if (uploadPrompt) uploadPrompt.hidden = false;
  });
})();
