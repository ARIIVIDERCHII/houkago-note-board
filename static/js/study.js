(() => {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const pad2 = (n) => String(n).padStart(2, "0");

  function countTo(el, target, { from = 0, duration = 900 } = {}) {
    if (reduceMotion) {
      el.textContent = pad2(target);
      return;
    }
    const t0 = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - t0) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = pad2(Math.round(from + (target - from) * eased));
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // Board counters roll up on load
  document.querySelectorAll("[data-count-to]").forEach((el, i) => {
    const target = Number(el.dataset.countTo) || 0;
    el.textContent = "00";
    setTimeout(() => countTo(el, target), 150 + i * 90);
  });

  // Exam countdown sticky note
  const sticky = document.getElementById("examSticky");
  if (sticky) {
    const EXAM_KEY = "houkago_exam_v1";
    const numEl = document.getElementById("examDays");
    const nameEl = document.getElementById("examName");
    const statusEl = document.getElementById("examStatus");
    const editBtn = document.getElementById("examEditBtn");
    const form = document.getElementById("examForm");
    const nameInput = document.getElementById("examNameInput");
    const dateInput = document.getElementById("examDateInput");

    const toISO = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;

    const loadExam = () => {
      try {
        const saved = JSON.parse(localStorage.getItem(EXAM_KEY) || "null");
        if (saved && saved.date) return saved;
      } catch {
        // fall through to default
      }
      const d = new Date();
      d.setDate(d.getDate() + 12);
      return { name: "期末テスト", date: toISO(d) };
    };

    const daysUntil = (iso) => {
      const [y, m, d] = iso.split("-").map(Number);
      const today = new Date();
      today.setHours(0, 0, 0, 0);
      return Math.round((new Date(y, m - 1, d) - today) / 86400000);
    };

    const render = () => {
      const exam = loadExam();
      const days = daysUntil(exam.date);
      nameEl.textContent = exam.name;
      sticky.classList.toggle("is-urgent", days >= 0 && days <= 7);
      sticky.classList.toggle("is-over", days < 0);

      if (days < 0) statusEl.textContent = "おつかれさま。次の目標を設定しよう";
      else if (days === 0) statusEl.textContent = "今日が本番。いってらっしゃい";
      else if (days <= 3) statusEl.textContent = "直前。赤シートで総仕上げ";
      else if (days <= 7) statusEl.textContent = "ラストスパートの1週間";
      else statusEl.textContent = "コツコツ積み上げよう";

      const shown = Math.max(0, days);
      countTo(numEl, shown, { from: shown + 24, duration: 1100 });
    };

    render();

    editBtn.addEventListener("click", () => {
      const exam = loadExam();
      nameInput.value = exam.name;
      dateInput.value = exam.date;
      form.hidden = !form.hidden;
      if (!form.hidden) nameInput.focus();
    });

    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      if (!dateInput.value) return;
      const name = nameInput.value.trim() || "テスト";
      try {
        localStorage.setItem(EXAM_KEY, JSON.stringify({ name, date: dateInput.value }));
      } catch {
        // ignore
      }
      form.hidden = true;
      sticky.classList.remove("is-wiggle");
      void sticky.offsetWidth;
      sticky.classList.add("is-wiggle");
      render();
    });
  }

  // Reading progress on detail page
  const progressBar = document.getElementById("readProgressBar");
  if (progressBar) {
    let ticking = false;
    const update = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight;
      const ratio = max > 0 ? Math.min(1, window.scrollY / max) : 1;
      progressBar.style.transform = `scaleX(${ratio})`;
      ticking = false;
    };
    window.addEventListener(
      "scroll",
      () => {
        if (!ticking) {
          ticking = true;
          requestAnimationFrame(update);
        }
      },
      { passive: true }
    );
    update();
  }

  // Flashcard practice
  const modal = document.getElementById("flashModal");
  const dataEl = document.getElementById("flashcardData");
  if (!modal || !dataEl) return;

  let allCards = [];
  try {
    allCards = JSON.parse(dataEl.textContent || "[]");
  } catch {
    allCards = [];
  }
  allCards.forEach((c, i) => {
    c.key = i;
  });

  const $ = (id) => document.getElementById(id);
  const frame = modal.querySelector(".flash-frame");
  const stage = $("flashStage");
  const mover = $("flashMover");
  const card = $("flashCard");
  const front = $("flashFront");
  const back = $("flashBack");
  const counter = $("flashCounter");
  const bar = $("flashProgressBar");
  const play = $("flashPlay");
  const result = $("flashResult");
  const hanko = $("flashHanko");
  const resultText = $("flashResultText");
  const resultSub = $("flashResultSub");
  const retryBtn = $("flashRetryBtn");

  let queue = [];
  let total = 0;
  let cleared = 0;
  let missed = new Set();
  let busy = false;

  function writeSentence(target, c, filled) {
    const mark = document.createElement("span");
    if (filled) {
      mark.className = "flash-fill";
      mark.textContent = c.answer;
    } else {
      mark.className = "flash-blank";
      mark.setAttribute("aria-label", "空欄");
    }
    target.replaceChildren(document.createTextNode(c.before), mark, document.createTextNode(c.after));
  }

  function updateHud() {
    counter.textContent = `${pad2(Math.min(total, cleared + 1))} / ${pad2(total)}`;
    bar.style.transform = `scaleX(${total ? cleared / total : 0})`;
    stage.classList.toggle("is-last", queue.length <= 1);
  }

  function showCard() {
    const c = queue[0];
    card.classList.add("no-anim");
    card.classList.remove("is-flipped");
    void card.offsetWidth;
    card.classList.remove("no-anim");
    writeSentence(front, c, false);
    writeSentence(back, c, true);
    updateHud();
    mover.classList.remove("deal-in");
    void mover.offsetWidth;
    mover.classList.add("deal-in");
  }

  function startDeck(cards) {
    queue = cards.map((c) => ({ ...c }));
    total = queue.length;
    cleared = 0;
    missed = new Set();
    busy = false;
    result.hidden = true;
    play.hidden = false;
    hanko.classList.remove("is-stamped");
    frame.classList.remove("is-shaking");
    showCard();
    frame.focus({ preventScroll: true });
  }

  function finish() {
    play.hidden = true;
    result.hidden = false;
    bar.style.transform = "scaleX(1)";
    counter.textContent = `${pad2(total)} / ${pad2(total)}`;

    const firstTry = total - missed.size;
    const rate = total ? firstTry / total : 0;
    hanko.textContent = rate >= 0.8 ? "合格" : rate >= 0.5 ? "あと少し" : "要復習";
    hanko.classList.toggle("is-small-text", rate < 0.8);
    resultText.textContent = `一発正解 ${firstTry} / ${total}`;
    resultSub.textContent = missed.size
      ? `あやしいカードが ${missed.size} 枚。苦手だけ回すと効率的です`
      : "全問一発クリア。このままテストへ";
    retryBtn.hidden = missed.size === 0;

    void hanko.offsetWidth;
    hanko.classList.add("is-stamped");
    frame.classList.add("is-shaking");
  }

  function answer(knew) {
    if (busy || !queue.length || !result.hidden) return;
    busy = true;
    const current = queue.shift();
    if (knew) {
      cleared += 1;
    } else {
      missed.add(current.key);
      queue.push(current);
    }
    mover.classList.remove("is-dragging", "deal-in");
    mover.classList.add(knew ? "swipe-right" : "swipe-left");
    frame.focus({ preventScroll: true });

    setTimeout(
      () => {
        mover.classList.remove("swipe-right", "swipe-left");
        mover.style.transform = "";
        busy = false;
        if (queue.length) showCard();
        else finish();
      },
      reduceMotion ? 0 : 290
    );
  }

  function openDeck() {
    if (!allCards.length) return;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("flash-open");
    document.body.style.overflow = "hidden";
    startDeck(allCards);
  }

  function closeDeck() {
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("flash-open");
    document.body.style.overflow = "";
  }

  document.querySelectorAll("[data-flash-open]").forEach((btn) => btn.addEventListener("click", openDeck));
  modal.addEventListener("click", (ev) => {
    if (ev.target.closest("[data-flash-close]")) closeDeck();
  });
  $("flashGotBtn").addEventListener("click", () => answer(true));
  $("flashAgainBtn").addEventListener("click", () => answer(false));
  retryBtn.addEventListener("click", () => startDeck(allCards.filter((c) => missed.has(c.key))));
  $("flashRestartBtn").addEventListener("click", () => startDeck(allCards));

  // Drag / swipe the card like a real 単語カード
  let startX = null;
  let dx = 0;
  mover.addEventListener("pointerdown", (ev) => {
    if (busy) return;
    startX = ev.clientX;
    dx = 0;
    mover.setPointerCapture(ev.pointerId);
    mover.classList.add("is-dragging");
  });
  mover.addEventListener("pointermove", (ev) => {
    if (startX === null) return;
    dx = ev.clientX - startX;
    mover.style.transform = `translateX(${dx}px) rotate(${dx / 18}deg)`;
    mover.dataset.lean = dx > 50 ? "right" : dx < -50 ? "left" : "";
  });
  mover.addEventListener("pointerup", () => {
    if (startX === null) return;
    startX = null;
    mover.dataset.lean = "";
    if (Math.abs(dx) > 90) {
      answer(dx > 0);
      return;
    }
    mover.classList.remove("is-dragging");
    mover.style.transform = "";
    if (Math.abs(dx) < 6) card.classList.toggle("is-flipped");
  });
  mover.addEventListener("pointercancel", () => {
    startX = null;
    mover.dataset.lean = "";
    mover.classList.remove("is-dragging");
    mover.style.transform = "";
  });

  document.addEventListener("keydown", (ev) => {
    if (!modal.classList.contains("is-open")) return;
    if (ev.key === "Escape") {
      closeDeck();
      return;
    }
    if (!result.hidden) return;
    if (ev.key === " " || ev.key === "Enter") {
      ev.preventDefault();
      card.classList.toggle("is-flipped");
    } else if (ev.key === "ArrowRight") {
      answer(true);
    } else if (ev.key === "ArrowLeft") {
      answer(false);
    }
  });
})();
