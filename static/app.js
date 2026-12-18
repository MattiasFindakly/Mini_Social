const $ = (selector) => document.querySelector(selector);

const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const STORY_MS = 5000;
const REACTIONS = ["❤️", "😂", "😮", "😢", "🔥"]; // samma som i main.py

let me = null;        // inloggad användare
let view = 0;         // höjs vid varje sidbyte, så att sena svar kan ignoreras
let profile = null;   // profilen som visas
let storyGroups = []; // händelser, samlade per person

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
  let response;
  try {
    response = await fetch("/api/" + path, options);
  } catch {
    throw new Error("Kunde inte nå servern");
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

// Profilbilden, eller första bokstaven om ingen bild finns
function avatar(user, size = "") {
  if (!user.avatar) return el("span", `avatar ${size}`, [...user.name][0].toUpperCase());
  const image = el("img", `avatar ${size}`);
  image.src = user.avatar;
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

// ---------- Reaktioner och kommentarer ----------

// På inlägg syns alla emojis. På kommentarer (compact) bara de som använts, tills man trycker Reagera.
function reactionBar(url, reactions, compact) {
  const bar = el("div", "reactions");
  let open = false;

  function draw() {
    const shown = compact && !open ? REACTIONS.filter((e) => reactions.counts[e]) : REACTIONS;
    const buttons = shown.map((emoji) => {
      const count = reactions.counts[emoji];
      const chip = button("reaction", count ? `${emoji} ${count}` : emoji, () => choose(emoji));
      chip.setAttribute("aria-pressed", reactions.mine === emoji);
      chip.classList.toggle("mine", reactions.mine === emoji);
      return chip;
    });
    if (compact) {
      buttons.push(button("link", open ? "Stäng" : "Reagera", () => {
        open = !open;
        draw();
      }));
    }
    bar.replaceChildren(...buttons);
  }

  // Samma emoji en gång till tar bort reaktionen
  async function choose(emoji) {
    try {
      reactions = await api(url, { emoji: reactions.mine === emoji ? null : emoji });
    } catch (e) {
      return alert(e.message);
    }
    open = false;
    draw();
  }

  draw();
  return bar;
}

function commentForm(post, parent, placeholder, onSent) {
  const form = $("#comment-template").content.firstElementChild.cloneNode(true);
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

function commentItem(comment, reply) {
  const item = el("div", "comment");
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
    el("span", "muted small", timeAgo(comment.created_at)),
    button("link", "Svara", () => reply(comment)),
    reactionBar(`comments/${comment.id}/reaction`, comment.reactions, true),
  );
  body.append(meta);
  item.append(picture, body);
  return item;
}

// En kommentar med sina svar
function commentThread(post, comment, added) {
  const thread = el("div", "thread");
  const replies = el("div", "replies");
  let form = null;

  function reply(to) {
    if (!form) {
      form = commentForm(post, comment, "", (answer) => {
        replies.append(commentItem(answer, reply));
        form.remove();
        form = null;
        added();
      });
      thread.append(form);
    }
    const input = form.elements.text;
    input.placeholder = `Svara ${to.user.name}…`;
    // Svar på ett svar börjar med @namn, så man ser vem det gäller
    if (/^(@\S+ )?$/.test(input.value)) {
      input.value = to !== comment && to.user.id !== me.id ? `@${to.user.username} ` : "";
    }
    input.focus();
  }

  replies.append(...(comment.replies ?? []).map((r) => commentItem(r, reply)));
  thread.append(commentItem(comment, reply), replies);
  return thread;
}

// Knappen som visar kommentarerna. De hämtas första gången man trycker.
function commentToggle(post, section) {
  let count = post.comment_count;
  let loaded = false;
  const toggle = button("link comment-toggle", "", open);

  function label() {
    toggle.textContent = count ? `💬 ${count} ${count === 1 ? "kommentar" : "kommentarer"}` : "💬 Kommentera";
  }

  function added() {
    count += 1;
    label();
  }

  async function open() {
    if (loaded) {
      section.hidden = !section.hidden;
      return;
    }
    loaded = true;
    try {
      const comments = await api(`posts/${post.id}/comments`);
      count = comments.reduce((sum, c) => sum + 1 + c.replies.length, 0);
      label();
      const list = el("div", "threads");
      list.append(...comments.map((c) => commentThread(post, c, added)));
      const form = commentForm(post, null, "Skriv en kommentar", (comment) => {
        list.append(commentThread(post, comment, added));
        added();
      });
      section.replaceChildren(list, form);
      section.hidden = false;
      form.elements.text.focus();
    } catch (e) {
      loaded = false;
      alert(e.message);
    }
  }

  label();
  return toggle;
}

// ---------- Inlägg ----------

function postCard(post) {
  const card = el("article", "card post");
  card.append(person(post.user, `@${post.user.username} · ${timeAgo(post.created_at)}`));
  if (post.text) card.append(el("p", "post-text", post.text));
  if (post.image) {
    const image = el("img", "post-image");
    image.src = post.image;
    image.alt = "Bild i inlägget";
    card.append(image);
  }
  const actions = el("div", "post-actions");
  const comments = el("div", "comments");
  comments.hidden = true;
  actions.append(reactionBar(`posts/${post.id}/reaction`, post.reactions), commentToggle(post, comments));
  card.append(actions, comments);
  return card;
}

async function loadPosts() {
  const current = view;
  try {
    const posts = await api("posts");
    if (current !== view) return;
    $("#posts").replaceChildren(...posts.map(postCard));
    $("#no-posts").hidden = posts.length > 0;
  } catch (e) {
    $("#post-form .error").textContent = e.message;
  }
}

setupImagePicker($("#post-form"));
onSubmit($("#post-form"), async (data) => {
  const post = await api("posts", data);
  $("#post-form").reset();
  $("#posts").prepend(postCard(post));
  $("#no-posts").hidden = true;
});

// ---------- Händelser ----------

let viewing = [0, 0]; // [person, händelse] som visas
let viewerTimer;

async function loadStories() {
  const current = view;
  try {
    const groups = await api("stories");
    if (current !== view) return;
    storyGroups = groups;
    renderStories();
  } catch (e) {
    $("#post-form .error").textContent = e.message;
  }
}

function storyCircle(user, label, onClick) {
  const circle = button("story", undefined, onClick);
  const ring = el("span", "ring");
  ring.append(avatar(user, "big"));
  circle.append(ring, el("span", "story-name", label));
  return circle;
}

function renderStories() {
  const mine = storyGroups.findIndex((group) => group.user.id === me.id);
  const own = el("div", "story-own");
  const circle = storyCircle(me, "Din händelse", () => (mine < 0 ? openStoryDialog() : openViewer(mine)));
  if (mine < 0) circle.classList.add("none");
  const add = button("add-story", "+", openStoryDialog);
  add.setAttribute("aria-label", "Ny händelse");
  own.append(circle, add);

  const others = storyGroups.flatMap((group, index) =>
    index === mine ? [] : [storyCircle(group.user, group.user.name, () => openViewer(index))]);
  $("#stories").replaceChildren(own, ...others);
}

function openStoryDialog() {
  $("#story-form").reset();
  $("#story-dialog").showModal();
}

function openViewer(index) {
  showStory(index, 0);
  $("#viewer").showModal();
}

function showStory(g, s) {
  clearTimeout(viewerTimer);
  // I ändarna hoppar vi till föregående eller nästa person
  if (s < 0 && g > 0) {
    g -= 1;
    s = storyGroups[g].stories.length - 1;
  } else if (s < 0) {
    s = 0;
  } else if (s >= storyGroups[g].stories.length) {
    g += 1;
    s = 0;
  }
  if (g >= storyGroups.length) return $("#viewer").close();
  viewing = [g, s];

  const { user, stories } = storyGroups[g];
  const story = stories[s];
  $("#viewer-progress").replaceChildren(
    ...stories.map((_, i) => el("span", i < s ? "done" : i === s ? "now" : "")));
  $("#viewer-who").replaceChildren(person(user, timeAgo(story.created_at)));
  $("#viewer-delete").hidden = user.id !== me.id;
  $("#viewer-body").className = "viewer-body" + (story.image ? "" : ` text-only color-${story.id % 4}`);
  $("#viewer-image").hidden = !story.image;
  if (story.image) $("#viewer-image").src = story.image;
  $("#viewer-text").textContent = story.text;
  viewerTimer = setTimeout(() => showStory(g, s + 1), STORY_MS);
}

$("#viewer").addEventListener("close", () => clearTimeout(viewerTimer));
$("#viewer").addEventListener("keydown", (event) => {
  if (event.key === "ArrowLeft") showStory(viewing[0], viewing[1] - 1);
  if (event.key === "ArrowRight") showStory(viewing[0], viewing[1] + 1);
});
$("#viewer-prev").addEventListener("click", () => showStory(viewing[0], viewing[1] - 1));
$("#viewer-next").addEventListener("click", () => showStory(viewing[0], viewing[1] + 1));
$("#viewer-who").addEventListener("click", () => $("#viewer").close());

$("#viewer-delete").addEventListener("click", async () => {
  const [g, s] = viewing;
  const story = storyGroups[g].stories[s];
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

setupImagePicker($("#story-form"));
onSubmit($("#story-form"), async (data) => {
  await api("stories", data);
  $("#story-form").reset();
  $("#story-dialog").close();
  await loadStories();
});

// ---------- Profil ----------

async function loadProfile(username) {
  const current = view;
  if (profile?.username !== username) $("#profile").hidden = true;
  try {
    const [data, posts] = await Promise.all([api(`users/${username}`), api(`posts?author=${username}`)]);
    if (current !== view) return;
    renderProfile(data);
    $("#profile-posts").replaceChildren(...posts.map(postCard));
    $("#no-profile-posts").hidden = posts.length > 0;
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

onSubmit($("#profile-form"), async (data) => {
  setMe(await api("profile", data));
  $("#profile-dialog").close();
  route();
});

// ---------- Flikarna på vänsterkanten och sök ----------

const PANELS = { search: "Sök", messages: "Meddelanden", notifications: "Aviseringar" };
let openPanel = null;
let searchTimer;
let searchNumber = 0;

function openDrawer(panel) {
  openPanel = panel;
  $("#drawer-title").textContent = PANELS[panel];
  $("#panel-search").hidden = panel !== "search";
  $("#panel-soon").hidden = panel === "search";
  $("#panel-soon").textContent = `${PANELS[panel]} kommer i ett senare steg.`;
  $("#drawer").hidden = false;
  $("#dock").classList.add("open");
  if (panel === "search") $("#search-input").focus();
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

for (const tab of document.querySelectorAll("#dock button")) {
  tab.addEventListener("click", () => {
    tab.blur();
    if (openPanel === tab.dataset.panel) closeDrawer();
    else openDrawer(tab.dataset.panel);
  });
}
$("#drawer-close").addEventListener("click", closeDrawer);
$("#search-results").addEventListener("click", closeDrawer);
document.addEventListener("click", (event) => {
  if (!event.target.closest("#drawer, #dock")) closeDrawer();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeDrawer();
});

// ---------- Sidbyten och in-/utloggning ----------

// Adressen bestämmer vad som visas: #/u/namn är en profil, allt annat startsidan
function route() {
  if (!me) return;
  view += 1;
  closeDrawer();
  closeDialogs();
  const username = location.hash.match(/^#\/u\/([a-z0-9_.]+)$/)?.[1];
  $("#home").hidden = Boolean(username);
  $("#profile-error").hidden = true;
  if (username) {
    loadProfile(username);
  } else {
    $("#profile").hidden = true;
    loadStories();
    loadPosts();
  }
  window.scrollTo(0, 0);
}

function setMe(user) {
  me = user;
  $("#me-link").href = profileUrl(user);
  $("#me-avatar").replaceChildren(avatar(user));
  $("#me-name").textContent = user.name;
  $("#post-form textarea").placeholder = `Vad händer, ${user.name}?`;
}

function showApp(user) {
  setMe(user);
  $("#auth").hidden = true;
  $("#app").hidden = false;
  route();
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
  document.querySelectorAll("#app form").forEach((form) => form.reset());
  for (const id of ["#stories", "#posts", "#profile-posts"]) $(id).replaceChildren();
  $("#no-posts").hidden = true;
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

api("me").then(showApp).catch(showAuth);
