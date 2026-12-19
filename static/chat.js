// Privata meddelanden: listan till vänster och den öppna chatten till höger
const chat = (() => {
  const list = $("#chat-list");
  const requestList = $("#chat-requests");
  const box = $("#chat-messages");
  const form = $("#chat-form");
  const input = form.elements.text;

  let open = null;          // användarnamnet på den man chattar med
  let messages = new Map(); // id -> meddelande, även äldre som hämtats
  let more = false;         // finns det äldre att hämta?
  let state = {};           // läst, skriver och förfrågan
  let drawn = "";           // det som är ritat just nu, så att inget ritas om i onödan
  const drafts = new Map(); // halvskrivet per person

  const shown = () => me && address().page === "chat";

  // ---------- Listan ----------

  function summary(last) {
    const who = last.mine ? "Du: " : "";
    if (last.deleted) return "Meddelandet är borttaget";
    if (last.story) return `${who}svar på en händelse${last.text ? `: ${last.text}` : ""}`;
    return who + (last.text || "📷 Bild");
  }

  function chatRow(item) {
    const row = el("a", "chat-row");
    row.href = `#/m/${item.user.username}`;
    row.classList.toggle("active", item.user.username === open);
    row.classList.toggle("unread", item.unread > 0);
    const text = el("div", "chat-row-text");
    text.append(el("strong", "", item.user.name),
      el("div", "small chat-last", item.typing ? "skriver…" : summary(item.last)));
    row.append(avatar(item.user), text);
    if (item.unread) row.append(el("span", "badge", item.unread));
    else row.append(el("span", "muted small", timeAgo(item.last.created_at).replace(" sedan", "")));
    return row;
  }

  function renderList(chats) {
    const normal = chats.filter((item) => !item.request);
    const asking = chats.filter((item) => item.request);
    list.replaceChildren(...normal.map(chatRow));
    requestList.replaceChildren(...asking.map(chatRow));
    $("#chat-requests-title").hidden = !asking.length;
    $("#no-chats").hidden = chats.length > 0;
    setUnreadChats(chats.filter((item) => item.unread).length);
  }

  // ---------- Meddelandena ----------

  function storyPreview(message) {
    const preview = el("div", "chat-story");
    preview.append(el("div", "muted small", message.mine ? "Du svarade på en händelse" : "Svarade på din händelse"));
    if (message.story.id === null) {
      preview.append(el("div", "muted small", "(Händelsen har försvunnit)"));
    } else if (message.story.image) {
      const image = el("img");
      image.src = message.story.image;
      image.alt = "Händelsen";
      preview.append(image);
    } else {
      preview.append(el("div", `chat-story-text viewer-body color-${message.story.id % 4}`, message.story.text));
    }
    return preview;
  }

  const onlyEmojis = (text) =>
    text.length <= 16 && !/\d/.test(text) && /\p{Extended_Pictographic}/u.test(text)
    && /^(\p{Extended_Pictographic}|\p{Emoji_Component}|\s)+$/u.test(text);

  function reactionRow(message) {
    const row = el("div", "chat-picker");
    for (const emoji of REACTIONS) {
      const pick = button(message.reactions.mine === emoji ? "mine" : "", emoji, () =>
        change(`messages/${message.id}/reaction`, { emoji: message.reactions.mine === emoji ? null : emoji }));
      pick.setAttribute("aria-label", `Reagera med ${emoji}`);
      row.append(pick);
    }
    if (message.mine) {
      const remove = button("", "🗑", () => {
        if (confirm("Ta bort meddelandet för er båda?")) change(`messages/${message.id}`, undefined, "DELETE");
      });
      remove.setAttribute("aria-label", "Ta bort meddelandet");
      row.append(remove);
    }
    return row;
  }

  function messageItem(message) {
    const item = el("div", `message${message.mine ? " mine" : ""}`);
    item.dataset.id = message.id;
    if (message.deleted) {
      item.append(el("div", "message-bubble deleted", "Meddelandet är borttaget"));
      return item;
    }
    const body = el("div", "message-body");
    if (message.story) body.append(storyPreview(message));
    if (message.image) {
      const image = el("img", "message-image");
      image.src = message.image;
      image.alt = "Bild i meddelandet";
      image.addEventListener("load", () => atBottom && toBottom());
      body.append(image);
    }
    if (message.text) {
      body.append(el("div", onlyEmojis(message.text) ? "message-emoji" : "message-bubble", message.text));
    }
    const counts = Object.entries(message.reactions.counts);
    if (counts.length) {
      body.append(el("div", "message-reactions", counts.map(([emoji, n]) => (n > 1 ? `${emoji} ${n}` : emoji)).join(" ")));
    }
    item.append(body, reactionRow(message));
    return item;
  }

  let atBottom = true;
  const toBottom = () => (box.scrollTop = box.scrollHeight);
  box.addEventListener("scroll", () => {
    atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
    if (box.scrollTop < 100) loadOlder();
  });

  function render() {
    const all = [...messages.values()].sort((a, b) => a.id - b.id);
    const { seen, typing } = state;
    const now = JSON.stringify([all, seen, typing, open]);
    if (now === drawn) return;
    drawn = now;
    const rows = [];
    let previous = 0;
    for (const message of all) {
      const time = new Date(message.created_at);
      if (time - previous > 15 * 60000) rows.push(el("div", "chat-time muted small", timeAgo(message.created_at)));
      previous = time;
      rows.push(messageItem(message));
    }
    if (seen && all.at(-1)?.mine) rows.push(el("div", "chat-seen muted small", "Sett"));
    if (typing) {
      const dots = el("div", "message typing");
      dots.append(el("div", "message-bubble", `${state.user.name.split(" ")[0]} skriver…`));
      rows.push(dots);
    }
    if (!all.length) rows.push(el("p", "muted empty", `Säg hej till ${state.user.name}!`));
    const stay = atBottom;
    box.replaceChildren(...rows);
    if (stay) toBottom();
  }

  function merge(some) {
    for (const message of some) messages.set(message.id, message);
  }

  let loadingOlder = false;
  async function loadOlder() {
    if (!more || loadingOlder || !messages.size) return;
    loadingOlder = true;
    const name = open;
    try {
      const before = Math.min(...messages.keys());
      const older = await api(`chats/${name}/older?before=${before}`);
      if (name !== open) return;
      const fromBottom = box.scrollHeight - box.scrollTop;
      merge(older.messages);
      more = older.more;
      render();
      box.scrollTop = box.scrollHeight - fromBottom; // stå kvar där man läste
    } catch {
      // nytt försök när man scrollar igen
    } finally {
      loadingOlder = false;
    }
  }

  // Reagera eller ta bort: servern svarar med meddelandet som det blev
  async function change(path, data, method) {
    const name = open;
    try {
      const message = await api(path, data, method);
      if (name !== open) return;
      merge([message]);
      render();
    } catch (e) {
      alert(e.message);
    }
  }

  // ---------- Hämta ----------

  async function load() {
    const name = open;
    const before = changes;
    const first = !messages.size;
    const data = await api(`chats${name ? `?open=${name}` : ""}`);
    if (!shown() || name !== open || before !== changes) return;
    renderList(data.chats);
    if (!data.open) return;
    state = data.open;
    if (first) more = data.open.more;
    merge(data.open.messages);
    $("#chat-who").replaceChildren(person(data.open.user, `@${data.open.user.username}`));
    $("#chat-request").hidden = !data.open.request;
    $("#chat-request-text").textContent =
      `${data.open.user.name} är inte din vän. Svara eller godkänn för att fortsätta chatta.`;
    $("#chat-view").hidden = false;
    render();
  }

  // Öppna sidan, med eller utan en viss chatt
  async function show(name) {
    if (open && input.value) drafts.set(open, input.value);
    if (name !== open) {
      open = name;
      messages = new Map();
      more = false;
      state = {};
      drawn = "";
      atBottom = true;
      form.reset();
      input.value = drafts.get(name) || "";
      drafts.delete(name);
      box.replaceChildren();
      $("#chat-view").hidden = true;
    }
    $("#chat-empty").hidden = Boolean(name);
    $("#chat-empty").textContent = "Välj en chatt till vänster, eller tryck på 💬 Meddelande på någons profil.";
    try {
      await load();
      if (name && !$("#chat-view").hidden) input.focus();
    } catch (e) {
      if (name !== open) return;
      $("#chat-empty").textContent = e.message;
      $("#chat-empty").hidden = false;
    }
  }

  // Chatten frågar oftare än resten av sidan, så att det går att prata
  async function poll() {
    if (shown() && !document.hidden) {
      try {
        await load();
      } catch {
        // nytt försök om en stund
      }
    }
    setTimeout(poll, 2000);
  }
  setTimeout(poll, 2000);

  // ---------- Skriva ----------

  let told = 0; // när den andra senast fick veta att man skriver
  input.addEventListener("input", () => {
    if (!input.value.trim() || Date.now() - told < 2500) return;
    told = Date.now();
    fetch(`/api/chats/${open}/typing`, { method: "POST" }).catch(() => {});
  });
  // Enter skickar, Skift+Enter ger ny rad
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  setupImagePicker(form);
  onSubmit(form, async (data) => {
    const name = open;
    const message = await api(`chats/${name}`, data);
    if (name !== open) return;
    form.reset();
    told = 0;
    merge([message]);
    state.seen = false;
    atBottom = true;
    render();
    $("#chat-request").hidden = true; // svarar man är förfrågan godkänd
    input.focus();
    load().catch(() => {});
  });

  const emojis = $("#chat-emojis");
  emojis.replaceChildren(...EMOJIS.map((emoji) => button("", emoji, () => {
    input.setRangeText(emoji, input.selectionStart, input.selectionEnd, "end");
    input.focus();
  })));
  $("#chat-emoji").addEventListener("click", () => (emojis.hidden = !emojis.hidden));
  document.addEventListener("click", (event) => {
    if (!event.target.closest("#chat-emojis, #chat-emoji")) emojis.hidden = true;
  });

  $("#chat-accept").addEventListener("click", async () => {
    try {
      await api(`chats/${open}/accept`, {});
      await load();
    } catch (e) {
      alert(e.message);
    }
  });
  $("#chat-decline").addEventListener("click", async () => {
    if (await confirmDelete("Ta bort förfrågan? Den som skrev får inte veta det.", `chats/${open}`)) location.hash = "#/m";
  });

  // Vid utloggning: inget blir kvar till nästa person
  function clear() {
    open = null;
    messages = new Map();
    state = {};
    drawn = "";
    drafts.clear();
    form.reset();
    for (const element of [list, requestList, box, $("#chat-who")]) element.replaceChildren();
    $("#chat-view").hidden = true;
  }

  return { show, clear, isOpenWith: (user) => shown() && !document.hidden && open === user.username };
})();
