// Händelseredigeraren. Allt ritas på en duk (720×1280) som sparas som en bild.
const storyEditor = (() => {
  const W = 720;
  const H = 1280;
  const HANDLE = 22; // storlekshandtagets radie på duken
  const MIN = 80; // minsta bredd och höjd på en bild
  const MAX = 4000;
  // Var handtagen sitter: -1 = vänster/uppe, 0 = mitten, 1 = höger/nere.
  // Hörnen behåller proportionerna, sidorna (bara bilder) drar åt ett håll.
  const CORNERS = [[1, 1], [-1, 1], [1, -1], [-1, -1]];
  const SIDES = [[1, 0], [-1, 0], [0, 1], [0, -1]];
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
      width = item.img.naturalWidth * item.sx;
      height = item.img.naturalHeight * item.sy;
    } else {
      const lines = rows(item);
      width = Math.max(item.size, ...lines.map((line) => ctx.measureText(line).width));
      height = lines.length * item.size * 1.25;
    }
    return { left: item.x - width / 2, top: item.y - height / 2, width, height };
  }

  // Bilder har handtag i hörn och på sidor, text och emojis ett nere till höger. Aldrig utanför duken.
  function handlesOf(item) {
    const b = box(item);
    const places = item.kind === "photo" ? [...CORNERS, ...SIDES] : [CORNERS[0]];
    return places.map(([dx, dy]) => ({
      dx,
      dy,
      x: clamp(b.left + (b.width * (dx + 1)) / 2, HANDLE, W - HANDLE),
      y: clamp(b.top + (b.height * (dy + 1)) / 2, HANDLE, H - HANDLE),
    }));
  }

  // Det närmaste handtaget under musen, eller null
  function handleAt(point) {
    if (!selected) return null;
    const near = handlesOf(selected).filter((h) => distance(point, h) <= HANDLE * (h.dx && h.dy ? 1.6 : 1.2));
    return near.sort((a, b) => distance(point, a) - distance(point, b))[0] || null;
  }

  const cursorFor = ({ dx, dy }) => (!dy ? "ew-resize" : !dx ? "ns-resize" : dx === dy ? "nwse-resize" : "nesw-resize");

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
      if (photo.fill) ctx.drawImage(photo.backdrop, 0, 0);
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
    for (const handle of handlesOf(selected)) {
      ctx.beginPath();
      ctx.arc(handle.x, handle.y, handle.dx && handle.dy ? HANDLE : HANDLE * 0.75, 0, 2 * Math.PI);
      ctx.fillStyle = "#ffffff";
      ctx.fill();
      ctx.lineWidth = 8;
      ctx.strokeStyle = "#7c4dff";
      ctx.stroke();
    }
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

  // Hela bilden syns, mitt på duken, i sina egna proportioner
  function fit(item) {
    item.sx = item.sy = Math.min(W / item.img.naturalWidth, H / item.img.naturalHeight);
    item.x = W / 2;
    item.y = H / 2;
  }

  // En suddig förstoring av bilden som täcker hela duken, ritas bakom den riktiga
  function blurred(img) {
    const back = document.createElement("canvas");
    back.width = W;
    back.height = H;
    const context = back.getContext("2d");
    const scale = Math.max(W / img.naturalWidth, H / img.naturalHeight) * 1.3; // extra så att kanterna inte tonar ut
    const width = img.naturalWidth * scale;
    const height = img.naturalHeight * scale;
    context.filter = "blur(40px) brightness(0.8)";
    context.drawImage(img, (W - width) / 2, (H - height) / 2, width, height);
    return back;
  }

  // Dra i ett handtag. drag.box är rutan som den såg ut när man tog tag.
  function resize(point) {
    const { handle, box: start } = drag;
    if (handle.dx && handle.dy) { // hörn: allt växer lika mycket
      const factor = distance(point, selected) / drag.distance;
      if (selected !== photo) {
        selected.size = clamp(drag.size * factor, 24, 500);
        return;
      }
      const limited = clamp(factor, MIN / Math.min(start.width, start.height), MAX / Math.max(start.width, start.height));
      photo.sx = drag.sx * limited;
      photo.sy = drag.sy * limited;
    } else if (handle.dx) { // vänster eller höger sida: den motsatta ligger still
      const width = clamp(start.width + handle.dx * (point.x - drag.from.x), MIN, MAX);
      photo.sx = width / photo.img.naturalWidth;
      photo.x = start.left + start.width / 2 + (handle.dx * (width - start.width)) / 2;
    } else { // över- eller undersidan
      const height = clamp(start.height + handle.dy * (point.y - drag.from.y), MIN, MAX);
      photo.sy = height / photo.img.naturalHeight;
      photo.y = start.top + start.height / 2 + (handle.dy * (height - start.height)) / 2;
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
    const handle = handleAt(point);
    if (handle) {
      drag = {
        handle,
        from: point,
        box: box(selected),
        distance: Math.max(distance(point, selected), 1),
        size: selected.size,
        sx: selected.sx,
        sy: selected.sy,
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
      const handle = handleAt(point);
      canvas.style.cursor = handle ? cursorFor(handle) : hit(point) ? "move" : "default";
      return;
    }
    if (drag.handle) {
      resize(point);
    } else {
      selected.x = clamp(point.x + drag.dx, 0, W);
      selected.y = clamp(point.y + drag.dy, 0, H);
    }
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
      photo = { kind: "photo", img, fill: false };
      fit(photo);
      select(photo);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      error.textContent = "Det gick inte att läsa bilden";
    };
    img.src = url;
  });

  $("#story-fill").addEventListener("change", (event) => {
    photo.fill = event.target.checked;
    if (photo.fill) photo.backdrop ||= blurred(photo.img);
    fit(photo);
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
    // Orden följer med, så att bottarna vet vad händelsen handlar om
    data.append("words", items.map((item) => item.text).join(" "));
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
