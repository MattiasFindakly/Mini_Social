const $ = (selector) => document.querySelector(selector);

// Anropar servern. Skickar med data = POST, annars GET.
async function api(path, data) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  let response;
  try {
    response = await fetch("/api/" + path, options);
  } catch {
    throw new Error("Kunde inte nå servern");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : "Något gick fel");
  }
  return body;
}

// Text från användare sätts alltid med textContent, aldrig innerHTML
function showApp(user) {
  $("#me-name").textContent = user.name;
  $("#me-avatar").textContent = [...user.name][0].toUpperCase();
  $("#welcome").textContent = `Välkommen, ${user.name}!`;
  $("#auth").hidden = true;
  $("#app").hidden = false;
}

function showAuth() {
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

api("me").then(showApp).catch(showAuth);
