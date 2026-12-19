const $ = (selector) => document.querySelector(selector);

const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const STORY_MS = 5000;
const PAGE_SIZE = 20; // samma som i main.py
const REACTIONS = ["❤️", "😂", "😮", "😢", "🔥"]; // samma som i core.py
const EMOJIS = "😀 😂 🥰 😎 😭 😡 🤔 😴 🥳 😱 🙄 👍 👏 🙌 💪 👀 ❤️ 💔 🔥 ✨ 🎉 🎂 ☕ 🍕 🌧️ ☀️ ❄️ 🌸 🐶 🐱 ⚽ 🎵".split(" ");

let me = null;        // inloggad användare
let view = 0;         // höjs vid varje sidbyte, så att sena svar kan ignoreras
let profile = null;   // profilen som visas
let storyGroups = []; // händelser, samlade per person
let changes = 0;      // höjs när man gör något, så att en uppdatering från innan dess kan ignoreras

// ---------- Allmänt ----------

// Anropar servern. Skickar med data = POST, annars GET.
// FormData används när en bild ska med, annars skickas JSON.
async function api(path, data, method) {
  let options = {};
  if (data instanceof FormData) {
    options = { method: "POST", body: data };
  } else if (data !== undefined) {
    options = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    };
  }
  if (method) options.method = method;
  const change = Boolean(options.method);
  let response;
  if (change) changes += 1;
  try {
    response = await fetch("/api/" + path, options);
  } catch {
    throw new Error("Kunde inte nå servern");
  } finally {
    if (change) changes += 1;
  }
  const body = await response.json().catch(() => ({}));
  if (response.status === 401) showAuth();
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : "Något gick fel");
  }
  return body;
}

// Text från användare sätts alltid med textContent, aldrig innerHTML
function el(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function button(className, text, onClick) {
  const element = el("button", className, text);
  element.type = "button";
  element.addEventListener("click", onClick);
  return element;
}

function timeAgo(iso) {
  const date = new Date(iso);
  const minutes = Math.floor((Date.now() - date) / 60000);
  if (minutes < 1) return "just nu";
  if (minutes < 60) return `${minutes} min sedan`;
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} tim sedan`;
  return date.toLocaleString("sv-SE", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

const profileUrl = (user) => `#/u/${user.username}`;

// Profilbilden, eller ett tecknat ansikte (faces.js) om ingen bild finns
function avatar(user, size = "") {
  const image = el("img", `avatar ${size}`);
  image.src = user.avatar || faceUrl(user.username);
  image.alt = "";
  return image;
}

// Bild + namn + en rad under, som länk till profilen
function person(user, subtitle) {
  const link = el("a", "person");
  link.href = profileUrl(user);
  const who = el("div");
  who.append(el("strong", "", user.name), el("div", "muted small", subtitle));
  link.append(avatar(user), who);
  return link;
}

// Skickar ett formulär, låser knappen under tiden och visar fel
function onSubmit(form, send) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const error = form.querySelector(".error");
    const submit = form.querySelector("button:not([type=button])");
    error.textContent = "";
    submit.disabled = true;
    try {
      await send(new FormData(form));
    } catch (e) {
      error.textContent = e.message;
    } finally {
      submit.disabled = false;
    }
  });
}

// Kopplar ihop bildknapp, förhandsvisning och storlekskontroll i ett formulär
function setupImagePicker(form) {
  const input = form.querySelector("input[type=file]");
  const preview = form.querySelector(".preview");
  const image = preview.querySelector("img");
  const error = form.querySelector(".error");

  function clear() {
    input.value = "";
    URL.revokeObjectURL(image.src);
    image.removeAttribute("src");
    preview.hidden = true;
  }

  form.querySelector(".pick-image").addEventListener("click", () => input.click());
  form.querySelector(".remove-image").addEventListener("click", clear);
  form.addEventListener("reset", () => {
    error.textContent = "";
    clear();
  });
  input.addEventListener("change", () => {
    const file = input.files[0];
    error.textContent = "";
    if (!file) return clear();
    if (file.size > MAX_IMAGE_BYTES) {
      error.textContent = "Bilden får vara högst 10 MB";
      return clear();
    }
    URL.revokeObjectURL(image.src);
    image.src = URL.createObjectURL(file);
    preview.hidden = false;
  });
}

const closeDialogs = () => document.querySelectorAll("dialog[open]").forEach((d) => d.close());
const fromTemplate = (id) => $(id).content.firstElementChild.cloneNode(true);

async function confirmDelete(question, path) {
  if (!confirm(question)) return false;
  try {
    await api(path, undefined, "DELETE");
    return true;
  } catch (e) {
    alert(e.message);
    return false;
  }
}

// ---------- Ändra ----------

// Samma ruta används för inlägg, tillägg och kommentarer
let editing = null;

function showOriginalImage() {
  if (!editing?.keepImage) return;
  const preview = $("#edit-form .preview");
  preview.querySelector("img").src = editing.original;
  preview.hidden = false;
}

function openEditor({ title, path, item, maxLength, onSaved }) {
  const form = $("#edit-form");
  form.reset();
  editing = { path, onSaved, original: item.image, keepImage: Boolean(item.image) };
  $("#edit-title").textContent = title;
  form.elements.text.maxLength = maxLength;
  form.elements.text.value = item.text;
  showOriginalImage();
  $("#edit-dialog").showModal();
}

setupImagePicker($("#edit-form"));
$("#edit-form .remove-image").addEventListener("click", () => (editing.keepImage = false));
$("#edit-form input[type=file]").addEventListener("change", (event) => {
  if (!event.target.files.length) showOriginalImage(); // för stor eller ångrad: visa den gamla igen
});
onSubmit($("#edit-form"), async (data) => {
  if (!editing.keepImage) data.append("remove_image", "true");
  const updated = await api(editing.path, data, "PUT");
  $("#edit-dialog").close();
  editing.onSaved(updated);
});

// ---------- Reaktioner och kommentarer ----------

// Omröstningen i ett inlägg. Resultatet syns alltid, och man kan byta röst.
function pollBox(post) {
  const box = el("div", "poll");

  function draw() {
    const focused = [...box.children].indexOf(document.activeElement);
    const { options, total, mine } = post.poll;
    const most = Math.max(...options.map((option) => option.votes));
    box.replaceChildren(...options.map((option) => {
      const percent = total ? Math.round((100 * option.votes) / total) : 0;
      const row = button("poll-option", undefined, () => vote(mine === option.id ? null : option.id));
      row.classList.toggle("mine", mine === option.id);
      row.classList.toggle("leading", option.votes > 0 && option.votes === most);
      row.setAttribute("aria-pressed", mine === option.id);
      const fill = el("span", "poll-fill");
      fill.style.width = `${percent}%`;
      const faces = el("span", "faces");
      faces.append(...option.people.slice(0, 3).map((user) => avatar(user, "tiny")));
      row.append(fill, el("span", "poll-text", (mine === option.id ? "✓ " : "") + option.text), faces,
        el("span", "poll-percent", `${percent} %`));
      if (option.people.length) {
        const who = el("span", "who poll-who");
        who.append(...option.people.slice(0, 8).map((user) => {
          const line = el("span", "reactor");
          line.append(avatar(user, "small"), el("span", "reactor-name", user.id === me.id ? "Du" : user.name));
          return line;
        }));
        const others = option.votes - Math.min(8, option.people.length);
        if (others) who.append(el("span", "muted small", `och ${others} till`));
        row.append(who);
      }
      return row;
    }), el("div", "muted small", total === 1 ? "1 röst" : `${total} röster`));
    if (focused >= 0) box.children[focused]?.focus();
  }

  async function vote(option) {
    try {
      post.poll = await api(`posts/${post.id}/vote`, { option }, "PUT");
      draw();
    } catch (e) {
      alert(e.message);
    }
  }

  box.sync = (fresh) => {
    if (!fresh || JSON.stringify(fresh) === JSON.stringify(post.poll)) return;
    post.poll = fresh;
    draw();
  };
  draw();
  return box;
}

// På inlägg syns alla emojis. På kommentarer (compact) bara de som använts, tills man trycker Reagera.
function reactionBar(url, reactions, compact) {
  const bar = el("div", "reactions");
  let open = false;

  // Bara egna inlägg har reactions.who: håll musen över en emoji för att se vilka
  const popup = el("div", "who");
  popup.hidden = true;
  let hideTimer;
  let hovered; // emojin som listan visas för
  function showWho(emoji) {
    clearTimeout(hideTimer);
    hovered = emoji;
    const people = reactions.who;
    popup.hidden = !people?.length;
    if (popup.hidden) return;
    // De som valt just den här emojin först
    const sorted = [...people].sort((a, b) => (b.emoji === emoji) - (a.emoji === emoji));
    popup.replaceChildren(el("div", "muted small", `${people.length} har reagerat`), ...sorted.map(reactorRow));
  }
  // Liten fördröjning så att man hinner flytta musen in i listan
  const hideWho = () => (hideTimer = setTimeout(() => (popup.hidden = true), 250));
  popup.addEventListener("mouseenter", () => clearTimeout(hideTimer));
  popup.addEventListener("mouseleave", hideWho);

  function draw() {
    const shown = compact && !open ? REACTIONS.filter((e) => reactions.counts[e]) : REACTIONS;
    const buttons = shown.map((emoji) => {
      const count = reactions.counts[emoji];
      const chip = button("reaction", count ? `${emoji} ${count}` : emoji, () => choose(emoji));
      chip.setAttribute("aria-pressed", reactions.mine === emoji);
      chip.classList.toggle("mine", reactions.mine === emoji);
      if (count) {
        chip.addEventListener("mouseenter", () => showWho(emoji));
        chip.addEventListener("focus", () => showWho(emoji));
        chip.addEventListener("mouseleave", hideWho);
        chip.addEventListener("blur", hideWho);
      }
      return chip;
    });
    if (compact) {
      buttons.push(button("link", open ? "Stäng" : "Reagera", () => {
        open = !open;
        draw();
      }));
    }
    bar.replaceChildren(...buttons, popup);
  }

  // Samma emoji en gång till tar bort reaktionen
  async function choose(emoji) {
    try {
      reactions = await api(url, { emoji: reactions.mine === emoji ? null : emoji });
    } catch (e) {
      return alert(e.message);
    }
    open = false;
    const showing = !popup.hidden;
    draw();
    if (showing) showWho(emoji); // uppdatera listan om den är framme
  }

  // Nya siffror från servern
  bar.sync = (fresh) => {
    if (JSON.stringify(fresh) === JSON.stringify(reactions)) return;
    reactions = fresh;
    const showing = !popup.hidden;
    const focused = [...bar.children].indexOf(document.activeElement);
    draw();
    if (focused >= 0) bar.children[focused]?.focus();
    if (showing) showWho(hovered);
    else popup.hidden = true;
  };

  draw();
  return bar;
}

function reactorRow(user) {
  const row = el("a", "reactor");
  row.href = profileUrl(user);
  row.append(avatar(user, "small"), el("span", "reactor-name", user.id === me.id ? "Du" : user.name),
    el("span", "", user.emoji));
  return row;
}

// "❤️ Dina vänner Pim, Majvor och 2 till gillar det här"
function friendLine(friends) {
  const emojis = [...new Set(friends.map((friend) => friend.emoji))];
  const link = (friend) => {
    const name = el("a", "", friend.name);
    name.href = profileUrl(friend);
    return name;
  };
  const [first, second, ...rest] = friends;
  const who = [friends.length === 1 ? "Din vän " : "Dina vänner ", link(first)];
  if (second) who.push(rest.length ? ", " : " och ", link(second));
  if (rest.length) who.push(` och ${rest.length} till`);
  const verb = emojis.join("") === "❤️" ? " gillar det här" : " har reagerat";

  const faces = el("span", "faces");
  faces.append(...friends.slice(0, 3).map((friend) => avatar(friend, "tiny")));
  const text = el("span");
  text.append(...who, verb);
  const line = el("div", "friend-reactions");
  line.append(faces, el("span", "", emojis.join("")), text);
  return line;
}

function commentForm(post, parent, placeholder, onSent) {
  const form = fromTemplate("#comment-template");
  form.elements.text.placeholder = placeholder;
  setupImagePicker(form);
  onSubmit(form, async (data) => {
    if (parent) data.append("parent_id", parent.id);
    const comment = await api(`posts/${post.id}/comments`, data);
    form.reset();
    onSent(comment);
  });
  return form;
}

function commentItem(comment, reply, removed) {
  const item = el("div", "comment");
  item.dataset.comment = comment.id;
  const picture = el("a");
  picture.href = profileUrl(comment.user);
  picture.append(avatar(comment.user, "small"));

  const name = el("a", "comment-name", comment.user.name);
  name.href = profileUrl(comment.user);
  const bubble = el("div", "bubble");
  bubble.append(name);
  if (comment.text) bubble.append(el("div", "comment-text", comment.text));

  const body = el("div", "comment-body");
  body.append(bubble);
  if (comment.image) {
    const image = el("img", "comment-image");
    image.src = comment.image;
    image.alt = "Bild i kommentaren";
    body.append(image);
  }
  const meta = el("div", "comment-meta");
  meta.append(
    el("span", "muted small", timeAgo(comment.created_at) + (comment.edited ? " · ändrad" : "")),
    button("link", "Svara", () => reply(comment)),
  );
  if (comment.user.id === me.id) {
    meta.append(
      button("link", "Ändra", () => openEditor({
        title: "Ändra kommentaren",
        path: `comments/${comment.id}`,
        item: comment,
        maxLength: 1000,
        onSaved: (updated) => item.replaceWith(commentItem(updated, reply, removed)),
      })),
      button("link", "Ta bort", async () => {
        if (await confirmDelete("Ta bort kommentaren? Svaren försvinner också.", `comments/${comment.id}`)) {
          removed(item);
        }
      }),
    );
  }
  const bar = reactionBar(`comments/${comment.id}/reaction`, comment.reactions, true);
  meta.append(bar);
  body.append(meta);
  item.append(picture, body);
  item.sync = (fresh) => {
    const same = ["text", "image", "edited"].every((key) => fresh[key] === comment[key]);
    if (same) bar.sync(fresh.reactions);
    else item.replaceWith(commentItem(fresh, reply, removed));
  };
  return item;
}

// Jämför det som visas med det servern har: uppdaterar, tar bort och lägger till.
// Det man själv håller på att skriva får stå kvar.
function syncComments(list, fresh, make) {
  const byId = new Map(fresh.map((comment) => [String(comment.id), comment]));
  for (const element of [...list.children]) {
    const id = element.dataset.comment;
    const writing = [...element.querySelectorAll("form")].some((form) => form.elements.text.value.trim());
    if (byId.has(id)) element.sync(byId.get(id));
    else if (!writing) element.remove();
    byId.delete(id);
  }
  for (const comment of byId.values()) {
    const element = make(comment);
    if (comment.user.id !== me.id) {
      (element.matches(".comment") ? element : element.querySelector(".comment")).classList.add("fresh");
    }
    list.append(element);
  }
}

const hasComment = (list, comment) => [...list.children].some((e) => e.dataset.comment === String(comment.id));

// En kommentar med sina svar. changed(n) säger att antalet kommentarer ändrats med n.
function commentThread(post, comment, changed) {
  const thread = el("div", "thread");
  thread.dataset.comment = comment.id;
  const replies = el("div", "replies");
  let form = null;

  const replyItem = (answer) => commentItem(answer, reply, (item) => {
    item.remove();
    changed(-1);
  });

  function reply(to) {
    if (!form) {
      form = commentForm(post, comment, "", (answer) => {
        form.remove();
        form = null;
        if (hasComment(replies, answer)) return; // hann komma med en uppdatering
        replies.append(replyItem(answer));
        changed(1);
      });
      thread.append(form);
    }
    const input = form.elements.text;
    input.placeholder = `Svara ${to.user.name}…`;
    // Svar på ett svar börjar med @namn, så man ser vem det gäller
    if (/^(@\S+ )?$/.test(input.value)) {
      input.value = to.id !== comment.id && to.user.id !== me.id ? `@${to.user.username} ` : "";
    }
    input.focus();
  }

  replies.append(...(comment.replies ?? []).map(replyItem));
  const top = commentItem(comment, reply, () => {
    const count = thread.querySelectorAll(".comment").length;
    thread.remove();
    changed(-count);
  });
  thread.append(top, replies);
  thread.sync = (fresh) => {
    thread.querySelector(".comment").sync(fresh);
    syncComments(replies, fresh.replies, replyItem);
  };
  return thread;
}

// Knappen som visar kommentarerna. De hämtas första gången man trycker.
function commentToggle(post, section) {
  let count = post.comment_count;
  let loaded = false;
  let list = null;
  const toggle = button("link comment-toggle", "", () => open());

  function label() {
    toggle.textContent = count ? `💬 ${count} ${count === 1 ? "kommentar" : "kommentarer"}` : "💬 Kommentera";
  }

  function changed(n) {
    count += n;
    label();
  }

  async function open(focus = true) {
    if (loaded) {
      section.hidden = !section.hidden;
      return;
    }
    loaded = true;
    try {
      const comments = await api(`posts/${post.id}/comments`);
      count = comments.reduce((sum, c) => sum + 1 + c.replies.length, 0);
      label();
      list = el("div", "threads");
      list.append(...comments.map((c) => commentThread(post, c, changed)));
      const form = commentForm(post, null, "Skriv en kommentar", (comment) => {
        if (hasComment(list, comment)) return;
        list.append(commentThread(post, comment, changed));
        changed(1);
      });
      section.replaceChildren(list, form);
      section.hidden = false;
      if (focus) form.elements.text.focus();
    } catch (e) {
      loaded = false;
      alert(e.message);
    }
  }

  toggle.show = () => open(false);
  toggle.isOpen = () => Boolean(list) && !section.hidden;
  toggle.sync = (fresh) => {
    if (fresh.comments && list) syncComments(list, fresh.comments, (c) => commentThread(post, c, changed));
    count = fresh.comment_count;
    label();
  };
  label();
  return toggle;
}

// ---------- Bygg vidare ----------

// Ett tillägg visas inne i inlägget, med namnet på den som skrev det
function additionItem(post, addition) {
  const item = el("div", "addition");
  const when = `byggde vidare · ${timeAgo(addition.created_at)}${addition.edited ? " · ändrat" : ""}`;
  item.append(person(addition.user, when));
  if (addition.text) item.append(el("p", "post-text", addition.text));
  if (addition.image) {
    const image = el("img", "addition-image");
    image.src = addition.image;
    image.alt = "Bild i tillägget";
    item.append(image);
  }

  const tools = el("div", "comment-meta");
  if (addition.user.id === me.id) {
    tools.append(button("link", "Ändra", () => openEditor({
      title: "Ändra tillägget",
      path: `additions/${addition.id}`,
      item: addition,
      maxLength: 5000,
      onSaved: (updated) => item.replaceWith(additionItem(post, updated)),
    })));
  }
  // Den som äger inlägget får ta bort andras tillägg
  if (addition.user.id === me.id || post.user.id === me.id) {
    tools.append(button("link", "Ta bort", async () => {
      if (await confirmDelete("Ta bort tillägget?", `additions/${addition.id}`)) item.remove();
    }));
  }
  item.append(tools);
  return item;
}

function additionToggle(post, list, actions) {
  let form = null;
  return button("link add-on", "🧩 Bygg vidare", () => {
    if (form) {
      form.hidden = !form.hidden;
    } else {
      form = fromTemplate("#addition-template");
      setupImagePicker(form);
      onSubmit(form, async (data) => {
        const addition = await api(`posts/${post.id}/additions`, data);
        form.reset();
        form.hidden = true;
        const item = additionItem(post, addition);
        list.prepend(item); // nyast överst
        item.scrollIntoView({ block: "nearest", behavior: "smooth" });
      });
      actions.before(form);
    }
    if (!form.hidden) form.elements.text.focus();
  });
}

// ---------- Inlägg ----------

// Fyller en lista med inlägg. more = hämta nästa sida och lägg den underst.
// endless = flödet på startsidan, där servern fyller på. Det är slut först när en sida kommer tom.
async function fillList(list, marker, query, more, endless) {
  const current = view;
  const last = more ? [...list.querySelectorAll(".post")].at(-1) : null;
  const posts = await api(`posts?${query}${last ? `&before=${last.dataset.id}` : ""}`);
  // Släng svaret om man bytt vy, eller om listan hann laddas om under tiden
  if (current !== view || (last && !last.isConnected)) return;
  const cards = posts.map(postCard);
  if (more) list.append(...cards);
  else list.replaceChildren(...cards);
  marker.hidden = endless ? !posts.length : posts.length < PAGE_SIZE;
  if (endless && more && !posts.length) {
    const tip = feedName() === "friends" ? " Lägg till fler vänner så finns det mer att läsa." : "";
    list.append(el("p", "muted empty", `✨ Du har sett allt.${tip}`));
  }
  updateEmptyTexts();
}

// Nästa sida hämtas av sig själv när man närmar sig slutet av listan
function autoLoad(marker, load) {
  let busy = false;
  // observe på nytt ger ett nytt besked, även om markören syntes hela tiden
  const check = () => {
    busy = false;
    observer.unobserve(marker);
    observer.observe(marker);
  };
  const observer = new IntersectionObserver(async (entries) => {
    if (busy || !entries.at(-1).isIntersecting) return;
    busy = true;
    marker.textContent = "Hämtar fler…";
    try {
      await load();
      check();
    } catch {
      marker.textContent = "Det gick inte att hämta fler. Försöker igen…";
      setTimeout(check, 5000);
    }
  }, { rootMargin: "400px" });
  observer.observe(marker);
}

function updateEmptyTexts() {
  $("#no-posts").hidden = $("#posts").childElementCount > 0;
  $("#no-profile-posts").hidden = $("#profile-posts").childElementCount > 0;
  $("#no-group-posts").hidden = $("#group-posts").childElementCount > 0 || !groups.current?.can_see;
}

// Valet direkt på det egna inlägget, sparas så fort man ändrar det
function extendRow(post) {
  const row = el("div", "extend-row");
  const label = el("label", "inline", "🧩 Får byggas på av:");
  const select = el("select");
  for (const [value, text] of [["none", "Ingen"], ["friends", "Vänner"], ["all", "Alla"]]) {
    const option = el("option", "", text);
    option.value = value;
    select.append(option);
  }
  select.value = post.extend;
  label.append(select);
  const saved = el("span", "saved");
  select.addEventListener("change", async () => {
    saved.textContent = "";
    try {
      await api(`posts/${post.id}/extend`, { extend: select.value }, "PUT");
      post.extend = select.value;
      for (const card of cardsOf(post.id)) card.querySelector(".extend-row select").value = select.value;
      saved.textContent = "Sparat ✓";
    } catch (e) {
      select.value = post.extend;
      alert(e.message);
    }
  });
  row.append(saved, label);
  return row;
}

// Samma inlägg kan visas både i flödet och i rutan från en avisering
const cardsOf = (id) => document.querySelectorAll(`.post[data-id="${id}"]`);

function postCard(post) {
  const card = el("article", "card post");
  card.dataset.id = post.id;
  const mine = post.user.id === me.id;

  const additions = el("div", "additions");
  const drawAdditions = () =>
    additions.replaceChildren(...post.additions.map((a) => additionItem(post, a)).reverse());
  drawAdditions();
  const original = el("div", "original");

  if (post.group) {
    const link = el("a", "post-group", `${post.group.icon} ${post.group.name}${post.group.private ? " 🔒" : ""}`);
    link.href = `#/g/${post.group.id}`;
    original.append(link);
  }
  const head = el("div", "post-head");
  let subtitle = `@${post.user.username} · ${timeAgo(post.created_at)}`;
  if (post.edited) subtitle += " · ändrat";
  if (!mine && post.extend !== "none") {
    subtitle += ` · 🧩 öppet för ${post.extend === "all" ? "alla" : "vänner"}`;
  }
  head.append(person(post.user, subtitle));
  if (mine) {
    const edit = button("icon-button edit", "✏️", () => openEditor({
      title: "Ändra inlägget",
      path: `posts/${post.id}`,
      item: post,
      maxLength: 5000,
      onSaved: (updated) => cardsOf(post.id).forEach((copy) => copy.replaceWith(postCard(updated))),
    }));
    edit.setAttribute("aria-label", "Ändra inlägget");
    head.append(edit);
  }
  if (post.can_delete) { // även den som startat gruppen får ta bort
    const remove = button("icon-button delete", "🗑", async () => {
      const question = "Ta bort inlägget? Kommentarer och tillägg försvinner också.";
      if (!(await confirmDelete(question, `posts/${post.id}`))) return;
      cardsOf(post.id).forEach((copy) => copy.remove());
      if (!$("#post-dialog .post")) $("#post-dialog").close();
      updateEmptyTexts();
    });
    remove.setAttribute("aria-label", "Ta bort inlägget");
    head.append(remove);
  }
  original.append(head);
  if (post.text) original.append(el("p", "post-text", post.text));
  if (post.image) {
    const image = el("img", "post-image");
    image.src = post.image;
    image.alt = "Bild i inlägget";
    original.append(image);
  }
  const poll = post.poll && pollBox(post);
  if (poll) original.append(poll);
  if (mine) original.append(extendRow(post));
  card.append(additions, original);

  const actions = el("div", "post-actions");
  const comments = el("div", "comments");
  comments.hidden = true;
  const links = el("span", "post-links");
  if (post.can_extend) links.append(additionToggle(post, additions, actions));
  const toggle = commentToggle(post, comments);
  links.append(toggle);
  const bar = reactionBar(`posts/${post.id}/reaction`, post.reactions);
  actions.append(bar, links);

  let line = null;
  function drawFriends(friends) {
    line?.remove();
    line = friends.length ? friendLine(friends) : null;
    if (line) original.after(line);
  }
  drawFriends(post.reactions.friends);
  card.append(actions, comments);

  card.showComments = toggle.show;
  card.commentsOpen = toggle.isOpen;
  // Nytt från servern: reaktioner, tillägg och kommentarer
  card.sync = (fresh) => {
    const differs = (a, b) => JSON.stringify(a) !== JSON.stringify(b);
    if (differs(fresh.reactions.friends, post.reactions.friends)) drawFriends(fresh.reactions.friends);
    bar.sync(fresh.reactions);
    poll?.sync(fresh.poll);
    const newAdditions = differs(fresh.additions, post.additions);
    post.reactions = fresh.reactions;
    post.additions = fresh.additions;
    if (newAdditions) drawAdditions();
    toggle.sync(fresh);
  };
  return card;
}

const feedName = () => (address().explore ? "all" : "friends");
const fillFeed = (more) => fillList($("#posts"), $("#more-posts"), `feed=${feedName()}`, more, true);

async function loadPosts() {
  try {
    await fillFeed(false);
  } catch (e) {
    $("#post-form .error").textContent = e.message;
  }
}

autoLoad($("#more-posts"), () => fillFeed(true));

// Nya inlägg dyker upp av sig själva överst
async function pollFeed() {
  const inGroup = address().page === "group";
  if (inGroup && !(await groups.poll())) return;
  const list = inGroup ? $("#group-posts") : $("#posts");
  const query = inGroup ? `group=${groups.current.id}` : `feed=${feedName()}`;
  const current = view;
  const first = list.querySelector(".post");
  const posts = await api(`updates?${query}&after=${first?.dataset.id || 0}`);
  if (current === view && (!first || first.isConnected)) {
    const shown = new Set([...list.querySelectorAll(".post")].map((card) => Number(card.dataset.id)));
    list.prepend(...posts.filter((post) => !shown.has(post.id)).map(postCard));
    updateEmptyTexts();
  }
}

function onScreen(card) {
  const box = card.getBoundingClientRect();
  return box.width > 0 && box.bottom > 0 && box.top < window.innerHeight;
}

// Inläggen som syns, aviseringar och vänförfrågningar hålls färska
async function pollLive() {
  const current = view;
  const before = changes;
  const username = address().username;
  const cards = [...document.querySelectorAll(".post")].filter(onScreen);
  const ids = (some) => [...new Set(some.map((card) => card.dataset.id))].join(",");
  let query = `posts=${ids(cards)}&comments=${ids(cards.filter((card) => card.commentsOpen()))}`;
  if (latestNotice !== null) query += `&after=${latestNotice}&after_message=${latestMessage}`;
  if (username) query += `&profile=${username}`;
  const live = await api(`live?${query}`);
  if (current !== view || before !== changes) return; // gammalt svar, nästa kommer snart

  const posts = new Map(live.posts.map((post) => [String(post.id), post]));
  for (const card of cards) {
    if (card.isConnected && posts.has(card.dataset.id)) card.sync(posts.get(card.dataset.id));
  }
  receiveNotices(live);
  // Har någon svarat på en vänförfrågan eller tagit bort en vän?
  if (username && profile?.username === username && live.friend_status !== profile.friend_status) {
    const data = await api(`users/${username}`);
    if (current === view && before === changes) renderProfile(data);
  }
}

async function poll() {
  if (me && !document.hidden) {
    try {
      if (["home", "group"].includes(address().page)) await pollFeed();
      if (me) await pollLive();
    } catch {
      // nytt försök om en stund
    }
  }
  setTimeout(poll, 5000);
}
setTimeout(poll, 5000);

$("#tempo").addEventListener("change", async (event) => {
  try {
    await api("tempo", { tempo: event.target.value }, "PUT");
  } catch (e) {
    alert(e.message);
  }
});

// Omröstning i ett nytt inlägg: två svar från början, högst fem
function addPollOption() {
  const row = el("div", "poll-edit-row");
  const input = el("input");
  input.name = "options";
  input.maxLength = 80;
  input.autocomplete = "off";
  const remove = button("icon-button", "✕", () => {
    row.remove();
    labelPollOptions();
  });
  remove.setAttribute("aria-label", "Ta bort svaret");
  row.append(input, remove);
  $("#poll-options").append(row);
  labelPollOptions();
  return input;
}

function labelPollOptions() {
  const rows = [...$("#poll-options").children];
  rows.forEach((row, i) => {
    row.querySelector("input").placeholder = `Svar ${i + 1}`;
    row.querySelector("input").setAttribute("aria-label", `Svar ${i + 1}`);
    row.querySelector("button").hidden = rows.length <= 2;
  });
  $("#poll-more").hidden = rows.length >= 5;
}

function showPollEditor(open) {
  $("#poll-options").replaceChildren();
  $("#poll-editor").hidden = !open;
  $("#poll-toggle").setAttribute("aria-expanded", open);
  labelPostForm();
  if (open) [addPollOption(), addPollOption()][0].focus();
}
function labelPostForm() {
  const group = address().page === "group";
  $("#post-form textarea").placeholder = !$("#poll-editor").hidden ? "Vad vill du fråga?"
    : group ? "Skriv något till gruppen" : `Vad händer, ${me?.name ?? ""}?`;
}

// Samma ruta används på startsidan och i grupperna. Ett utkast följer inte med till ett annat ställe.
function movePostForm(place) {
  const postForm = $("#post-form");
  if ((postForm.dataset.place ?? "home") !== place) {
    postForm.reset();
    postForm.dataset.place = place;
    if (place === "home") $("#home .feed-tabs").before(postForm);
    else $("#group-form-slot").append(postForm);
  }
  labelPostForm();
}
$("#poll-toggle").addEventListener("click", () => showPollEditor($("#poll-editor").hidden));
$("#poll-more").addEventListener("click", () => addPollOption().focus());
$("#poll-options").addEventListener("keydown", (event) => {
  if (event.key === "Enter") event.preventDefault(); // publicera inte mitt i
});
$("#post-form").addEventListener("reset", () => showPollEditor(false));

setupImagePicker($("#post-form"));
onSubmit($("#post-form"), async (data) => {
  const group = address().page === "group" ? groups.current : null;
  if (group) data.append("group", group.id);
  const post = await api("posts", data);
  $("#post-form").reset();
  $(group ? "#group-posts" : "#posts").prepend(postCard(post));
  updateEmptyTexts();
});

// ---------- Händelser ----------

let viewing = [0, 0]; // [person, händelse] som visas
let viewerGroups = []; // händelserna som bläddras i visaren
let viewerTimer;
let viewerLeft = 0;    // så länge till ska händelsen visas
let viewerStarted = 0;

const unseen = (group) => group.stories.filter((story) => !story.seen);

async function loadStories() {
  const current = view;
  try {
    const groups = await api(`stories?feed=${address().explore ? "all" : "friends"}`);
    if (current !== view) return;
    storyGroups = groups;
    renderStories();
  } catch (e) {
    $("#post-form .error").textContent = e.message;
  }
}

// Ringen: ljus = något nytt, mörk = allt sett, grå = ingen händelse
function storyCircle(user, label, group, onClick) {
  const circle = button("story", undefined, onClick);
  if (!group) circle.classList.add("none");
  else if (!unseen(group).length) circle.classList.add("seen");
  const ring = el("span", "ring");
  ring.append(avatar(user, "big"));
  circle.append(ring, el("span", "story-name", label));
  return circle;
}

function renderStories() {
  const mine = storyGroups.findIndex((group) => group.user.id === me.id);
  const own = el("div", "story-own");
  const circle = storyCircle(me, "Din händelse", storyGroups[mine],
    () => (mine < 0 ? openStoryDialog() : openViewer(mine)));
  const add = button("add-story", "+", openStoryDialog);
  add.setAttribute("aria-label", "Ny händelse");
  own.append(circle, add);

  const others = storyGroups.flatMap((group, index) =>
    index === mine ? [] : [storyCircle(group.user, group.user.name, group, () => openViewer(index))]);
  $("#stories").replaceChildren(own, ...others);
}

function openStoryDialog() {
  storyEditor.open(); // story-editor.js
}

// Har personen något nytt visas bara det nya, annars allt igen
function openViewer(index) {
  const onlyNew = unseen(storyGroups[index]).length > 0;
  viewerGroups = storyGroups
    .map((group) => {
      const fresh = unseen(group);
      return { user: group.user, stories: fresh.length || onlyNew ? fresh : group.stories };
    })
    .filter((group) => group.stories.length);
  showStory(viewerGroups.findIndex((group) => group.user.id === storyGroups[index].user.id), 0);
  $("#viewer").showModal();
}

function showStory(g, s) {
  clearTimeout(viewerTimer);
  // I ändarna hoppar vi till föregående eller nästa person
  if (s < 0 && g > 0) {
    g -= 1;
    s = viewerGroups[g].stories.length - 1;
  } else if (s < 0) {
    s = 0;
  } else if (s >= viewerGroups[g].stories.length) {
    g += 1;
    s = 0;
  }
  if (g >= viewerGroups.length) return $("#viewer").close();
  viewing = [g, s];

  const { user, stories } = viewerGroups[g];
  const story = stories[s];
  if (!story.seen) {
    story.seen = true;
    api(`stories/${story.id}/view`, undefined, "POST").catch(() => {});
  }
  $("#viewer-progress").replaceChildren(
    ...stories.map((_, i) => el("span", i < s ? "done" : i === s ? "now" : "")));
  $("#viewer-who").replaceChildren(person(user, timeAgo(story.created_at)));
  $("#viewer-delete").hidden = user.id !== me.id;
  $("#viewer-body").className = "viewer-body" + (story.image ? "" : ` text-only color-${story.id % 4}`);
  $("#viewer-image").hidden = !story.image;
  if (story.image) $("#viewer-image").src = story.image;
  $("#viewer-text").textContent = story.text;
  const reply = $("#viewer-reply");
  reply.hidden = user.id === me.id;
  reply.reset();
  reply.elements.text.placeholder = `Svara ${user.name.split(" ")[0]}…`;
  reply.querySelector(".error").textContent = "";
  $("#viewer-sent").textContent = "";
  runStory(STORY_MS);
}

function runStory(time) {
  clearTimeout(viewerTimer);
  viewerLeft = time;
  viewerStarted = Date.now();
  $("#viewer").classList.remove("paused");
  viewerTimer = setTimeout(() => showStory(viewing[0], viewing[1] + 1), time);
}

// Händelsen står still medan man skriver ett svar
function pauseStory() {
  if ($("#viewer").classList.contains("paused")) return;
  clearTimeout(viewerTimer);
  viewerLeft = Math.max(500, viewerLeft - (Date.now() - viewerStarted));
  $("#viewer").classList.add("paused");
}

const viewerReply = $("#viewer-reply");
viewerReply.elements.text.addEventListener("focus", pauseStory);
viewerReply.elements.text.addEventListener("blur", (event) => {
  if ($("#viewer").open && !event.target.value.trim()) runStory(viewerLeft);
});

async function replyToStory(text) {
  const story = viewerGroups[viewing[0]].stories[viewing[1]];
  const data = new FormData();
  data.append("text", text);
  await api(`stories/${story.id}/reply`, data);
  if (viewerGroups[viewing[0]]?.stories[viewing[1]] !== story) return;
  viewerReply.reset();
  viewerReply.elements.text.blur();
  $("#viewer-sent").textContent = `${text.length < 5 ? `${text} ` : ""}Skickat till chatten ✓`;
  if ($("#viewer").classList.contains("paused")) runStory(viewerLeft);
}

onSubmit(viewerReply, async () => {
  const text = viewerReply.elements.text.value.trim();
  if (text) await replyToStory(text);
});
$("#viewer-emojis").replaceChildren(...REACTIONS.map((emoji) => {
  const send = button("", emoji, () => replyToStory(emoji).catch((e) => {
    viewerReply.querySelector(".error").textContent = e.message;
  }));
  send.setAttribute("aria-label", `Skicka ${emoji}`);
  return send;
}));

$("#viewer").addEventListener("close", () => {
  clearTimeout(viewerTimer);
  if (me) renderStories(); // ringen blir mörk när allt är sett
});
$("#viewer").addEventListener("keydown", (event) => {
  if (event.target === viewerReply.elements.text) return;
  if (event.key === "ArrowLeft") showStory(viewing[0], viewing[1] - 1);
  if (event.key === "ArrowRight") showStory(viewing[0], viewing[1] + 1);
});
$("#viewer-prev").addEventListener("click", () => showStory(viewing[0], viewing[1] - 1));
$("#viewer-next").addEventListener("click", () => showStory(viewing[0], viewing[1] + 1));
$("#viewer-who").addEventListener("click", () => $("#viewer").close());

$("#viewer-delete").addEventListener("click", async () => {
  const [g, s] = viewing;
  const story = viewerGroups[g].stories[s];
  clearTimeout(viewerTimer);
  if (!confirm("Ta bort händelsen?")) return showStory(g, s);
  try {
    await api(`stories/${story.id}`, undefined, "DELETE");
  } catch (e) {
    alert(e.message);
  }
  $("#viewer").close();
  loadStories();
});

// ---------- Vänner ----------

// Knapparna beror på hur ni känner varandra just nu
function friendButtons(user, status) {
  const action = (text, method, style = "") =>
    button(`button ${style}`, text, () => setFriendship(user, method));
  if (status === "none") return [action("➕ Lägg till vän", "POST")];
  if (status === "sent") {
    return [el("span", "muted", "Vänförfrågan skickad"), action("Ångra", "DELETE", "secondary")];
  }
  if (status === "received") return [action("Acceptera", "POST"), action("Neka", "DELETE", "secondary")];
  if (status === "friends") {
    const unfriend = button("button secondary", "Ta bort vän", () => {
      if (confirm(`Ta bort ${user.name} som vän?`)) setFriendship(user, "DELETE");
    });
    return [el("span", "chip", "✓ Vänner"), unfriend];
  }
  return [];
}

// POST = lägg till eller acceptera, DELETE = ta bort, neka eller ångra
async function setFriendship(user, method) {
  try {
    await api(`friends/${user.username}`, {}, method);
  } catch (e) {
    alert(e.message);
  }
  if (!me) return;
  loadRequests();
  loadSuggestions();
  refresh();
}

let requests = [];        // obesvarade vänförfrågningar till dig
let unread = 0;           // olästa aviseringar
let latestNotice = null;  // id för den senaste, null tills vi frågat första gången
let latestStory = null;   // id för den senaste händelsen
let unreadChats = 0;      // chattar med något oläst
let latestMessage = 0;    // id för det senaste meddelandet

function updateBadges() {
  const notices = requests.length + unread;
  const counts = { notices, chats: unreadChats, all: notices + unreadChats };
  for (const badge of document.querySelectorAll("#dock .badge")) {
    badge.textContent = counts[badge.dataset.for];
    badge.hidden = !counts[badge.dataset.for];
  }
}

function setUnreadChats(count) {
  unreadChats = count;
  updateBadges();
}

function renderRequests(users) {
  $("#request-list").replaceChildren(...users.map((user) => {
    const row = el("div", "request");
    const buttons = el("div", "friendship");
    buttons.append(...friendButtons(user, "received"));
    row.append(person(user, "vill bli din vän"), buttons);
    return row;
  }));
  $("#no-requests").hidden = users.length > 0;
  requests = users;
  updateBadges();
}

async function loadRequests() {
  const current = view;
  try {
    const users = await api("friend-requests");
    if (current === view) renderRequests(users);
  } catch {
    // syns ändå nästa gång man byter sida
  }
}

// ---------- Aviseringar ----------

// "Pim", "Pim och Majvor" eller "Pim, Majvor och 6 till"
function names(users) {
  const [first, second, ...rest] = users.map((user) => user.name);
  if (!second) return first;
  return rest.length ? `${first}, ${second} och ${rest.length} till` : `${first} och ${second}`;
}

function noticeAction(notice) {
  switch (notice.kind) {
    case "reaction":
      return `reagerade ${notice.emojis.join("")} på ${notice.comment_id ? "din kommentar" : "ditt inlägg"}`;
    case "comment": return "kommenterade ditt inlägg";
    case "reply": return "svarade dig";
    case "addition": return "byggde vidare på ditt inlägg";
    case "group_request": return `vill gå med i ${notice.group.name}`;
    case "group_ok": return `släppte in dig i ${notice.group.name}`;
    case "group_invite": return `bjöd in dig till ${notice.group.name}`;
    case "group_joined": return `gick med i ${notice.group.name}`;
    default: return "sa ja till din vänförfrågan";
  }
}

function openNotice(notice) {
  closeDrawer();
  if (notice.kind === "friend") location.hash = profileUrl(notice.users[0]);
  else if (notice.group) location.hash = `#/g/${notice.group.id}`;
  else openPost(notice.post_id, notice.comment_id);
}

function noticeRow(notice) {
  const row = button(`notice${notice.unread ? " unread" : ""}`, "", () => openNotice(notice));
  const text = el("div");
  text.append(el("strong", "", names(notice.users)), ` ${noticeAction(notice)}`);
  if (notice.text) text.append(el("div", "muted small", `”${notice.text}”`));
  text.append(el("div", "muted small", timeAgo(notice.created_at)));
  row.append(avatar(notice.users[0]), text);
  return row;
}

// Listan under Aviseringar. Det som visas räknas som läst.
async function loadNotices() {
  const current = view;
  try {
    const notices = await api("notifications");
    if (current !== view || openPanel !== "notifications") return;
    $("#notice-list").replaceChildren(...notices.map(noticeRow));
    $("#no-notices").hidden = notices.length > 0;
    if (!notices.some((notice) => notice.unread)) return;
    await api("notifications/seen", { upto: notices[0].id });
    if (!me) return;
    unread = 0;
    updateBadges();
  } catch {
    // syns ändå nästa gång man öppnar
  }
}

function receiveNotices(live) {
  const known = new Set(requests.map((user) => user.username));
  const asking = live.requests.filter((user) => !known.has(user.username));
  if (asking.length || live.requests.length !== requests.length) renderRequests(live.requests);
  // Någon har lagt ut en ny händelse
  if (latestStory !== null && live.latest_story !== latestStory && !$("#viewer").open && address().page === "home") {
    loadStories();
  }
  if (!$("#viewer").open) latestStory = live.latest_story;

  unread = live.unread;
  setUnreadChats(live.chats.unread);

  const first = latestNotice === null; // det som hände innan man öppnade sidan plingar inte
  latestNotice = Math.max(latestNotice ?? 0, live.latest);
  latestMessage = Math.max(latestMessage, live.chats.latest);
  if (first) return;
  if (live.news.length && openPanel === "notifications") loadNotices();
  const happened = [
    ...live.chats.news.filter((message) => !chat.isOpenWith(message.user)).map((message) => ({
      user: message.user,
      text: `${message.user.name}: ${message.text || (message.image ? "📷 Bild" : "")}`,
      open: () => (location.hash = `#/m/${message.user.username}`),
    })),
    ...live.news.map((notice) => ({
      user: notice.users[0],
      text: `${names(notice.users)} ${noticeAction(notice)}`,
      open: () => openNotice(notice),
    })),
    ...asking.map((user) => ({
      user,
      text: `${user.name} vill bli din vän`,
      open: () => (location.hash = profileUrl(user)),
    })),
  ];
  if (!happened.length) return;
  const more = happened.length > 1 ? ` (och ${happened.length - 1} till)` : "";
  showToast(happened[0].user, happened[0].text + more, happened[0].open);
}

// En liten ruta i hörnet, bara en åt gången
let toastTimer;
function showToast(user, text, onClick) {
  const toast = $("#toast");
  toast.hidden = true;
  toast.replaceChildren(avatar(user), el("span", "", text));
  toast.onclick = () => {
    toast.hidden = true;
    onClick();
  };
  // Är en ruta öppen ovanpå sidan måste den här ligga i den för att synas
  ([...document.querySelectorAll("dialog[open]")].at(-1) ?? document.body).append(toast);
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (toast.hidden = true), 6000);
  ping();
}

// Webbläsaren tillåter ljud först när man klickat eller tryckt på något på sidan
let audio = null;
for (const event of ["pointerdown", "keydown"]) {
  document.addEventListener(event, () => {
    audio ??= new AudioContext();
    if (audio.state === "suspended") audio.resume();
  });
}
const soundOn = () => localStorage.getItem("vimmel-sound") !== "off";

function ping() {
  if (!soundOn() || audio?.state !== "running") return;
  [880, 1320].forEach((tone, i) => {
    const start = audio.currentTime + i * 0.12;
    const sound = audio.createOscillator();
    const volume = audio.createGain();
    sound.frequency.value = tone;
    volume.gain.setValueAtTime(0.08, start);
    volume.gain.exponentialRampToValueAtTime(0.0001, start + 0.35);
    sound.connect(volume).connect(audio.destination);
    sound.start(start);
    sound.stop(start + 0.35);
  });
}

const labelSound = () => ($("#sound-toggle").textContent = soundOn() ? "🔊 Ljud på" : "🔇 Ljud av");
$("#sound-toggle").addEventListener("click", () => {
  localStorage.setItem("vimmel-sound", soundOn() ? "off" : "on");
  labelSound();
  ping();
});
labelSound();

// Inlägget i en ruta ovanpå sidan, med kommentarerna framme
async function openPost(id, commentId) {
  const current = view;
  let post;
  try {
    post = await api(`posts/${id}`);
  } catch (e) {
    return alert(e.message);
  }
  if (current !== view) return;
  const card = postCard(post);
  $("#post-dialog-body").replaceChildren(card);
  if (!$("#post-dialog").open) $("#post-dialog").showModal();
  await card.showComments();
  const comment = commentId && card.querySelector(`.comment[data-comment="${commentId}"]`);
  if (!comment) return;
  comment.classList.add("fresh");
  comment.scrollIntoView({ block: "center" });
}
$("#post-dialog").addEventListener("close", () => $("#post-dialog-body").replaceChildren());
$("#post-dialog").addEventListener("click", (event) => {
  if (event.target.closest("a")) $("#post-dialog").close();
});

// ---------- Vänförslag ----------

function suggestionReason({ mutual, interests }) {
  const reasons = [];
  if (mutual) reasons.push(mutual === 1 ? "1 gemensam vän" : `${mutual} gemensamma vänner`);
  if (interests.length) reasons.push(`Gillar också ${interests.slice(0, 2).join(", ")}`);
  return reasons.join(" · ") || "Nytt ansikte";
}

function suggestionRow(user) {
  const row = el("div", "suggestion");
  const add = button("button secondary", "Lägg till", async () => {
    add.disabled = true;
    try {
      // Raden står kvar så att man ser att det gick
      const { friend_status } = await api(`friends/${user.username}`, {}, "POST");
      add.textContent = friend_status === "friends" ? "✓ Vänner" : "Skickad ✓";
      loadRequests();
      if (address().username === user.username) loadProfile(user.username);
    } catch (e) {
      add.disabled = false;
      alert(e.message);
    }
  });
  row.append(person(user, suggestionReason(user)), add);
  return row;
}

async function loadSuggestions() {
  const current = view;
  try {
    const users = await api("suggestions");
    if (current !== view) return;
    $("#suggestion-list").replaceChildren(...users.map(suggestionRow));
    $("#no-suggestions").hidden = users.length > 0;
  } catch {
    // syns ändå nästa gång man byter sida
  }
}

// ---------- Profil ----------

// Flikarna under profilen: egna inlägg eller gillade
function renderProfileTabs(data, likes) {
  $("#profile-tab-posts").href = profileUrl(data);
  $("#profile-tab-likes").href = `${profileUrl(data)}/gillade`;
  $("#profile-tab-posts").classList.toggle("active", !likes);
  $("#profile-tab-likes").classList.toggle("active", likes);
  $("#profile-tabs").hidden = !data.can_see_likes;
  $("#show-likes-row").hidden = !(data.is_me && likes);
  $("#show-likes").checked = data.show_likes;
  $("#likes-saved").textContent = "";
  $("#no-profile-posts").textContent = likes ? "Inga gillade inlägg än." : "Inga inlägg än.";
}

const loadProfilePosts = (username, more) =>
  fillList($("#profile-posts"), $("#more-profile-posts"), `author=${username}`, more);

async function loadProfile(username) {
  const current = view;
  if (profile?.username !== username) {
    $("#profile").hidden = true;
    $("#profile-posts").replaceChildren();
  }
  try {
    const data = await api(`users/${username}`);
    if (current !== view) return;
    renderProfile(data);
    const likes = address().likes && data.can_see_likes;
    renderProfileTabs(data, likes);
    if (likes) {
      const posts = await api(`users/${username}/likes`);
      if (current !== view) return;
      $("#profile-posts").replaceChildren(...posts.map(postCard));
      $("#more-profile-posts").hidden = true;
      updateEmptyTexts();
    } else {
      await loadProfilePosts(username);
      if (current !== view) return;
    }
    $("#profile").hidden = false;
  } catch (e) {
    if (current !== view) return;
    $("#profile").hidden = true;
    $("#profile-error").textContent = e.message;
    $("#profile-error").hidden = false;
  }
}

function renderProfile(data) {
  profile = data;
  $("#profile-cover").style.backgroundImage = data.cover ? `url("${data.cover}")` : "";
  $("#profile-avatar").replaceChildren(avatar(data, "huge"));
  $("#profile-name").textContent = data.name;
  $("#profile-username").textContent = `@${data.username}`;
  $("#profile-mood").textContent = data.mood;
  $("#profile-bio").textContent = data.bio;
  $("#profile-interests").replaceChildren(...data.interests.map((i) => el("span", "chip", i)));
  $("#edit-profile").hidden = !data.is_me;
  const write = el("a", "button secondary", "💬 Meddelande");
  write.href = `#/m/${data.username}`;
  $("#profile-friendship").replaceChildren(...friendButtons(data, data.friend_status), ...(data.is_me ? [] : [write]));
  $("#friends-title").textContent = `Vänner (${data.friends.length})`;
  $("#friend-list").replaceChildren(...data.friends.map((friend) => person(friend, `@${friend.username}`)));
  $("#no-friends").hidden = data.friends.length > 0;
}

$("#edit-profile").addEventListener("click", () => {
  const form = $("#profile-form");
  form.reset();
  form.querySelector(".error").textContent = "";
  for (const field of ["name", "mood", "bio"]) form.elements[field].value = profile[field];
  $("#interest-options").replaceChildren(...profile.interest_options.map((interest) => {
    const label = el("label", "chip");
    const box = el("input");
    box.type = "checkbox";
    box.name = "interests";
    box.value = interest;
    box.checked = profile.interests.includes(interest);
    label.append(box, interest);
    return label;
  }));
  $("#profile-dialog").showModal();
});

autoLoad($("#more-profile-posts"), () => loadProfilePosts(profile.username, true));

$("#show-likes").addEventListener("change", async (event) => {
  const box = event.target;
  $("#likes-saved").textContent = "";
  try {
    await api("settings/likes", { show: box.checked }, "PUT");
    profile.show_likes = box.checked;
    $("#likes-saved").textContent = "Sparat ✓";
  } catch (e) {
    box.checked = !box.checked;
    alert(e.message);
  }
});

onSubmit($("#profile-form"), async (data) => {
  setMe(await api("profile", data));
  $("#profile-dialog").close();
  route();
});

// ---------- Flikarna på vänsterkanten och sök ----------

const PANELS = { search: "Sök", notifications: "Aviseringar" };
let openPanel = null;
let searchTimer;
let searchNumber = 0;

function openDrawer(panel) {
  openPanel = panel;
  $("#drawer-title").textContent = PANELS[panel];
  $("#panel-search").hidden = panel !== "search";
  $("#panel-notifications").hidden = panel !== "notifications";
  $("#drawer").hidden = false;
  $("#dock").classList.add("open");
  if (panel === "search") $("#search-input").focus();
  if (panel === "notifications") {
    loadRequests();
    loadNotices();
  }
}

function closeDrawer() {
  openPanel = null;
  $("#drawer").hidden = true;
  $("#dock").classList.remove("open");
}

function clearSearch() {
  clearTimeout(searchTimer);
  searchNumber += 1;
  $("#search-input").value = "";
  $("#search-results").replaceChildren();
  $("#search-message").hidden = true;
}

async function search(number) {
  const query = $("#search-input").value.trim();
  let users = [];
  let message = "Ingen hittades.";
  try {
    if (query) users = await api("search?q=" + encodeURIComponent(query));
  } catch (e) {
    message = e.message;
  }
  if (number !== searchNumber) return; // man har hunnit skriva något nytt
  $("#search-results").replaceChildren(...users.map((user) => person(user, `@${user.username}`)));
  $("#search-message").textContent = message;
  $("#search-message").hidden = !query || users.length > 0;
}

$("#search-input").addEventListener("input", () => {
  clearTimeout(searchTimer);
  const number = ++searchNumber;
  searchTimer = setTimeout(() => search(number), 200);
});

$("#chat-tab").addEventListener("click", () => {
  $("#chat-tab").blur();
  closeDrawer();
  location.hash = "#/m";
});
for (const tab of document.querySelectorAll("#dock [data-panel]")) {
  tab.addEventListener("click", () => {
    tab.blur();
    if (openPanel === tab.dataset.panel) closeDrawer();
    else openDrawer(tab.dataset.panel);
  });
}
$("#drawer-close").addEventListener("click", closeDrawer);
$("#search-results").addEventListener("click", closeDrawer);
$("#request-list").addEventListener("click", (event) => {
  if (event.target.closest("a")) closeDrawer();
});
document.addEventListener("click", (event) => {
  if (!event.target.closest("#drawer, #dock")) closeDrawer();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeDrawer();
});

// ---------- Ljust och mörkt ----------

function showTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("#theme").textContent = theme === "dark" ? "☀️" : "🌙";
  $("#theme").title = theme === "dark" ? "Byt till ljust läge" : "Byt till mörkt läge";
  $("#theme").setAttribute("aria-label", $("#theme").title);
}

$("#theme").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("vimmel-theme", theme);
  showTheme(theme);
});
// Har man inte valt själv följer sidan med när datorn byter
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (event) => {
  if (!localStorage.getItem("vimmel-theme")) showTheme(event.matches ? "dark" : "light");
});
showTheme(document.documentElement.dataset.theme);

// ---------- Sidbyten och in-/utloggning ----------

// Adressen bestämmer vad som visas:
// #/ vänners flöde, #/upptack allas, #/u/namn en profil, #/u/namn/gillade gillade, #/m chattar, #/m/namn en chatt,
// #/grupper alla grupper, #/g/5 en grupp
function address() {
  const profileMatch = location.hash.match(/^#\/u\/([a-z0-9_.]+)(\/gillade)?$/);
  const chatMatch = location.hash.match(/^#\/m(?:\/([a-z0-9_.]+))?$/);
  const groupMatch = location.hash.match(/^#\/g\/(\d{1,15})$/);
  return {
    page: profileMatch ? "profile" : chatMatch ? "chat" : groupMatch ? "group"
      : location.hash === "#/grupper" ? "groups" : "home",
    group: groupMatch?.[1],
    username: profileMatch?.[1],
    likes: Boolean(profileMatch?.[2]),
    explore: location.hash === "#/upptack",
    chatWith: chatMatch?.[1] ?? null,
  };
}

// Hämtar om det som visas, utan att stänga rutor och flikar
function refresh() {
  const { page, username, chatWith, group } = address();
  if (page === "profile") {
    loadProfile(username);
  } else if (page === "chat") {
    chat.show(chatWith);
  } else if (page === "groups") {
    groups.showList();
  } else if (page === "group") {
    groups.show(group);
  } else {
    loadStories();
    loadPosts();
  }
}

function route() {
  if (!me) return;
  view += 1;
  closeDrawer();
  closeDialogs();
  const { page, explore } = address();
  $(".layout").hidden = page === "chat";
  $("#chat-page").hidden = page !== "chat";
  loadRequests();
  loadSuggestions();
  $("#more-profile-posts").hidden = true;
  $("#home").hidden = page !== "home";
  $("#groups").hidden = page !== "groups";
  $("#group").hidden = true; // visas när den är hämtad
  $("#group-error").hidden = true;
  $("#group-posts").replaceChildren();
  $("#group-members").open = false;
  if (page === "home") movePostForm("home");
  if (page === "group") movePostForm(`group ${address().group}`);
  $("#profile-error").hidden = true;
  if (page !== "profile") $("#profile").hidden = true;
  if (page === "home") {
    $("#tab-friends").classList.toggle("active", !explore);
    $("#tab-explore").classList.toggle("active", explore);
    $("#no-posts").textContent = explore
      ? "Inga inlägg än. Skriv det första!"
      : "Här visas inlägg från dig, dina vänner och dina grupper. Hitta folk under Upptäck.";
    $("#no-posts").hidden = true;
    $("#more-posts").hidden = true;
    $("#posts").replaceChildren();
  }
  refresh();
  window.scrollTo(0, 0);
}

function setMe(user) {
  me = user;
  $("#me-link").href = profileUrl(user);
  $("#me-avatar").replaceChildren(avatar(user));
  $("#me-name").textContent = user.name;
  labelPostForm();
}

function showApp(user) {
  setMe(user);
  $("#auth").hidden = true;
  $("#app").hidden = false;
  route();
  api("tempo").then(({ tempo }) => ($("#tempo").value = tempo), () => {});
  pollLive().catch(() => {}); // siffran på Aviseringar direkt
}

// Tömmer allt, så att nästa person inte ser något som blivit kvar
function showAuth() {
  me = null;
  view += 1;
  profile = null;
  storyGroups = [];
  closeDrawer();
  closeDialogs();
  clearSearch();
  unread = 0;
  unreadChats = 0;
  latestStory = null;
  latestNotice = null;
  latestMessage = 0;
  chat.clear();
  groups.clear();
  $("#toast").hidden = true;
  $("#notice-list").replaceChildren();
  renderRequests([]);
  document.querySelectorAll("#app form").forEach((form) => form.reset());
  for (const id of ["#stories", "#posts", "#profile-posts", "#friend-list", "#suggestion-list"]) {
    $(id).replaceChildren();
  }
  $("#no-suggestions").hidden = true;
  $("#no-posts").hidden = true;
  $("#more-posts").hidden = true;
  $("#more-profile-posts").hidden = true;
  $("#profile").hidden = true;
  $("#app").hidden = true;
  $("#auth").hidden = false;
}

function selectTab(register) {
  $("#login-form").hidden = register;
  $("#register-form").hidden = !register;
  $("#tab-login").classList.toggle("active", !register);
  $("#tab-register").classList.toggle("active", register);
}

for (const [id, path] of [["#login-form", "login"], ["#register-form", "register"]]) {
  onSubmit($(id), async (data) => {
    const user = await api(path, Object.fromEntries(data));
    $(id).reset();
    showApp(user);
  });
}

$("#tab-login").addEventListener("click", () => selectTab(false));
$("#tab-register").addEventListener("click", () => selectTab(true));
document.querySelectorAll("dialog .close").forEach((closer) =>
  closer.addEventListener("click", () => closer.closest("dialog").close()));
$("#home-link").addEventListener("click", () => {
  if (location.hash === "#/") route(); // redan hemma: hämta nytt
});
window.addEventListener("hashchange", route);

$("#logout").addEventListener("click", async () => {
  try {
    await api("logout", {});
  } catch (e) {
    alert(e.message);
    return;
  }
  history.replaceState(null, "", location.pathname);
  selectTab(false);
  showAuth();
});

// När alla skript är inlästa
document.addEventListener("DOMContentLoaded", () => api("me").then(showApp).catch(showAuth));
