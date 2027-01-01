// Runs cncjs-upload.cps in a simulated post engine against a running cncjs server.
// Usage: node test/run.js <server> <watch directory> [user password]
// The engine functions are stand-ins: this does not show how Fusion's own engine behaves.
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const vm = require('vm');
const { execFileSync } = require('child_process');

const [server, watchDir, user = '', password = ''] = process.argv.slice(2);
const block = fs.readFileSync(path.join(__dirname, '..', 'cncjs-upload.cps'), 'utf8');
const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'post-'));

// Synchronous HTTP, like the engine's XMLHttpRequest.
class XMLHttpRequest {
  headers = [];
  // Fusion's engine does not send PUT: seen in Fusion as a 404 from the route that reads a file.
  open(method, url) { Object.assign(this, { method: method === 'GET' ? 'GET' : 'POST', url }); }
  setRequestHeader(name, value) { this.headers.push('-H', `${name}: ${value}`); }
  send(data) {
    const args = ['-s', '--noproxy', 'localhost,127.0.0.1,::1', '-X', this.method, ...this.headers, '-w', '\n%{http_code}'];
    if (data) { assert(/^[\x00-\x7e]*$/.test(data)); args.push('--data-binary', '@-'); }
    let out;
    try { out = execFileSync('curl', [...args, this.url], { input: data || '', encoding: 'utf8' }); } catch (e) { out = e.stdout; }
    const at = out.lastIndexOf('\n');
    this.response = out.slice(0, at);
    this.status = Number(out.slice(at + 1));
  }
}

const post = ({ settings = {}, doc = 'Bracket v12', sections = [['Setup1', 'Face1']], gcode = 'G21\nG0 X1\nM30\n', splitFile, truncate, platform = 'WIN32', blocked, name = '1001.nc' }) => {
  const out = path.join(temp, name);
  fs.writeFileSync(out, gcode);
  const result = { errors: [], logs: [], calls: [], warnings: [], started: [] };
  const context = {
    XMLHttpRequest, result,
    CAPABILITY_MACHINE_SIMULATION: 4, capabilities: 5, description: 'Grbl',
    properties: { splitFile: { value: splitFile || 'none' } },
    getProperty: (key) => (key in values ? values[key] : context.properties[key].value),
    getGlobalParameter: (key, fallback) => (key === 'document-path' ? doc : fallback),
    getNumberOfSections: () => sections.length,
    getSection: (i) => {
      const p = { 'operation-comment': sections[i][1] };
      return { hasParameter: (k) => k in p, getParameter: (k) => p[k] };
    },
    getOutputPath: () => out,
    FileSystem: { getFilename: path.basename, getFileSize: (f) => fs.statSync(f).size },
    getPlatform: () => platform,
    executeNoWait: (...args) => { if (blocked) { throw new Error('blocked'); } result.started.push(args); },
    loadText: (f) => { const t = fs.readFileSync(f, 'utf8').replace(/\r\n/g, '\n'); return truncate ? t.slice(0, 5) : t; },
    error: (m) => result.errors.push(m), log: (m) => result.logs.push(m), warning: (m) => result.warnings.push(m),
  };
  const values = { cncjsServer: server, cncjsUserName: user, cncjsPassword: password, ...settings };
  vm.createContext(context);
  vm.runInContext('function onClose() { result.calls.push("onClose"); }\n' + block, context);
  assert.strictEqual(context.capabilities, 1);
  // Fusion passes the setup name with onParameter; the sections do not have it.
  sections.forEach(([setup]) => { if (setup && context.onParameter) { context.onParameter('job-description', setup); } });
  context.onClose();
  context.onTerminate();
  assert.deepStrictEqual(result.calls, ['onClose']);
  result.out = out;
  return result;
};
const stored = (f) => fs.readFileSync(path.join(watchDir, f), 'utf8');
const ok = (r) => assert.deepStrictEqual(r.errors, []);
const fails = (r, pattern) => { assert.strictEqual(r.errors.length, 1); assert.match(r.errors[0], pattern); assert.deepStrictEqual(r.logs, []); };

const tests = {
  'uploads to document/setup/operation': () => { ok(post({})); assert.strictEqual(stored('Bracket/Setup1/Face1.nc'), 'G21\nG0 X1\nM30\n'); },
  'replaces the file for a new document version': () => { ok(post({ doc: 'Bracket v13', gcode: 'G20\n' })); assert.strictEqual(stored('Bracket/Setup1/Face1.nc'), 'G20\n'); },
  'keeps an existing file when asked to': () => { fails(post({ settings: { cncjsReplaceFile: false } }), /409/); assert.strictEqual(stored('Bracket/Setup1/Face1.nc'), 'G20\n'); },
  'cleans special characters and keeps umlauts': () => { ok(post({ doc: 'Gehäuse 1/2" v3', sections: [['Rück:seite', '../Bohren 3.5mm [2] #1%']], gcode: '(Fräsen Ø6 €)\n' })); assert.strictEqual(stored('Gehäuse 1_2_/Rück_seite/_Bohren 3.5mm [2] #1%.nc'), '(Fräsen Ø6 €)\n'); },
  'accepts CRLF files': () => ok(post({ sections: [['Setup1', 'Crlf']], gcode: 'G21\r\nM30\r\n' })),
  'names a program with several operations like the NC file': () => { ok(post({ sections: [['Setup1', 'A'], ['Setup1', 'B']], name: 'both.nc' })); stored('Bracket/Setup1/both.nc'); },
  'places several setups in the document folder': () => { ok(post({ sections: [['Setup1', 'A'], ['Setup2', 'B']], name: 'all.nc' })); stored('Bracket/all.nc'); },
  'uploads a 20 MB program unchanged': () => { const g = 'G1 X1.234 Y5.678\n'.repeat(1200000); ok(post({ sections: [['Setup1', 'Big']], gcode: g })); assert(stored('Bracket/Setup1/Big.nc') === g); },
  'accepts a trailing slash in the address': () => ok(post({ settings: { cncjsServer: server + '/ ' } })),
  'does nothing when disabled': () => { const r = post({ settings: { cncjsUpload: false }, sections: [['Off', 'Off']] }); ok(r); assert(!fs.existsSync(path.join(watchDir, 'Bracket/Off'))); },
  'warns when there is no setup name': () => { const x = post({ sections: [['', 'NoSetup']] }); ok(x); assert.strictEqual(x.warnings.length, 1); stored('Bracket/NoSetup.nc'); },
  'keeps the local file by default': () => { const x = post({}); ok(x); assert.deepStrictEqual(x.started, []); },
  'deletes the local file later when asked to': () => {
    const x = post({ settings: { cncjsDeleteLocalFile: true }, name: "it's \u2019 50% & $x [1].nc" });
    ok(x);
    assert.deepStrictEqual(x.warnings, []);
    assert(fs.existsSync(x.out)); // Fusion needs the file when the post ends
    assert.strictEqual(x.started.length, 1);
    const [program, args, hide] = x.started[0];
    assert.strictEqual(program, 'powershell.exe');
    assert.strictEqual(hide, true);
    assert.strictEqual(args.match(/"/g).length, 2);
    if (process.env.PWSH) { // the path of PowerShell, to run the real command
      const command = args.match(/-Command "(.*)"$/)[1];
      const other = path.join(temp, "it's \u2019 50% & $x 1.nc");
      fs.writeFileSync(other, '');
      execFileSync(process.env.PWSH, ['-NoProfile', '-NonInteractive', '-Command', command]);
      assert(!fs.existsSync(x.out));
      assert(fs.existsSync(other));
      fs.writeFileSync(x.out, 'first');
      const child = require('child_process').spawn('sh', ['-c', 'sleep 6; echo second > "$0"', x.out]);
      execFileSync(process.env.PWSH, ['-NoProfile', '-NonInteractive', '-Command', command]);
      child.unref();
      assert.strictEqual(fs.readFileSync(x.out, 'utf8'), 'second\n');
      console.log('      real PowerShell command checked');
    }
  },
  'keeps the local file when the upload fails': () => { const x = post({ settings: { cncjsDeleteLocalFile: true, cncjsServer: 'http://localhost:9' } }); fails(x, /No answer/); assert.deepStrictEqual(x.started, []); },
  'keeps the local file when cncjs keeps its own': () => { const x = post({ settings: { cncjsDeleteLocalFile: true, cncjsReplaceFile: false } }); fails(x, /409/); assert.deepStrictEqual(x.started, []); },
  'keeps the local file when the upload is disabled': () => { const x = post({ settings: { cncjsDeleteLocalFile: true, cncjsUpload: false } }); ok(x); assert.deepStrictEqual(x.started, []); },
  'warns when PowerShell cannot be started': () => { const x = post({ settings: { cncjsDeleteLocalFile: true }, blocked: true }); ok(x); assert.strictEqual(x.warnings.length, 1); },
  'warns on other systems than Windows': () => { const x = post({ settings: { cncjsDeleteLocalFile: true }, platform: 'OSX' }); ok(x); assert.strictEqual(x.warnings.length, 1); assert.deepStrictEqual(x.started, []); },
  'refuses split files': () => fails(post({ splitFile: 'tool' }), /split files/),
  'refuses an incompletely read file': () => fails(post({ truncate: true }), /read completely/),
  'reports a missing address': () => fails(post({ settings: { cncjsServer: '' } }), /Enter the server address/),
  'reports an unreachable server': () => fails(post({ settings: { cncjsServer: 'http://localhost:9' } }), /No answer/),
  'reports a wrong address': () => fails(post({ settings: { cncjsServer: server + '/nothing' } }), /Is this the address/),
};
if (user) {
  tests['reports a wrong password'] = () => fails(post({ settings: { cncjsPassword: 'wrong' } }), /refused the user name/);
}

let failed = 0;
for (const [name, run] of Object.entries(tests)) {
  try { run(); console.log('ok   ', name); } catch (e) { failed++; console.log('FAIL ', name, '\n', e.message); }
}
console.log(`${Object.keys(tests).length - failed} of ${Object.keys(tests).length} passed`);
process.exit(failed ? 1 : 0);
