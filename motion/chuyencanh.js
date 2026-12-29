// Dựng khung hình chuyển cảnh bằng gl-transitions (MIT) trên Chrome không màn hình.
// Dùng: node chuyencanh.js viec.json
// viec.json: {chrome, width, height, viec: [{ten, n, a, b, ra}]}; a, b, ra là mẫu tên tệp có %04d, đánh số từ 1.
// Khung i chuyển từ a (progress 0) sang b (progress 1).
const fs = require("fs");
const http = require("http");
const puppeteer = require("puppeteer-core");
const all = require("gl-transitions");
const transitions = all.default || all;

const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const { width: W, height: H } = job;
const tep = (mau, i) => mau.replace("%04d", String(i).padStart(4, "0"));

// chạy trong trang: biên dịch shader 1 lần cho mỗi kiểu, rồi vẽ từng khung
function trongTrang(W, H) {
  const cv = document.createElement("canvas");
  cv.width = W;
  cv.height = H;
  const gl = cv.getContext("webgl", { preserveDrawingBuffer: true, antialias: false });
  if (!gl) throw new Error("Chrome không mở được WebGL");
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
  const tex = [0, 1].map((u) => {
    const t = gl.createTexture();
    gl.activeTexture(gl.TEXTURE0 + u);
    gl.bindTexture(gl.TEXTURE_2D, t);
    for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
      [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    return t;
  });
  const progs = {};
  function bien(t) {
    if (progs[t.name]) return progs[t.name];
    const sh = (kind, src) => {
      const s = gl.createShader(kind);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(t.name + ": " + gl.getShaderInfoLog(s));
      return s;
    };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER,
      "attribute vec2 p; varying vec2 _uv; void main(){ gl_Position = vec4(p,0.,1.); _uv = p*.5+.5; }"));
    gl.attachShader(p, sh(gl.FRAGMENT_SHADER, `precision highp float; varying vec2 _uv;
uniform sampler2D from, to; uniform float progress, ratio;
vec4 getFromColor(vec2 uv){ return texture2D(from, uv); }
vec4 getToColor(vec2 uv){ return texture2D(to, uv); }
${t.glsl}
void main(){ gl_FragColor = vec4(transition(_uv).rgb, 1.0); }`));
    gl.bindAttribLocation(p, 0, "p");
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(t.name + ": " + gl.getProgramInfoLog(p));
    return (progs[t.name] = p);
  }
  const anh = async (url) => createImageBitmap(await (await fetch(url)).blob(), { imageOrientation: "flipY" });
  window.ve = async (t, a, b, progress, ra) => {
    const p = bien(t);
    gl.useProgram(p);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const im = await Promise.all([anh(a), anh(b)]);
    im.forEach((m, u) => {
      gl.activeTexture(gl.TEXTURE0 + u);
      gl.bindTexture(gl.TEXTURE_2D, tex[u]);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, m);
      m.close();
    });
    const u = (n) => gl.getUniformLocation(p, n);
    gl.uniform1i(u("from"), 0);
    gl.uniform1i(u("to"), 1);
    gl.uniform1f(u("progress"), progress);
    gl.uniform1f(u("ratio"), W / H);
    for (const [k, v] of Object.entries(t.defaultParams || {})) {
      const loai = (t.paramsTypes || {})[k];
      const l = u(k);
      if (Array.isArray(v)) gl[`uniform${v.length}${loai.startsWith("i") ? "i" : "f"}v`](l, v);
      else if (loai === "int" || loai === "bool") gl.uniform1i(l, Number(v));
      else gl.uniform1f(l, v);
    }
    gl.viewport(0, 0, W, H);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    const blob = await new Promise((r) => cv.toBlob(r, "image/jpeg", 0.97));
    const res = await fetch(ra, { method: "POST", body: blob });
    if (!res.ok) throw new Error("không ghi được khung hình");
  };
}

(async () => {
  // máy chủ nội bộ: trang lấy và trả hình qua đây, chỉ phục vụ đúng các tệp trong viec.json
  const doc = new Map(), ghi = new Map();
  job.viec.forEach((v, k) => {
    for (let i = 1; i <= v.n; i++) {
      doc.set(`/${k}/a/${i}`, tep(v.a, i));
      doc.set(`/${k}/b/${i}`, tep(v.b, i));
      ghi.set(`/${k}/ra/${i}`, tep(v.ra, i));
    }
  });
  const sv = http.createServer((q, r) => {
    if (q.method === "POST" && ghi.has(q.url)) {
      const f = fs.createWriteStream(ghi.get(q.url));
      f.on("finish", () => r.end("ok"));
      f.on("error", () => { r.statusCode = 500; r.end(); });
      q.pipe(f);
    } else if (doc.has(q.url)) fs.createReadStream(doc.get(q.url)).on("error", () => { r.statusCode = 404; r.end(); }).pipe(r);
    else { r.setHeader("Content-Type", "text/html"); r.end("<!doctype html><title>chuyen canh</title>"); }
  });
  await new Promise((r) => sv.listen(0, "127.0.0.1", r));
  const br = await puppeteer.launch({
    executablePath: job.chrome, headless: true,
    args: ["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
  });
  try {
    const page = await br.newPage();
    await page.goto(`http://127.0.0.1:${sv.address().port}/`);
    await page.evaluate(trongTrang, W, H);
    for (const [k, v] of job.viec.entries()) {
      // "Ten~" = chạy ngược: cảnh mới phủ dần lên cảnh cũ thay vì cảnh cũ bị lột ra (vd lật trang vào)
      const nguoc = v.ten.endsWith("~"), ten = v.ten.replace(/~$/, "");
      const t = transitions.find((x) => x.name === ten);
      if (!t) throw new Error("gl-transitions không có kiểu " + v.ten);
      if (t.textures && t.textures.length) throw new Error(v.ten + " cần hình phụ, không dùng được");
      const { name, glsl, defaultParams, paramsTypes } = t;
      for (let i = 1; i <= v.n; i++) {
        await page.evaluate((...x) => window.ve(...x), { name, glsl, defaultParams, paramsTypes },
          `/${k}/${nguoc ? "b" : "a"}/${i}`, `/${k}/${nguoc ? "a" : "b"}/${i}`,
          nguoc ? 1 - i / (v.n + 1) : i / (v.n + 1), `/${k}/ra/${i}`);
      }
    }
  } finally {
    await br.close();
    sv.close();
  }
})().catch((e) => { console.error(e.message || e); process.exit(1); });
