// Händelseredigeraren. Allt ritas på en duk (720×1280) som sparas som en bild.
const storyEditor = (() => {
  const W = 720;
  const H = 1280;
  const HANDLE = 22; // storlekshandtagets radie på duken
  const EMOJIS = "😀 😂 🥰 😎 😭 😡 🤔 😴 🥳 😱 🙄 👍 👏 🙌 💪 👀 ❤️ 💔 🔥 ✨ 🎉 🎂 ☕ 🍕 🌧️ ☀️ ❄️ 🌸 🐶 🐱 ⚽ 🎵".split(" ");
  const COLORS = ["#ffffff", "#000000", "#7c4dff", "#ff5c8a", "#ffd54a", "#3ddc97", "#29b6f6", "#ff7043"];

  const dialog = $("#story-dialog");
  const form = $("#story-form");
  const canvas = $("#story-canvas");
  const ctx = canvas.getContext("2d");
  const textInput = $("#story-text");
  const error = form.querySelector(".error");

  let items = [];    // texter och emojis, den sista ligger överst
  let photo = null;  // bilden, alltid under texter och emojis
  let background = "#7c4dff";
  let selected = null;
  let drag = null;

  const clamp = (value, min, max) => Math.min(Math.max(value, min), max);
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

  // ---------- Mått ----------

  const font = (item) => (item.kind === "emoji"
    ? `${item.size}px "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif`
    : `700 ${item.size}px "Segoe UI", system-ui, sans-serif`);

  // Textens rader, radbrutna så att de ryms på bredden
  function rows(item) {
    ctx.font = font(item);
    return (item.text || "Skriv här").split("\n").flatMap((paragraph) => {
      const lines = [""];
      for (const word of paragraph.split(" ")) {
        const last = lines[lines.length - 1];
        const next = last ? `${last} ${word}` : word;
        if (last && ctx.measureText(next).width > W * 0.9) lines.push(word);
        else lines[lines.length - 1] = next;
      }
      return lines;
    });
  }

  // Rutan runt en text, emoji eller bild
  function box(item) {
    let width;
    let height;
    if (item.kind === "photo") {
      width = item.img.naturalWidth * item.scale;
      height = item.img.naturalHeight * item.scale;
    } else {
      const lines = rows(item);
      width = Math.max(item.size, ...lines.map((line) => ctx.measureText(line).width));
      height = lines.length * item.size * 1.25;
    }
    return { left: item.x - width / 2, top: item.y - height / 2, width, height };
  }

  // Handtaget sitter nere till höger, men aldrig utanför duken
  const handleOf = (b) => ({
    x: clamp(b.left + b.width, HANDLE, W - HANDLE),
    y: clamp(b.top + b.height, HANDLE, H - HANDLE),
  });
  const onHandle = (point) => selected && distance(point, handleOf(box(selected))) <= HANDLE * 1.6;

  // Det översta som ligger under musen
  function hit(point) {
    const inside = (item) => {
      const b = box(item);
      return point.x >= b.left && point.x <= b.left + b.width
        && point.y >= b.top && point.y <= b.top + b.height;
    };
    return items.findLast(inside) || (photo && inside(photo) ? photo : null);
  }

  // ---------- Rita ----------

  function draw() {
    ctx.fillStyle = background;
    ctx.fillRect(0, 0, W, H);
    if (photo) {
      const b = box(photo);
      ctx.drawImage(photo.img, b.left, b.top, b.width, b.height);
    }
    for (const item of items) {
      const lines = rows(item);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = item.color || "#ffffff";
      ctx.globalAlpha = item.text ? 1 : 0.5; // blek hjälptext tills man skrivit något
      lines.forEach((line, i) =>
        ctx.fillText(line, item.x, item.y + (i - (lines.length - 1) / 2) * item.size * 1.25));
      ctx.globalAlpha = 1;
    }
    if (selected) drawSelection();
  }

  function drawSelection() {
    const b = box(selected);
    const x = Math.max(b.left, 3);
    const y = Math.max(b.top, 3);
    const width = Math.min(b.left + b.width, W - 3) - x;
    const height = Math.min(b.top + b.height, H - 3) - y;
    ctx.save();
    ctx.lineWidth = 6;
    ctx.strokeStyle = "rgb(0 0 0 / 45%)";
    ctx.strokeRect(x, y, width, height);
    ctx.setLineDash([16, 12]);
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#ffffff";
    ctx.strokeRect(x, y, width, height);
    ctx.setLineDash([]);
    const handle = handleOf(b);
    ctx.beginPath();
    ctx.arc(handle.x, handle.y, HANDLE, 0, 2 * Math.PI);
    ctx.fillStyle = "#ffffff";
    ctx.fill();
    ctx.lineWidth = 8;
    ctx.strokeStyle = "#7c4dff";
    ctx.stroke();
    ctx.restore();
  }

  // ---------- Ändra ----------

  function select(item) {
    // En text man lämnar tom försvinner
    if (selected && selected !== item && selected.kind === "text" && !selected.text.trim()) {
      items = items.filter((other) => other !== selected);
    }
    selected = item;
    $("#story-selected").hidden = !item;
    textInput.hidden = $("#story-color-row").hidden = item?.kind !== "text";
    $("#story-fill-row").hidden = item?.kind !== "photo";
    if (item?.kind === "text") {
      textInput.value = item.text;
      showTextColor(item.color);
    }
    if (item?.kind === "photo") $("#story-fill").checked = item.fill;
    draw();
  }

  function add(item) {
    error.textContent = "";
    item.x = W / 2;
    item.y = 440 + (items.length % 6) * 90; // så att nya inte hamnar precis på varandra
    items.push(item);
    select(item);
  }

  function removeSelected() {
    if (!selected) return;
    if (selected === photo) photo = null;
    else items = items.filter((item) => item !== selected);
    selected = null;
    select(null);
  }

  // Som hela bakgrunden måste bilden alltid täcka duken
  function keepCovering() {
    const { naturalWidth, naturalHeight } = photo.img;
    photo.scale = Math.max(photo.scale, W / naturalWidth, H / naturalHeight);
    const halfWidth = (naturalWidth * photo.scale) / 2;
    const halfHeight = (naturalHeight * photo.scale) / 2;
    photo.x = clamp(photo.x, W - halfWidth, halfWidth);
    photo.y = clamp(photo.y, H - halfHeight, halfHeight);
  }

  function resize(item, value) {
    if (item.kind === "photo") {
      item.scale = clamp(value, 80 / item.img.naturalWidth, 4000 / item.img.naturalWidth);
    } else {
      item.size = clamp(value, 24, 500);
    }
  }

  // Färgrutor plus en valfri egen färg. Ger tillbaka en funktion som markerar vald färg.
  function swatches(container, label, onPick) {
    const custom = el("input");
    custom.type = "color";
    custom.setAttribute("aria-label", `Egen ${label.toLowerCase()}`);
    const buttons = COLORS.map((color) => {
      const swatch = button("swatch", undefined, () => pick(color));
      swatch.style.background = color;
      swatch.dataset.color = color;
      swatch.setAttribute("aria-label", `${label} ${color}`);
      return swatch;
    });
    function show(color) {
      buttons.forEach((swatch) => swatch.classList.toggle("active", swatch.dataset.color === color));
      custom.value = color;
    }
    function pick(color) {
      onPick(color);
      show(color);
      draw();
    }
    custom.addEventListener("input", () => pick(custom.value));
    container.replaceChildren(...buttons, custom);
    return show;
  }

  const showTextColor = swatches($("#story-text-colors"), "Textfärg", (color) => {
    if (selected?.kind === "text") selected.color = color;
  });
  const showBackground = swatches($("#story-backgrounds"), "Bakgrundsfärg", (color) => {
    background = color;
  });

  // ---------- Musen ----------

  function pointAt(event) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) * W) / rect.width,
      y: ((event.clientY - rect.top) * H) / rect.height,
    };
  }

  canvas.addEventListener("pointerdown", (event) => {
    const point = pointAt(event);
    if (onHandle(point)) {
      drag = {
        resize: true,
        from: Math.max(distance(point, selected), 1),
        start: selected.kind === "photo" ? selected.scale : selected.size,
      };
    } else {
      select(hit(point));
      drag = selected && { dx: selected.x - point.x, dy: selected.y - point.y };
    }
    canvas.setPointerCapture(event.pointerId);
  });

  canvas.addEventListener("pointermove", (event) => {
    const point = pointAt(event);
    if (!drag || !selected) {
      canvas.style.cursor = onHandle(point) ? "nwse-resize" : hit(point) ? "move" : "default";
      return;
    }
    if (drag.resize) {
      resize(selected, (drag.start * distance(point, selected)) / drag.from);
    } else {
      selected.x = clamp(point.x + drag.dx, 0, W);
      selected.y = clamp(point.y + drag.dy, 0, H);
    }
    if (selected === photo && photo.fill) keepCovering();
    draw();
  });

  for (const type of ["pointerup", "pointercancel"]) {
    canvas.addEventListener(type, () => (drag = null));
  }

  // ---------- Knapparna ----------

  $("#story-add-text").addEventListener("click", () => {
    add({ kind: "text", text: "", color: "#ffffff", size: 72 });
    textInput.focus();
  });

  $("#story-emojis").replaceChildren(...EMOJIS.map((emoji) =>
    button("", emoji, () => add({ kind: "emoji", text: emoji, size: 140 }))));

  textInput.addEventListener("input", () => {
    selected.text = textInput.value;
    draw();
  });

  $("#story-add-image").addEventListener("click", () => $("#story-file").click());
  $("#story-file").addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = ""; // så att samma bild kan väljas igen
    if (!file) return;
    error.textContent = "";
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      URL.revokeObjectURL(url);
      const scale = Math.min(W / img.naturalWidth, H / img.naturalHeight); // hela bilden syns
      photo = { kind: "photo", img, scale, x: W / 2, y: H / 2, fill: false };
      select(photo);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      error.textContent = "Det gick inte att läsa bilden";
    };
    img.src = url;
  });

  $("#story-fill").addEventListener("change", (event) => {
    const { naturalWidth, naturalHeight } = photo.img;
    const fit = event.target.checked ? Math.max : Math.min;
    photo.fill = event.target.checked;
    photo.scale = fit(W / naturalWidth, H / naturalHeight);
    photo.x = W / 2;
    photo.y = H / 2;
    draw();
  });

  $("#story-remove").addEventListener("click", removeSelected);
  canvas.addEventListener("keydown", (event) => {
    if (event.key === "Delete") removeSelected();
  });

  onSubmit(form, async () => {
    select(null); // markeringen ska inte med på bilden
    if (!items.length && !photo) throw new Error("Lägg till text, en emoji eller en bild");
    const picture = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    const data = new FormData();
    data.append("image", picture, "handelse.jpg");
    await api("stories", data);
    dialog.close();
    await loadStories();
  });

  function open() {
    items = [];
    photo = null;
    selected = null;
    drag = null;
    background = "#7c4dff";
    error.textContent = "";
    showBackground(background);
    select(null);
    dialog.showModal();
  }

  return { open };
})();
