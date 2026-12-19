// Grupper: listan under fliken Grupper, och sidan för en grupp
const groups = (() => {
  const ICONS = "👥 🏛️ 🗳️ 🌚 🎤 ☕ 🥐 🍕 🍝 🎮 🎧 🎬 📚 💪 🚲 ⚽ 🐈 🐶 🪴 🌈 🌇 ✈️ 🏠 🛒 💻 📸 🤫 💔 🔥".split(" ");
  const form = $("#group-form");
  let all = [];        // grupperna i listan
  let current = null;  // gruppen som visas
  let editing = null;  // gruppen som ändras i rutan, null = en ny
  let inviteNext = null; // nystartad privat grupp: visa inbjudningarna direkt

  const members = (group) => (group.members === 1 ? "1 medlem" : `${group.members} medlemmar`);
  const KINDS = { open: "Öppen", ask: "Öppen, men man måste fråga", private: "🔒 Privat" };
  const facts = (group) => `${KINDS[group.kind]} · ${members(group)}`;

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
    if (group.invited_by) text.append(el("div", "small invited-by", `${group.invited_by} har bjudit in dig`));
    if (group.asking) row.append(el("span", "badge", group.asking));
    const done = (updated) => { // null = en privat grupp man tackat nej till
      all = all.flatMap((other) => (other.id !== group.id ? [other] : updated ? [{ ...other, ...updated }] : []));
      renderList();
      if (updated?.status === "member") location.hash = `#/g/${updated.id}`;
    };
    if (group.status !== "member") row.append(...joinButtons(group, done));
    return row;
  }

  // Gå med, fråga eller ångra. Är man inbjuden: ja eller nej.
  function joinButtons(group, done) {
    const buttons = [joinButton(group, done)];
    if (group.status === "invited") {
      buttons.push(button("button secondary small-button", "Nej tack", async () => {
        try {
          done(await api(`groups/${group.id}/join`, undefined, "DELETE"));
        } catch (e) {
          alert(e.message);
        }
      }));
    }
    return buttons;
  }

  function joinButton(group, done) {
    const asked = group.status === "asked";
    const label = asked ? "Förfrågan skickad" : group.kind === "ask" && group.status !== "invited" ? "Be om att gå med" : "Gå med";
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
    const sections = [
      ["💌 Du är inbjuden", found.filter((group) => group.status === "invited")],
      ["Dina grupper", mine],
      ["Hitta grupper", found.filter((group) => ["none", "asked"].includes(group.status))],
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
      if (current?.id === id) renderOrLeave(group);
    } catch (e) {
      alert(e.message);
    }
  }

  // Har man lämnat en privat grupp finns den inte längre för en
  const renderOrLeave = (group) => (group ? renderGroup(group) : (location.hash = "#/grupper"));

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
    if (group.status === "member") {
      buttons.push(button("button small-button", "💌 Bjud in vänner", openInvites));
    } else {
      buttons.push(...joinButtons(group, renderOrLeave));
    }
    $("#group-invited").textContent = group.invited_by ? `💌 ${group.invited_by} har bjudit in dig` : "";
    if (group.status === "member" && !group.is_owner) {
      buttons.push(button("button secondary small-button", "✓ Medlem. Lämna?", () => {
        const back = group.kind === "private" ? " Du kommer bara in igen om någon bjuder in dig." : "";
        if (confirm(`Lämna ${group.name}?${back}`)) act("join", undefined, "DELETE");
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
      if (now !== view) return;
      renderGroup(group);
      if (inviteNext === group.id) openInvites();
      inviteNext = null;
    } catch (e) {
      if (now === view) showError(e);
    }
  }

  function showError(e) {
    current = null;
    $("#group").hidden = true;
    $("#group-posts").replaceChildren();
    $("#group-error").textContent = e.message;
    $("#group-error").hidden = false;
  }

  // Nya medlemmar och förfrågningar dyker upp av sig själva. true = det går att fråga efter nya inlägg.
  async function poll() {
    if (!current) return false;
    const [now, before] = [view, changes];
    let group;
    try {
      group = await api(`groups/${current.id}`);
    } catch (e) {
      // Borttagen ur en privat grupp, eller så finns den inte längre
      if (now === view && e.message === "Gruppen finns inte") showError(e);
      return false;
    }
    if (now !== view || before !== changes || !current) return false;
    if (JSON.stringify(group) !== JSON.stringify(current)) renderGroup(group);
    return group.can_see;
  }

  // ---------- Bjuda in ----------

  function inviteRow(id, user) {
    const row = el("div", "member-row");
    const toggle = button("", "", async () => {
      toggle.disabled = true;
      try {
        ({ invited: user.invited } = await api(`groups/${id}/invites/${user.username}`,
          user.invited ? undefined : {}, user.invited ? "DELETE" : "POST"));
      } catch (e) {
        alert(e.message);
      }
      label();
      toggle.disabled = false;
    });
    const label = () => {
      toggle.className = `button small-button${user.invited ? " secondary" : ""}`;
      toggle.textContent = user.invited ? "✓ Inbjuden" : "Bjud in";
      toggle.title = user.invited ? "Klicka för att ångra" : "";
    };
    label();
    row.append(person(user, `@${user.username}`), toggle);
    return row;
  }

  async function openInvites() {
    const { id, name } = current;
    try {
      const friends = await api(`groups/${id}/friends`);
      if (current?.id !== id) return;
      $("#invite-title").textContent = `Bjud in till ${name}`;
      $("#invite-list").replaceChildren(...friends.map((user) => inviteRow(id, user)));
      $("#no-invites").hidden = friends.length > 0;
      $("#invite-dialog").showModal();
    } catch (e) {
      alert(e.message);
    }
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
      form.elements.kind.value = group.kind;
    }
    $("#group-dialog").showModal();
    form.elements.name.focus();
  }
  $("#new-group").addEventListener("click", () => openForm(null));

  onSubmit(form, async () => {
    const { name, description, icon, kind } = form.elements;
    const data = {
      name: name.value,
      description: description.value,
      icon: icon.value || "👥",
      kind: kind.value,
    };
    const group = editing ? await api(`groups/${editing.id}`, data, "PUT") : await api("groups", data);
    $("#group-dialog").close();
    if (editing) renderGroup(group);
    else {
      inviteNext = group.kind === "private" ? group.id : null; // en privat grupp är tom tills man bjudit in någon
      location.hash = `#/g/${group.id}`;
    }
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
