// Grupper: listan under fliken Grupper, och sidan för en grupp
const groups = (() => {
  const ICONS = "👥 🏛️ 🗳️ 🎤 ☕ 🥐 🍕 🍝 🎮 🎧 🎬 📚 💪 🚲 ⚽ 🐈 🐶 🪴 🌈 🌇 ✈️ 🏠 🛒 💻 📸 🤫 💔 🔥".split(" ");
  const form = $("#group-form");
  let all = [];        // grupperna i listan
  let current = null;  // gruppen som visas
  let editing = null;  // gruppen som ändras i rutan, null = en ny

  const members = (group) => (group.members === 1 ? "1 medlem" : `${group.members} medlemmar`);
  const facts = (group) =>
    [group.private ? "🔒 Privat" : "Öppen", group.political ? "🏛️ Politik" : "", members(group)].filter(Boolean).join(" · ");

  // ---------- Listan ----------

  function groupRow(group) {
    const row = el("div", "group-row");
    const link = el("a", "group-link");
    link.href = `#/g/${group.id}`;
    const text = el("div", "group-row-text");
    text.append(el("strong", "", group.name), el("div", "muted small", facts(group)),
      el("div", "small group-description", group.description));
    link.append(el("span", "group-icon", group.icon), text);
    row.append(link);
    if (group.asking) row.append(el("span", "badge", group.asking));
    if (group.status !== "member") row.append(joinButton(group, (updated) => {
      all = all.map((other) => (other.id === updated.id ? { ...other, ...updated } : other));
      renderList();
      if (updated.status === "member") location.hash = `#/g/${updated.id}`;
    }));
    return row;
  }

  function joinButton(group, done) {
    const asked = group.status === "asked";
    const label = asked ? "Förfrågan skickad" : group.private ? "Be om att gå med" : "Gå med";
    const join = button(`button${asked ? " secondary" : ""} small-button`, label, async () => {
      join.disabled = true;
      try {
        done(await api(`groups/${group.id}/join`, asked ? undefined : {}, asked ? "DELETE" : "POST"));
      } catch (e) {
        alert(e.message);
        join.disabled = false;
      }
    });
    if (asked) join.title = "Klicka för att ångra";
    return join;
  }

  function renderList() {
    const words = $("#group-search").value.trim().toLowerCase();
    const found = all.filter((group) => `${group.name} ${group.description}`.toLowerCase().includes(words));
    const mine = found.filter((group) => group.status === "member");
    const other = found.filter((group) => group.status !== "member");
    const sections = [
      ["Dina grupper", mine],
      ["🏛️ Politik", other.filter((group) => group.political)],
      ["Allt möjligt", other.filter((group) => !group.political)],
    ];
    $("#group-list").replaceChildren(...sections.filter(([, some]) => some.length).map(([title, some]) => {
      const section = el("section", "card group-section");
      section.append(el("h3", "", title), ...some.map(groupRow));
      return section;
    }));
    $("#no-groups").hidden = found.length > 0;
    $("#no-groups").textContent = words ? "Ingen grupp heter så." : "Inga grupper än. Starta den första!";
  }

  async function showList() {
    const now = view;
    try {
      const fresh = await api("groups");
      if (now !== view) return;
      all = fresh;
      renderList();
    } catch (e) {
      $("#no-groups").textContent = e.message;
      $("#no-groups").hidden = false;
    }
  }
  $("#group-search").addEventListener("input", renderList);

  // ---------- En grupp ----------

  async function act(path, data, method) {
    const id = current.id;
    try {
      const group = await api(`groups/${id}/${path}`, data, method);
      if (current?.id === id) renderGroup(group);
    } catch (e) {
      alert(e.message);
    }
  }

  function memberRow(group, user) {
    const row = el("div", "member-row");
    row.append(person(user, user.id === group.owner.id ? "Startade gruppen" : `@${user.username}`));
    if (group.is_owner && user.id !== me.id) {
      row.append(button("link", "Ta bort", () => {
        if (confirm(`Ta bort ${user.name} ur gruppen?`)) act(`members/${user.username}`, undefined, "DELETE");
      }));
    }
    return row;
  }

  function requestRow(user) {
    const row = el("div", "member-row");
    row.append(person(user, "vill gå med"),
      button("button small-button", "Släpp in", () => act(`members/${user.username}`, {}, "POST")),
      button("button secondary small-button", "Nej", () => act(`members/${user.username}`, undefined, "DELETE")));
    return row;
  }

  function renderGroup(group) {
    const couldSee = current?.id === group.id && current.can_see;
    current = group;
    $("#group-icon").textContent = group.icon;
    $("#group-name").textContent = group.name;
    $("#group-facts").textContent = facts(group);
    $("#group-description").textContent = group.description;

    const buttons = [];
    if (group.status !== "member") buttons.push(joinButton(group, renderGroup));
    else if (!group.is_owner) {
      buttons.push(button("button secondary small-button", "✓ Medlem. Lämna?", () => {
        if (confirm(`Lämna ${group.name}?`)) act("join", undefined, "DELETE");
      }));
    }
    if (group.is_owner) {
      buttons.push(button("button secondary small-button", "✏️ Ändra gruppen", () => openForm(group)),
        button("button secondary small-button", "🗑 Ta bort gruppen", async () => {
          if (await confirmDelete("Ta bort gruppen? Alla inlägg i den försvinner också.", `groups/${group.id}`)) {
            location.hash = "#/grupper";
          }
        }));
    }
    $("#group-buttons").replaceChildren(...buttons);

    $("#group-requests").replaceChildren(...group.requests.map(requestRow));
    $("#group-requests").hidden = !group.requests.length;
    $("#group-members").hidden = !group.can_see;
    $("#group-members summary").textContent = `Visa ${members(group)}`;
    $("#group-people").replaceChildren(...group.people.map((user) => memberRow(group, user)));
    $("#group-locked").hidden = group.can_see;
    $("#group-form-slot").hidden = group.status !== "member";
    $("#group").hidden = false;

    if (group.can_see && !couldSee) loadPosts(false).catch(() => {});
    if (!group.can_see) {
      $("#group-posts").replaceChildren();
      $("#no-group-posts").hidden = true;
      $("#more-group-posts").hidden = true;
    }
  }

  const loadPosts = (more) =>
    fillList($("#group-posts"), $("#more-group-posts"), `group=${current.id}`, more);

  async function show(id) {
    const now = view;
    current = null;
    try {
      const group = await api(`groups/${id}`);
      if (now === view) renderGroup(group);
    } catch (e) {
      if (now !== view) return;
      $("#group").hidden = true;
      $("#group-error").textContent = e.message;
      $("#group-error").hidden = false;
    }
  }

  // Nya medlemmar och förfrågningar dyker upp av sig själva. true = det går att fråga efter nya inlägg.
  async function poll() {
    if (!current) return false;
    const [now, before] = [view, changes];
    const group = await api(`groups/${current.id}`);
    if (now !== view || before !== changes || !current) return false;
    if (JSON.stringify(group) !== JSON.stringify(current)) renderGroup(group);
    return group.can_see;
  }

  // ---------- Starta eller ändra ----------

  form.elements.icon.replaceChildren(...ICONS.map((icon) => {
    const option = el("option", "", icon);
    option.value = icon;
    return option;
  }));

  function openForm(group) {
    editing = group;
    form.reset();
    form.querySelector(".error").textContent = "";
    $("#group-form-title").textContent = group ? "Ändra gruppen" : "Starta en grupp";
    $("#group-save").textContent = group ? "Spara" : "Starta";
    if (group) {
      form.elements.name.value = group.name;
      form.elements.description.value = group.description;
      form.elements.icon.value = group.icon;
      form.elements.private.value = group.private ? "1" : "";
      form.elements.political.checked = group.political;
    }
    $("#group-dialog").showModal();
    form.elements.name.focus();
  }
  $("#new-group").addEventListener("click", () => openForm(null));

  onSubmit(form, async () => {
    const { name, description, icon, political } = form.elements;
    const data = {
      name: name.value,
      description: description.value,
      icon: icon.value || "👥",
      private: form.elements.private.value === "1",
      political: political.checked,
    };
    const group = editing ? await api(`groups/${editing.id}`, data, "PUT") : await api("groups", data);
    $("#group-dialog").close();
    if (editing) renderGroup(group);
    else location.hash = `#/g/${group.id}`;
  });

  function clear() {
    all = [];
    current = null;
    $("#group-search").value = "";
    for (const id of ["#group-list", "#group-posts", "#group-people", "#group-requests"]) $(id).replaceChildren();
  }

  return { showList, show, poll, loadPosts, clear, get current() { return current; } };
})();

autoLoad($("#more-group-posts"), () => (groups.current?.can_see ? groups.loadPosts(true) : null));
