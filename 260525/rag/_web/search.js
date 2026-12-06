const form = document.querySelector("form");
const button = form.querySelector("button");
const status = document.querySelector("#status");
const results = document.querySelector("#results");
const answer = document.querySelector("#answer");
const sources = document.querySelector("#sources");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fields = new FormData(form);
  const question = fields.get("question").trim();
  results.hidden = true;
  if (!question) {
    status.textContent = "質問を入力してください。";
    form.elements.question.focus();
    return;
  }

  status.textContent = "検索中…";
  button.disabled = true;
  try {
    const response = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question, mode: fields.get("mode"), k: Number(fields.get("k")),
      }),
    });
    if (!response.ok) throw new Error(String(response.status));
    const data = await response.json();
    answer.textContent = data.answer;
    sources.replaceChildren(...data.sources.map((source) => {
      const item = document.createElement("li");
      const location = document.createElement("strong");
      const page = source.page === null ? "" : ` / ${source.page}ページ`;
      location.textContent = `${source.source}${page} / チャンク ${source.ordinal}`;
      const quote = document.createElement("p");
      quote.className = "excerpt";
      quote.textContent = source.text;
      item.append(location, quote);
      return item;
    }));
    status.textContent = data.sources.length ? `${data.sources.length}件の出典` : "出典がありません。";
    results.hidden = false;
  } catch {
    status.textContent = "検索に失敗しました。ローカルサーバーの状態を確認してください。";
  } finally {
    button.disabled = false;
  }
});
