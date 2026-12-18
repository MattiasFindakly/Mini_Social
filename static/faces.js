// Tecknade ansikten åt alla utan egen profilbild.
// Samma användarnamn ger alltid samma ansikte.
const faces = new Map();

function faceUrl(username) {
  if (!faces.has(username)) faces.set(username, `data:image/svg+xml,${encodeURIComponent(drawFace(username))}`);
  return faces.get(username);
}

function drawFace(username) {
  // Ett slumptal som bara beror på namnet
  let state = 2166136261;
  for (const char of username) state = Math.imul(state ^ char.codePointAt(0), 16777619);
  const random = () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), state | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const pick = (list) => list[Math.floor(random() * list.length)];

  const background = pick(["#ffd9a0", "#bde0fe", "#caffbf", "#ffc6ff", "#d0bfff", "#ffadad", "#a0e7e5", "#fdffb6"]);
  const skin = pick(["#ffe0bd", "#ffd5c2", "#f1c27d", "#e0ac69", "#c68642", "#8d5524"]);
  const hair = pick(["#2c1b10", "#5a3825", "#a55728", "#d9a441", "#1b1b1b", "#b8b8b8", "#7c4dff", "#ff5c8a"]);
  const shirt = pick(["#7c4dff", "#ff7ab6", "#29b6f6", "#3ddc97", "#ff7043", "#ffd54a", "#5f35d6", "#444b6e"]);
  const ink = "#2a1d17";

  // Håret kan ha en del bakom huvudet (back) och en del framför (front)
  const fringe = `<path d="M22 50C18 16 82 16 78 50C72 34 60 33 50 33C38 33 28 37 22 50Z" fill="${hair}"/>`;
  const curls = [[29, 34, 11], [39, 26, 12], [52, 23, 12], [65, 27, 12], [72, 37, 10], [25, 45, 8], [75, 47, 8]]
    .map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${hair}"/>`).join("");
  const styles = [
    { front: fringe },
    { back: `<path d="M18 86C10 36 28 16 50 16S90 36 82 86Z" fill="${hair}"/>`, front: fringe },
    { back: `<circle cx="50" cy="19" r="12" fill="${hair}"/>`, front: fringe },
    { front: curls },
    { front: `<path d="M22 49L24 25L36 31L42 15L52 28L63 15L66 30L77 25L78 49C68 34 32 34 22 49Z" fill="${hair}"/>` },
    { front: `<path d="M22 44C20 14 80 14 78 44Z" fill="${shirt}"/><rect x="50" y="39" width="38" height="7" rx="3.5" fill="${shirt}"/>` },
    { front: `<path d="M44 27q4-9 8-1q4-7 6 2" fill="none" stroke="${hair}" stroke-width="3" stroke-linecap="round"/>` },
  ];
  const style = pick(styles);

  const line = (d) => `<path d="${d}" fill="none" stroke="${ink}" stroke-width="3" stroke-linecap="round"/>`;
  const dot = (x) => `<circle cx="${x}" cy="51" r="3.6" fill="${ink}"/>`;
  const big = (x) => `<circle cx="${x}" cy="51" r="6.5" fill="#fff"/><circle cx="${x + 1}" cy="52" r="3.4" fill="${ink}"/>`;
  const eyes = pick([
    dot(40) + dot(60),
    line("M35 52q5-6 10 0") + line("M55 52q5-6 10 0"), // glada
    big(40) + big(60),
    dot(40) + line("M55 51h10"), // blinkar
    line("M35 51q5 4 10 0") + line("M55 51q5 4 10 0"), // sömniga
  ]);
  const mouth = pick([
    line("M40 65q10 9 20 0"),
    `<path d="M39 63h22q-2 13-11 13t-11-13Z" fill="#7a1f2b"/>`,
    line("M42 67h16"),
    line("M42 68q10 2 18-6"),
    `<circle cx="50" cy="68" r="4.5" fill="#7a1f2b"/>`,
    line("M41 66q9 8 18 0") + `<path d="M46 69q4 9 8 0Z" fill="#ff6f8b"/>`,
  ]);

  let extras = "";
  if (random() < 0.25) {
    extras += `<g fill="none" stroke="#333" stroke-width="2.5"><circle cx="40" cy="51" r="9"/>`
      + `<circle cx="60" cy="51" r="9"/><path d="M49 51h2"/></g>`;
  }
  if (random() < 0.35) {
    extras += `<g fill="#ff6f8b" opacity="0.4"><circle cx="32" cy="62" r="5"/><circle cx="68" cy="62" r="5"/></g>`;
  }

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100" height="100">`
    + `<rect width="100" height="100" fill="${background}"/>${style.back || ""}`
    + `<path d="M16 100C18 74 82 74 84 100Z" fill="${shirt}"/>`
    + `<rect x="43" y="70" width="14" height="14" fill="${skin}"/>`
    + `<circle cx="50" cy="52" r="28" fill="${skin}"/>`
    + `${style.front}${eyes}${mouth}${extras}</svg>`;
}
