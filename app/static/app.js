const app = document.querySelector("#app");
const who = document.querySelector("#who");
const logout = document.querySelector("#logout");
const session = () => JSON.parse(sessionStorage.getItem("deneme") || "null");

logout.addEventListener("click", () => {
  sessionStorage.removeItem("deneme");
  render();
});

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const current = session();
  if (current) headers.Authorization = `Bearer ${current.token}`;
  if (options.body) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { ...options, headers });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const error = new Error(data?.detail || "İstek tamamlanamadı.");
    error.status = response.status;
    throw error;
  }
  return data;
}

function shell() {
  const current = session();
  who.textContent = current ? current.username : "";
  logout.hidden = !current;
}

function render() {
  shell();
  const current = session();
  if (!current) return loginView();
  if (current.role === "coach") return coachView();
  return listView();
}

function loginView() {
  app.innerHTML = `
    <section class="card">
      <h1>Giriş</h1>
      <p class="muted">Gelişim denemesi</p>
      <label for="username">KULLANICI ADI</label>
      <input id="username" autocomplete="username">
      <label for="password">ŞİFRE</label>
      <input id="password" type="password" autocomplete="current-password">
      <p id="login-error" class="error"></p>
      <button id="enter" type="button">Giriş yap</button>
    </section>`;
  document.querySelector("#enter").addEventListener("click", async () => {
    const button = document.querySelector("#enter");
    button.disabled = true;
    button.textContent = "Giriş yapılıyor...";
    try {
      const data = await api("/login", {
        method: "POST",
        body: JSON.stringify({
          username: document.querySelector("#username").value.trim(),
          password: document.querySelector("#password").value,
        }),
      });
      sessionStorage.setItem("deneme", JSON.stringify(data));
      render();
    } catch (error) {
      document.querySelector("#login-error").textContent = error.message;
      button.disabled = false;
      button.textContent = "Giriş yap";
    }
  });
}

function examActions(exam) {
  const attempt = exam.attempt;
  const open = attempt && attempt.status === "open";
  const finished = attempt && !open;
  const result = finished
    ? `<button type="button" class="text" data-id="${exam.id}" data-attempt="${attempt.id}" data-status="${attempt.status}">Sonuç</button>`
    : "";
  const label = open ? "Devam et" : "Başla";
  return `<div class="actions">${result}<button type="button" data-id="${exam.id}" data-attempt="${open ? attempt.id : ""}" data-status="${open ? "open" : ""}">${label}</button></div>`;
}

async function listView() {
  const exams = await api("/exams");
  app.innerHTML = `<section class="list">${exams.map((exam) => `
    <article class="row">
      <div>
        <strong>${exam.title}</strong>
        <p>${exam.question_count} soru · ${exam.duration_seconds / 60} dakika</p>
      </div>
      ${examActions(exam)}
    </article>`).join("")}</section>`;
  app.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => openExam(button.dataset));
  });
}

async function openExam(dataset) {
  if (dataset.status === "submitted" || dataset.status === "scored") {
    return resultView(dataset.attempt);
  }
  const started = await api(`/exams/${dataset.id}/start`, { method: "POST" });
  return paperView(started.id);
}

async function paperView(attemptId) {
  const paper = await api(`/attempts/${attemptId}`);
  if (paper.status !== "open") return resultView(attemptId);
  const offset = Date.now() - Date.parse(paper.server_now);
  const end = Date.parse(paper.started_at) + paper.duration_seconds * 1000;
  app.innerHTML = `
    <div class="sticky">
      <div>
        <strong>${paper.title}</strong>
        <div id="clock"></div>
      </div>
      <button id="finish" type="button">Bitir</button>
    </div>
    ${paper.questions.map((question) => `
      <article class="question" data-qid="${question.id}">
        <div class="chapter">${question.chapter}</div>
        <h2>${question.number}. ${question.prompt}</h2>
        <div class="choices">
          ${["A", "B", "C", "D"].map((letter) => `
            <button class="choice ${question.choice === letter ? "selected" : ""}" type="button" data-letter="${letter}">
              ${letter}. ${question["choice_" + letter.toLowerCase()]}
            </button>`).join("")}
        </div>
      </article>`).join("")}`;
  const tick = () => {
    const left = Math.max(0, end + offset - Date.now());
    const minutes = String(Math.floor(left / 60000)).padStart(2, "0");
    const seconds = String(Math.floor((left % 60000) / 1000)).padStart(2, "0");
    const clock = document.querySelector("#clock");
    if (clock) clock.textContent = `${minutes}:${seconds}`;
  };
  tick();
  const timer = setInterval(tick, 1000);
  app.querySelectorAll(".choice").forEach((button) => {
    button.addEventListener("click", async () => {
      const article = button.closest(".question");
      article.querySelectorAll(".choice").forEach((item) => item.classList.remove("selected"));
      button.classList.add("selected");
      await api(`/attempts/${attemptId}/answers`, {
        method: "PUT",
        body: JSON.stringify({
          answers: [{ question_id: Number(article.dataset.qid), choice: button.dataset.letter }],
        }),
      });
    });
  });
  document.querySelector("#finish").addEventListener("click", async () => {
    clearInterval(timer);
    const answers = [...app.querySelectorAll(".question")].flatMap((article) => {
      const selected = article.querySelector(".choice.selected");
      if (!selected) return [];
      return [{ question_id: Number(article.dataset.qid), choice: selected.dataset.letter }];
    });
    try {
      await api(`/attempts/${attemptId}/submit`, {
        method: "POST",
        body: JSON.stringify({ answers }),
      });
    } catch (error) {
      if (error.status !== 409) throw error;
    }
    resultView(attemptId);
  });
}

async function resultView(attemptId) {
  const data = await api(`/results/${attemptId}`);
  if (data.status !== "scored") {
    app.innerHTML = `
      <section class="card">
        <h1>Cevapların alındı.</h1>
        <p>Puan hesaplanıyor.</p>
        <button id="again" type="button">Sonuca bak</button>
      </section>`;
    document.querySelector("#again").addEventListener("click", () => resultView(attemptId));
    return;
  }
  const late = data.late ? "Süre dolduktan sonra" : "Süresinde";
  app.innerHTML = `
    <section>
      <p class="muted">${late}</p>
      <div class="score">${data.score} / ${data.total}</div>
      <table>
        <thead><tr><th>Konu</th><th>Doğru</th><th>Yanlış</th></tr></thead>
        <tbody>
          ${data.chapters.map((chapter) => `<tr><td>${chapter.chapter}</td><td>${chapter.right}</td><td>${chapter.wrong}</td></tr>`).join("")}
        </tbody>
      </table>
      <h2 style="margin-top:28px">Yanlışlar</h2>
      <ul>
        ${data.wrong.map((item) => `<li>Soru ${item.number}: senin cevabın ${item.choice || "boş"}, doğru cevap ${item.correct}</li>`).join("") || "<li>Yanlış yok.</li>"}
      </ul>
      <button id="back" class="text" type="button">Listeye dön</button>
    </section>`;
  document.querySelector("#back").addEventListener("click", render);
}

async function coachView() {
  const rows = await api("/coach/attempts");
  app.innerHTML = `
    <table>
      <thead><tr><th>Öğrenci</th><th>Deneme</th><th>Durum</th><th>Puan</th></tr></thead>
      <tbody>
        ${rows.map((row) => `<tr>
          <td>${row.username}</td>
          <td>${row.title}</td>
          <td>${row.status}</td>
          <td>${row.score === null ? "" : `${row.score} / ${row.total}`}${row.late ? " · geç" : ""}</td>
        </tr>`).join("") || `<tr><td colspan="4">Henüz kâğıt yok.</td></tr>`}
      </tbody>
    </table>`;
}

render();
