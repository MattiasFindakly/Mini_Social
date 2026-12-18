const $ = (selector) => document.querySelector(selector);

const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

// Anropar servern. Skickar med data = POST, annars GET.
// FormData används när en bild ska med, annars skickas JSON.
async function api(path, data) {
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

const initial = (name) => [...name][0].toUpperCase();

function timeAgo(iso) {
  const date = new Date(iso);
  const minutes = Math.floor((Date.now() - date) / 60000);
  if (minutes < 1) return "just nu";
  if (minutes < 60) return `${minutes} min sedan`;
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} tim sedan`;
  return date.toLocaleString("sv-SE", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function postCard(post) {
  const card = el("article", "card post");

  const head = el("header", "post-head");
  const who = el("div");
  who.append(
    el("strong", "", post.user.name),
    el("div", "muted small", `@${post.user.username} · ${timeAgo(post.created_at)}`),
  );
  head.append(el("span", "avatar", initial(post.user.name)), who);
  card.append(head);

  if (post.text) card.append(el("p", "post-text", post.text));
  if (post.image) {
    const image = el("img", "post-image");
    image.src = post.image;
    image.alt = "Bild i inlägget";
    card.append(image);
  }
  return card;
}

async function loadPosts() {
  try {
    const posts = await api("posts");
    $("#posts").replaceChildren(...posts.map(postCard));
    $("#no-posts").hidden = posts.length > 0;
  } catch (e) {
    $("#post-form .error").textContent = e.message;
  }
}

function removeImage() {
  $("#image-input").value = "";
  URL.revokeObjectURL($("#preview-image").src);
  $("#preview-image").removeAttribute("src");
  $("#preview").hidden = true;
}

function clearComposer() {
  $("#post-form").reset();
  $("#post-form .error").textContent = "";
  removeImage();
}

function showApp(user) {
  $("#me-name").textContent = user.name;
  $("#me-avatar").textContent = initial(user.name);
  $("#post-form textarea").placeholder = `Vad händer, ${user.name}?`;
  $("#auth").hidden = true;
  $("#app").hidden = false;
  loadPosts();
}

function showAuth() {
  clearComposer();
  $("#posts").replaceChildren();
  $("#no-posts").hidden = true;
  $("#app").hidden = true;
  $("#auth").hidden = false;
}

function selectTab(register) {
  $("#login-form").hidden = register;
  $("#register-form").hidden = !register;
  $("#tab-login").classList.toggle("active", !register);
  $("#tab-register").classList.toggle("active", register);
}

function handleForm(form, path) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const error = form.querySelector(".error");
    const button = form.querySelector("button");
    error.textContent = "";
    button.disabled = true;
    try {
      const user = await api(path, Object.fromEntries(new FormData(form)));
      form.reset();
      showApp(user);
    } catch (e) {
      error.textContent = e.message;
    } finally {
      button.disabled = false;
    }
  });
}

$("#tab-login").addEventListener("click", () => selectTab(false));
$("#tab-register").addEventListener("click", () => selectTab(true));
handleForm($("#login-form"), "login");
handleForm($("#register-form"), "register");

$("#logout").addEventListener("click", async () => {
  try {
    await api("logout", {});
  } catch (e) {
    alert(e.message);
    return;
  }
  selectTab(false);
  showAuth();
});

$("#pick-image").addEventListener("click", () => $("#image-input").click());
$("#remove-image").addEventListener("click", removeImage);

$("#image-input").addEventListener("change", () => {
  const file = $("#image-input").files[0];
  const error = $("#post-form .error");
  error.textContent = "";
  if (!file) return removeImage();
  if (file.size > MAX_IMAGE_BYTES) {
    error.textContent = "Bilden får vara högst 10 MB";
    return removeImage();
  }
  URL.revokeObjectURL($("#preview-image").src);
  $("#preview-image").src = URL.createObjectURL(file);
  $("#preview").hidden = false;
});

$("#post-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = $("#post-form .error");
  const button = $("#publish");
  error.textContent = "";
  button.disabled = true;
  try {
    const post = await api("posts", new FormData(event.target));
    clearComposer();
    $("#posts").prepend(postCard(post));
    $("#no-posts").hidden = true;
  } catch (e) {
    error.textContent = e.message;
  } finally {
    button.disabled = false;
  }
});

api("me").then(showApp).catch(showAuth);
