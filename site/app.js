'use strict';

const commit = '2e73b4092fb6c40d95ce978450471a371bf87e36';
const base = 'https://github.com/sashasmith-syber/kali-gpt/blob/' + commit + '/';

const nodes = [
  {
    id: 'ui',
    title: 'KaliGPT UI',
    sub: 'React / TypeScript',
    pos: [-410, 175, 65],
    group: 0,
    path: 'backend/frontend/src/kali-gpt-claude.tsx',
    desc: 'React chat interface collects a testing context and sends health, chat and execute requests to the backend.',
    facts: [
      'UI uses Axios for /health, /api/chat and /api/execute.',
      'Execute control appears when a command suggestion is present.'
    ]
  },
  {
    id: 'api',
    title: 'Backend API',
    sub: 'FastAPI / Python',
    pos: [-155, 175, 30],
    group: 0,
    path: 'backend/main.py',
    desc: 'FastAPI app wires the chat, execution, tool information and Net Reaper endpoints to services and validation modules.',
    facts: [
      'Chat invokes LLMService.generate_response.',
      'The execution handler depends on an active user and validates context and commands.'
    ]
  },
  {
    id: 'llm',
    title: 'LLM service',
    sub: 'provider adapter',
    pos: [90, 245, -90],
    group: 0,
    path: 'backend/llm.py',
    desc: 'A provider factory selects an Ollama or LM Studio adapter for generating responses.',
    facts: [
      'Ollama and LM Studio requests are implemented in separate providers.',
      'Actual provider availability was not tested.'
    ]
  },
  {
    id: 'models',
    title: 'Local models',
    sub: 'Ollama / LM Studio',
    pos: [330, 285, -110],
    group: 0,
    path: 'backend/llm.py',
    desc: 'Provider adapters construct requests to Ollama or LM Studio interfaces; these are external runtime dependencies, not repository services verified running.',
    facts: [
      'Provider-specific request payloads are defined in llm.py.',
      'No model was started or contacted.'
    ]
  },
  {
    id: 'validation',
    title: 'Validation + auth',
    sub: 'imported modules',
    pos: [40, 105, 120],
    group: 0,
    path: 'backend/main.py',
    desc: 'The API imports command validation, authentication and rate-limit components; the execution handler calls validation methods.',
    facts: [
      'security.py, auth.py and rate_limit.py appear in the backend directory.',
      'Their full implementations were not inspected for this map.'
    ]
  },
  {
    id: 'execution',
    title: 'Command runner',
    sub: 'subprocess',
    pos: [280, 95, 150],
    group: 0,
    path: 'backend/main.py',
    desc: 'The execution endpoint invokes a subprocess after the checks shown in the handler.',
    facts: [
      'Uses parsed arguments with shell disabled.',
      'Source inspection does not establish runtime safety.'
    ]
  },
  {
    id: 'reaper',
    title: 'Net Reaper',
    sub: 'response service',
    pos: [35, -25, -130],
    group: 0,
    path: 'backend/net_reaper.py',
    desc: 'The API connects Net Reaper endpoints to a service for profiles, threat events, IP tracking and scan functions.',
    facts: [
      'The inspected source includes in-memory blocked IP and threat collections.',
      'Source content alone does not establish that it runs successfully.'
    ]
  },
  {
    id: 'tools',
    title: 'Kali tools',
    sub: 'external processes',
    pos: [320, -40, -30],
    group: 0,
    path: 'backend/net_reaper.py',
    desc: 'External command-line tools are invoked by application subprocess code; Net Reaper includes nmap invocation code.',
    facts: [
      'Tool availability and execution were not tested.',
      'The map describes references, not proof of installed tools.'
    ]
  },
  {
    id: 'electron',
    title: 'Electron shell',
    sub: 'main + preload',
    pos: [-405, -195, -100],
    group: 1,
    path: 'desktop-defender/electron/main.js',
    desc: 'Desktop shell creates the app window; its preload exposes configuration methods via an IPC bridge.',
    facts: [
      'electron/main.js owns window creation and IPC handlers.',
      'electron/preload.js exposes getConfig and setConfig.'
    ]
  },
  {
    id: 'renderer',
    title: 'Defender UI',
    sub: 'React renderer',
    pos: [-150, -190, 75],
    group: 1,
    path: 'desktop-defender/renderer/src/App.jsx',
    desc: 'The React interface reads configuration through the preload bridge and sends requests to the local agent.',
    facts: [
      'The renderer provides health, policy, quick-scan and incident controls.',
      'Its Axios client targets the configured agent URL.'
    ]
  },
  {
    id: 'agent',
    title: 'Defender agent',
    sub: 'FastAPI / Python',
    pos: [125, -205, 35],
    group: 1,
    path: 'desktop-defender/agent/main.py',
    desc: 'A separate local agent defines health, incident, audit, policy, scan and containment endpoints.',
    facts: [
      'Agent code keeps policy, incident and audit collections in memory.',
      'The firewall-block hook returns a dry-run result in the inspected code.'
    ]
  }
];

const edges = [
  ['ui', 'api'],
  ['api', 'llm'],
  ['llm', 'models'],
  ['api', 'validation'],
  ['api', 'execution'],
  ['execution', 'tools'],
  ['api', 'reaper'],
  ['reaper', 'tools'],
  ['electron', 'renderer'],
  ['renderer', 'agent']
];

const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
const detail = document.getElementById('detail');

function select(id) {
  const n = byId[id];
  if (!n) return;

  const eyebrow = document.createElement('div');
  eyebrow.className = 'eyebrow';
  eyebrow.textContent = (n.group ? 'Desktop Defender' : 'KaliGPT') + ' / component';

  const heading = document.createElement('h2');
  heading.textContent = n.title;

  const desc = document.createElement('p');
  desc.textContent = n.desc;

  const subheading = document.createElement('h3');
  subheading.textContent = 'Observed in source';

  const list = document.createElement('ul');
  for (const fact of n.facts) {
    const li = document.createElement('li');
    li.textContent = fact;
    list.appendChild(li);
  }

  const evidence = document.createElement('div');
  evidence.className = 'evidence';
  evidence.appendChild(document.createTextNode('Source file'));
  evidence.appendChild(document.createElement('br'));

  const link = document.createElement('a');
  link.href = base + n.path;
  link.rel = 'noopener noreferrer';
  const code = document.createElement('code');
  code.textContent = n.path;
  link.appendChild(code);
  evidence.appendChild(link);

  detail.replaceChildren(eyebrow, heading, desc, subheading, list, evidence);

  document.querySelectorAll('.node-label').forEach((b) => {
    b.setAttribute('aria-pressed', b.dataset.id === id ? 'true' : 'false');
  });
}

const canvas = document.getElementById('gl');
const world = document.getElementById('world');
const labelHolder = document.getElementById('labels');
const gl = canvas.getContext('webgl', { antialias: true, alpha: false });

if (!gl) {
  const msg = document.createElement('p');
  msg.className = 'webgl-fallback';
  msg.textContent = '3D rendering unavailable in this browser. Select a component label to inspect it.';
  world.prepend(msg);
}

for (const n of nodes) {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'node-label' + (n.group ? ' desktop' : '');
  b.dataset.id = n.id;
  b.appendChild(document.createTextNode(n.title));
  const small = document.createElement('small');
  small.textContent = n.sub;
  b.appendChild(small);
  b.setAttribute('aria-label', 'Inspect ' + n.title);
  b.addEventListener('click', () => select(n.id));
  labelHolder.appendChild(b);
  n.el = b;
}

select('api');

let ax = -0.09;
let ay = -0.12;
let zoom = 1;
let W;
let H;
let scale;

const by = (id) => byId[id];

function project(p) {
  const [x, y, z] = p;
  const cy = Math.cos(ay);
  const sy = Math.sin(ay);
  const cx = Math.cos(ax);
  const sx = Math.sin(ax);
  const x1 = x * cy + z * sy;
  const z1 = -x * sy + z * cy;
  const y1 = y * cx - z1 * sx;
  const z2 = y * sx + z1 * cx;
  const perspective = 1000 / (1000 + z2);
  return [
    W / 2 + x1 * scale * zoom * perspective,
    H / 2 - y1 * scale * zoom * perspective,
    z2,
    perspective
  ];
}

function resize() {
  const r = canvas.getBoundingClientRect();
  W = r.width;
  H = r.height;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(W * dpr);
  canvas.height = Math.round(H * dpr);
  scale = 0.8 * Math.min(W / 1100, H / 650);
  if (gl) gl.viewport(0, 0, canvas.width, canvas.height);
  draw();
}

window.addEventListener('resize', resize);

let program;
let buf;
let posLoc;
let colLoc;

if (gl) {
  const compileShader = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(s));
    }
    return s;
  };

  program = gl.createProgram();
  gl.attachShader(
    program,
    compileShader(
      gl.VERTEX_SHADER,
      'attribute vec3 aPos; attribute vec3 aColor; varying vec3 vColor; void main(){gl_Position=vec4(aPos,1.0);vColor=aColor;}'
    )
  );
  gl.attachShader(
    program,
    compileShader(
      gl.FRAGMENT_SHADER,
      'precision mediump float; varying vec3 vColor; void main(){gl_FragColor=vec4(vColor,1.0);}'
    )
  );
  gl.linkProgram(program);
  gl.useProgram(program);

  buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  posLoc = gl.getAttribLocation(program, 'aPos');
  colLoc = gl.getAttribLocation(program, 'aColor');
  gl.enableVertexAttribArray(posLoc);
  gl.enableVertexAttribArray(colLoc);
  gl.vertexAttribPointer(posLoc, 3, gl.FLOAT, false, 24, 0);
  gl.vertexAttribPointer(colLoc, 3, gl.FLOAT, false, 24, 12);
  gl.enable(gl.DEPTH_TEST);
}

function vertex(arr, p, c) {
  const q = project(p);
  arr.push(
    (q[0] / W) * 2 - 1,
    1 - (q[1] / H) * 2,
    Math.max(-0.9, Math.min(0.9, q[2] / 1500)),
    ...c
  );
}

function draw() {
  if (!W || !H) return;
  for (const n of nodes) {
    const p = project(n.pos);
    n.el.style.left = p[0] + 'px';
    n.el.style.top = p[1] - 44 * scale * zoom * p[3] + 'px';
  }
  if (!gl) return;

  gl.clearColor(0.027, 0.063, 0.045, 1);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

  const a = [];
  const line = (p, q, c) => {
    vertex(a, p, c);
    vertex(a, q, c);
  };

  // Subtle spatial ground grid, behind the component structures.
  for (let x = -600; x <= 600; x += 100) {
    line([x, -300, -380], [x, -300, 380], [0.08, 0.17, 0.115]);
  }
  for (let z = -380; z <= 380; z += 95) {
    line([-600, -300, z], [600, -300, z], [0.08, 0.17, 0.115]);
  }
  for (const [i, j] of edges) {
    const n = by(i);
    const m = by(j);
    line(n.pos, m.pos, n.group ? [0.25, 0.65, 0.62] : [0.22, 0.72, 0.39]);
  }
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(a), gl.DYNAMIC_DRAW);
  gl.drawArrays(gl.LINES, 0, a.length / 6);

  const triangles = [];
  const faces = [
    [0, 1, 2, 0, 2, 3],
    [4, 6, 5, 4, 7, 6],
    [0, 4, 5, 0, 5, 1],
    [3, 2, 6, 3, 6, 7],
    [1, 5, 6, 1, 6, 2],
    [0, 3, 7, 0, 7, 4]
  ];
  for (const n of nodes) {
    const [x, y, z] = n.pos;
    const w = 42;
    const h = 23;
    const d = 28;
    const pts = [
      [-w, -h, -d],
      [w, -h, -d],
      [w, h, -d],
      [-w, h, -d],
      [-w, -h, d],
      [w, -h, d],
      [w, h, d],
      [-w, h, d]
    ].map((v) => [x + v[0], y + v[1], z + v[2]]);
    const cs = n.group
      ? [
          [0.08, 0.32, 0.3],
          [0.07, 0.23, 0.22],
          [0.09, 0.28, 0.27],
          [0.17, 0.55, 0.49],
          [0.08, 0.37, 0.33],
          [0.11, 0.29, 0.25]
        ]
      : [
          [0.07, 0.28, 0.14],
          [0.04, 0.19, 0.1],
          [0.08, 0.27, 0.13],
          [0.12, 0.53, 0.23],
          [0.06, 0.36, 0.17],
          [0.07, 0.24, 0.13]
        ];
    faces.forEach((f, k) => f.forEach((idx) => vertex(triangles, pts[idx], cs[k])));
  }
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(triangles), gl.DYNAMIC_DRAW);
  gl.drawArrays(gl.TRIANGLES, 0, triangles.length / 6);

  const outline = [];
  const pairs = [
    [0, 1],
    [1, 2],
    [2, 3],
    [3, 0],
    [4, 5],
    [5, 6],
    [6, 7],
    [7, 4],
    [0, 4],
    [1, 5],
    [2, 6],
    [3, 7]
  ];
  for (const n of nodes) {
    const [x, y, z] = n.pos;
    const w = 42;
    const h = 23;
    const d = 28;
    const pts = [
      [-w, -h, -d],
      [w, -h, -d],
      [w, h, -d],
      [-w, h, -d],
      [-w, -h, d],
      [w, -h, d],
      [w, h, d],
      [-w, h, d]
    ].map((v) => [x + v[0], y + v[1], z + v[2]]);
    const c = n.group ? [0.45, 0.9, 0.83] : [0.32, 1, 0.5];
    for (const [i, j] of pairs) {
      vertex(outline, pts[i], c);
      vertex(outline, pts[j], c);
    }
  }
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(outline), gl.DYNAMIC_DRAW);
  gl.drawArrays(gl.LINES, 0, outline.length / 6);
}

let drag = false;
let px;
let py;

canvas.addEventListener('pointerdown', (e) => {
  drag = true;
  px = e.clientX;
  py = e.clientY;
  canvas.setPointerCapture(e.pointerId);
});

canvas.addEventListener('pointermove', (e) => {
  if (!drag) return;
  ay += (e.clientX - px) * 0.005;
  ax = Math.max(-1.15, Math.min(1.15, ax + (e.clientY - py) * 0.005));
  px = e.clientX;
  py = e.clientY;
  draw();
});

canvas.addEventListener('pointerup', () => {
  drag = false;
});

canvas.addEventListener('pointercancel', () => {
  drag = false;
});

canvas.addEventListener(
  'wheel',
  (e) => {
    e.preventDefault();
    zoom = Math.max(0.65, Math.min(1.6, zoom * (e.deltaY > 0 ? 0.92 : 1.08)));
    draw();
  },
  { passive: false }
);

document.getElementById('reset').addEventListener('click', () => {
  ax = -0.09;
  ay = -0.12;
  zoom = 1;
  draw();
});

document.getElementById('zoomIn').addEventListener('click', () => {
  zoom = Math.min(1.6, zoom * 1.12);
  draw();
});

document.getElementById('zoomOut').addEventListener('click', () => {
  zoom = Math.max(0.65, zoom / 1.12);
  draw();
});

resize();
