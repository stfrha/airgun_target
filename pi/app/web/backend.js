// The only file that differs between the box and the phone test page.
// On the Pi or a PC, requests go to server.py. Where there is no server, the
// same Python code runs in the browser, with its database in IndexedDB. The
// code comes from airgun.json, which build.py packs from airgun/*.py.
const PYODIDE = new URL('pyodide/', import.meta.url).href;  // npm pyodide 314.0.8, not needed on the Pi

function check({status, type, text}) {
  if (!type.includes('json')) {
    if (status >= 400) throw Error(`No answer from the target (${status})`);
    return text;
  }
  const data = JSON.parse(text);
  if (status >= 400) throw Error(data.error);
  return data;
}

export async function connect(say) {
  const http = async (method, url, body) => {
    const r = await fetch(url.slice(1), {method, body: body && JSON.stringify(body)});
    return check({status: r.status, type: r.headers.get('Content-Type') || '', text: await r.text()});
  };
  try {
    if ((await http('GET', '/api/info')).version) return {call: http, shared: true};
  } catch {}
  return inBrowser(say);
}

// Pyodide wants Python's standard library as a zip file. The page host serves
// text more readily than zips, so it is kept as text and packed here, uncompressed.
function zip(files) {
  const table = Uint32Array.from({length: 256}, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? n >>> 1 ^ 0xEDB88320 : n >>> 1; return n; });
  const crc = d => { let c = ~0; for (const b of d) c = table[(c ^ b) & 255] ^ c >>> 8; return ~c >>> 0; };
  const encode = new TextEncoder(), body = [], directory = [];
  let at = 0, size = 0;
  const DATE = 0x21;  // 1 January 1980
  for (const f of files) {
    const name = encode.encode(f.path), data = encode.encode(f.source);
    const common = new DataView(new ArrayBuffer(26));
    common.setUint16(0, 20, true); common.setUint16(8, DATE, true); common.setUint32(10, crc(data), true);
    common.setUint32(14, data.length, true); common.setUint32(18, data.length, true); common.setUint16(22, name.length, true);
    const end = new DataView(new ArrayBuffer(14)); end.setUint32(10, at, true);
    body.push(Uint8Array.of(80, 75, 3, 4), common, name, data);
    directory.push(Uint8Array.of(80, 75, 1, 2, 20, 0), common, end, name);
    at += 30 + name.length + data.length; size += 46 + name.length;
  }
  const tail = new DataView(new ArrayBuffer(22));
  tail.setUint32(0, 0x06054b50, true); tail.setUint16(8, files.length, true); tail.setUint16(10, files.length, true);
  tail.setUint32(12, size, true); tail.setUint32(16, at, true);
  return new Blob([...body, ...directory, tail]);
}

async function inBrowser(say) {
  say('Loading Python (about 13 MB the first time)…');
  const {loadPyodide} = await import(PYODIDE + 'pyodide.mjs');
  const library = await fetch(PYODIDE + 'stdlib.json').then(r => r.json());
  const py = await loadPyodide({indexURL: PYODIDE, stdLibURL: URL.createObjectURL(zip(library))});
  const FS = py.FS;
  say('Opening the database…');
  const sources = await fetch('airgun.json', {cache: 'no-cache'}).then(r => r.json());
  FS.mkdirTree('/app/airgun');
  for (const f of sources) FS.writeFile('/app/' + f.path, f.source);

  const sync = load => new Promise((ok, no) => FS.syncfs(load, e => e ? no(e) : ok()));
  let saved = true;
  FS.mkdirTree('/data');
  try { FS.mount(FS.filesystems.IDBFS, {}, '/data'); await sync(true); }
  catch { saved = false; }

  const app = py.runPython(`
import sys
sys.path.insert(0, "/app")
from airgun.api import App
App("/data/airgun.db", dev=True)`);

  let queue = Promise.resolve();
  const call = (method, url, body) => {
    const job = queue.then(async () => {
      const r = JSON.parse(app.handle_json(method, url, body ? JSON.stringify(body) : ''));
      if (method !== 'GET' && saved) await sync(false);
      return check(r);
    });
    queue = job.catch(() => {});
    return job;
  };
  if (saved) await sync(false);
  return {call, saved, database: () => FS.readFile('/data/airgun.db')};
}
