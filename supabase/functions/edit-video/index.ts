// Máy chủ Edit Video tự động, chạy TRONG dự án Supabase hoa-vinh-city (gộp 18/12/2026, Di).
// Đăng nhập = phiên app Hoa Vinh City. Chỉ người có dòng ev_ho_so (active) mới dùng được.
// Giữ kín mã GitHub, gọi máy edit (GitHub Actions) thay cho người dùng.
import { createClient } from "npm:@supabase/supabase-js@2";
import { AwsClient } from "npm:aws4fetch@1.0.20";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type, x-hv-token",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const WORKFLOW = "edit-video.yml";
const DEFAULT_REPO = "Kuroko2301/hoa-vinh-edit-video";

const admin = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, {
  auth: { persistSession: false, autoRefreshToken: false },
});

class HttpError extends Error {
  constructor(public status: number, msg: string) { super(msg); }
}
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { ...CORS, "Content-Type": "application/json" } });

async function setting(key: string): Promise<string | null> {
  const { data } = await admin.from("ev_cai_dat").select("value").eq("key", key).maybeSingle();
  return data?.value ?? null;
}
async function gh(path: string, init: RequestInit = {}) {
  const token = await setting("github_token");
  if (!token) throw new HttpError(503, "Admin chưa dán mã kết nối GitHub trong trang Quản lý.");
  const repo = (await setting("github_repo")) || DEFAULT_REPO;
  const url = path.startsWith("http") ? path : `https://api.github.com/repos/${repo}${path}`;
  return fetch(url, {
    ...init,
    headers: {
      Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
      Authorization: `Bearer ${token}`, "User-Agent": "studio-edit-video", ...(init.headers || {}),
    },
  });
}

// 29/12/2026 (Di): đăng đa nền tảng chỉ dành cho người được chỉ định. Quyền = dòng "duoc_dang:<id>" trong ev_cai_dat; Admin luôn được.
// Câu báo KHÔNG dùng chữ "khoá"/"mở": trang web thấy 403 có 2 chữ đó sẽ khoá luôn cả Edit video.
const duocDang = async (p: any) => !p.khach && (p.role === "admin" || (await setting("duoc_dang:" + p.id)) === "1");
const CHUA_DUOC_DANG = "Đăng đa nền tảng chỉ dành cho anh em được chỉ định. Bạn nhờ Admin thêm tên giúp nha.";

// 29/12/2026 (Di): vai Khách (nguoi_dung.vai_tro = "khach") chỉ dùng Edit video, tối đa 2 video/ngày theo giờ Việt Nam.
// Lượt bị lỗi / bị huỷ không tính. Câu báo hết lượt trả mã 429 để trang web không khoá cả Edit video.
// 29/12/2026 (Di): nút Edit Video Tự Động chỉ chạy từ 0:00 01/01/2027 giờ Việt Nam, mọi vai trò kể cả Admin và Khách.
const MO_EDIT = Date.parse("2027-01-01T00:00:00+07:00");
const CHUA_MO = "Edit Video Tự Động bắt đầu từ ngày 01/01/2027, bạn chờ thêm chút nha!";
// 30/12/2026 (Di): mở sớm cho riêng từng tài khoản = dòng "mo_som:<id>" = "1" trong ev_cai_dat (hiện chỉ Trợ lý Di).
const conCho = async (id: string) => Date.now() >= MO_EDIT || (await setting("mo_som:" + id)) === "1" ? 0 : MO_EDIT - Date.now();
// 31/12/2026 (Di): từ MO_EDIT, anh em phải khảo sát đủ 6 căn trong tháng (tháng dương lịch, giờ VN) mới bấm edit được tới hết tháng đó; sang tháng đếm lại.
// Không áp dụng: người đã mở sớm (dòng "mo_som:<id>" = "1", Di chốt 31/12), Khách, Admin, Sếp. Cùng một địa chỉ chỉ tính 1 căn.
const KS_CAN = 6;
async function khaoSat(p: any, vai: string) { // null = không áp dụng
  if (Date.now() < MO_EDIT || p.khach || p.role === "admin" || vai === "sep") return null;
  if ((await setting("mo_som:" + p.id)) === "1") return null;
  const vn = new Date(Date.now() + 7 * 3600e3);
  const dauThang = new Date(Date.UTC(vn.getUTCFullYear(), vn.getUTCMonth(), 1) - 7 * 3600e3).toISOString();
  const { data, error } = await admin.from("khao_sat_nha").select("dia_chi").eq("nguoi_tao_id", p.id).gte("tao_luc", dauThang).limit(1000);
  if (error) throw new HttpError(500, "Chưa đếm được số căn khảo sát, bạn thử lại nha.");
  const da = new Set((data || []).map((x: any) => String(x.dia_chi || "").normalize("NFC").toLowerCase().replace(/[\s.,/]+/g, " ").trim()).filter(Boolean)).size;
  const thang = vn.getUTCMonth() + 1;
  return { da, can: KS_CAN, thang, du: da >= KS_CAN, bao: da >= KS_CAN ? "" :
    `Tháng ${thang} bạn đã khảo sát ${da}/${KS_CAN} căn. Khảo sát thêm ${KS_CAN - da} căn nữa là dùng được Edit Video tới hết tháng nha!` };
}
const KHACH_TOI_DA = 2;
// 31/12/2026 (Di): giới hạn video/ngày cho riêng từng tài khoản = dòng "gioi_han:<id>" trong ev_cai_dat (vd anh Hiếu = 2). 0 = không giới hạn.
const toiDaNgay = async (id: string, khach: boolean) => khach ? KHACH_TOI_DA : Math.max(0, Math.floor(Number(await setting("gioi_han:" + id)) || 0));
const dauNgayVN = () => new Date(Math.floor((Date.now() + 7 * 3600e3) / 86400e3) * 86400e3 - 7 * 3600e3).toISOString();
const HET_LUOT = (n: number) => `Bạn đã xong ${n} video ngày hôm nay rồi. Mai quay lại edit tiếp nha!`;
const DU_LUOT = (n: number) => `Bạn đã dùng đủ ${n} lượt hôm nay, video đang được edit. Mai quay lại edit tiếp nha!`;
async function luotKhach(uid: string, toiDa: number) { // lượt hôm nay không lỗi, cũ trước mới sau
  const doc = async () => (await admin.from("ev_luot").select("id,run_id,status,created_at").eq("user_id", uid)
    .gte("created_at", dauNgayVN()).neq("status", "error").order("created_at").order("id")).data || [];
  let ds = await doc();
  // Khách đóng trang giữa chừng thì trạng thái còn cũ → hỏi lại máy edit trước khi báo hết lượt
  const treo = ds.filter((x: any) => x.status !== "done" && x.run_id);
  if (ds.length >= toiDa && treo.length) {
    await Promise.all(treo.map(async (x: any) => {
      try {
        const r = await gh(`/actions/runs/${x.run_id}`);
        if (!r.ok) return;
        const run = await r.json();
        if (run.status !== "completed") return;
        const status = run.conclusion === "success" ? "done" : "error";
        const them = status === "done" ? { video_url: await videoUrl(x.id) } : {};
        await admin.from("ev_luot").update({ status, ...them }).eq("id", x.id);
      } catch (_) { /* giữ nguyên, lần sau hỏi lại */ }
    }));
    ds = await doc();
  }
  return ds;
}
async function hanMuc(uid: string, toiDa: number) {
  const ds = await luotKhach(uid, toiDa), xong = ds.filter((x: any) => x.status === "done").length;
  return { toi_da: toiDa, da_dung: ds.length, xong, het: ds.length >= toiDa,
    bao: ds.length < toiDa ? "" : xong >= toiDa ? HET_LUOT(toiDa) : DU_LUOT(toiDa) };
}

const MXH = ["facebook_page", "instagram", "threads", "youtube"];

// ---------- 19/12/2026: video thành phẩm cất ở kho kín Cloudflare R2 (ev/<job>.mp4, -bia.jpg, -xem.mp4) ----------
// ev_luot.video_url = "r2:ev/<job>.mp4" → khi trả cho trang web thì đổi thành link tạm có chữ ký (6 giờ).
const R2_ACC = (Deno.env.get("R2_ACCOUNT_ID") || "").trim(), R2_BUCKET = (Deno.env.get("R2_BUCKET") || "hoavinhdangbai").trim();
const r2 = new AwsClient({ accessKeyId: (Deno.env.get("R2_ACCESS_KEY_ID") || "x").trim(), secretAccessKey: (Deno.env.get("R2_SECRET_ACCESS_KEY") || "x").trim(), service: "s3", region: "auto" });
const urlR2 = (khoa: string) => `https://${R2_ACC}.r2.cloudflarestorage.com/${R2_BUCKET}/${khoa.split("/").map(encodeURIComponent).join("/")}`;
async function kyR2(khoa: string, method = "GET", giay = 6 * 3600) {
  const u = new URL(urlR2(khoa)); u.searchParams.set("X-Amz-Expires", String(giay));
  return (await r2.sign(new Request(u, { method }), { aws: { signQuery: true } })).url;
}
async function coR2(khoa: string) {
  if (!R2_ACC) return false;
  try { const r = await r2.fetch(urlR2(khoa), { method: "HEAD" }); return r.ok; } catch { return false; }
}
// 22/12/2026: hẹn đăng xa hơn 3 ngày → chép sang "hen/" (R2 giữ 10 ngày; "ev/" vẫn tự xoá sau 3 ngày)
const HEN_TOI_DA = 7; // LUẬT 22/12: đặt lịch trước tối đa 7 ngày
async function chepR2(tu: string, den: string) {
  const r = await r2.fetch(urlR2(den), { method: "PUT", headers: { "x-amz-copy-source": `/${R2_BUCKET}/${tu.split("/").map(encodeURIComponent).join("/")}` } });
  const t = await r.text(); // S3 có thể trả 200 kèm <Error> trong thân
  return r.ok && !t.includes("<Error>") && await coR2(den);
}
const laR2v = (v: any) => typeof v === "string" && v.startsWith("r2:");
async function moJob(job: any) { // đổi "r2:..." thành link tạm cho trang web
  if (!job || !laR2v(job.video_url)) return job;
  const k = String(job.video_url).slice(3);
  return { ...job, video_url: await kyR2(k), xem_url: await kyR2(k.replace(/\.mp4$/, "-xem.mp4")), bia_url: await kyR2(k.replace(/\.mp4$/, "-bia.jpg")) };
}
const DRIVE = /^https:\/\/(drive|docs)\.google\.com\/[\w\-/?=&.%]+$/;

async function videoUrl(jobId: string): Promise<string | null> {
  if (await coR2(`ev/${jobId}.mp4`)) return `r2:ev/${jobId}.mp4`;
  const r = await gh("/releases/tags/videos");
  if (!r.ok) return null;
  const rel = await r.json();
  const a = (rel.assets || []).find((x: any) => x.name === `${jobId}.mp4`);
  return a ? a.browser_download_url : null;
}

function mapSteps(steps: any[]) {
  const st = (s: any) => s.status !== "completed" ? (s.status === "in_progress" ? "run" : "wait")
    : s.conclusion === "success" ? "done" : s.conclusion === "skipped" ? "wait" : "error";
  // Bước chuẩn bị bị bỏ qua (vd: mô hình AI đã có trong bộ nhớ đệm) tính là xong, để không quay mãi
  const prep = steps.filter((s) => /^(Chuẩn bị|Set up job)/.test(s.name))
    .map((s) => s.status === "completed" && s.conclusion === "skipped" ? "done" : st(s));
  const prepState = !prep.length ? "wait" : prep.includes("error") ? "error"
    : prep.every((x) => x === "done") ? "done" : prep.some((x) => x !== "wait") ? "run" : "wait";
  return [{ name: "Chuẩn bị máy edit", state: prepState },
    ...steps.filter((s) => /^\d\./.test(s.name)).map((s) => ({ name: s.name.replace(/^\d\.\s*/, ""), state: st(s) }))];
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS });
  try {
    const jwt = (req.headers.get("x-hv-token") || req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "").trim();
    const { data: u, error: ue } = await admin.auth.getUser(jwt);
    if (ue || !u?.user) throw new HttpError(401, "Phiên Hoa Vinh City đã hết, bạn mở lại app Hoa Vinh City nha.");
    const { data: nd } = await admin.from("nguoi_dung").select("ho_ten,trang_thai,vai_tro").eq("id", u.user.id).maybeSingle();
    if (!nd || nd.trang_thai !== "hoat_dong") throw new HttpError(403, "Tài khoản Hoa Vinh City chưa hoạt động.");
    const { data: me } = await admin.from("ev_ho_so").select("*").eq("id", u.user.id).maybeSingle();
    if (!me || !me.active) throw new HttpError(403, "Edit video đang khoá, chưa được mở cho tài khoản này.");
    const khach = nd.vai_tro === "khach";
    me.khach = khach;
    const toiDa = await toiDaNgay(me.id, khach);
    const isAdmin = me.role === "admin" && !khach;
    const body = await req.json().catch(() => ({}));
    const action = body.action as string;
    const needAdmin = () => { if (!isAdmin) throw new HttpError(403, "Chỉ Admin mới làm được việc này."); };

    switch (action) {
      case "me": {
        await admin.from("ev_ho_so").update({ last_login: new Date().toISOString() }).eq("id", me.id);
        return json({ profile: { ...me, approved: true }, github_ready: !!(await setting("github_token")),
          han_muc: toiDa ? await hanMuc(me.id, toiDa) : null, con_cho: await conCho(me.id), khao_sat: await khaoSat(me, nd.vai_tro),
          hv: true, session_claimed: true, other_device: false, same_browser: false });
      }
      case "claim":
      case "logout":
        return json({ ok: true });

      case "skill_delete": {
        // Xoá skill ZIP khỏi kho Supabase khi người dùng bấm ✕ trên web.
        const hash = String(body.hash || "");
        const name = String(body.name || "").trim().slice(0, 80);
        const rows: any[] = [];
        if (/^[0-9a-f]{16,64}$/.test(hash)) {
          let q = admin.from("ev_skill").select("hash").eq("hash", hash);
          if (me.role !== "admin") q = q.eq("owner", me.id);
          rows.push(...((await q).data || []));
        }
        if (name) {
          const { data } = await admin.from("ev_skill").select("hash")
            .ilike("name", name.replace(/[%_\\]/g, "\\$&")).eq("owner", me.id);
          rows.push(...(data || []));
        }
        const drop = [...new Set(rows.map((x: any) => x.hash))];
        if (drop.length) {
          const rm = await admin.storage.from("ev-skills").remove(drop.map((h) => `${h}.zip`));
          if (rm.error) throw new HttpError(500, "Không xoá được tệp skill: " + rm.error.message);
          await admin.from("ev_skill").delete().in("hash", drop);
        }
        return json({ ok: true, removed: drop.length });
      }

      case "skill_upload": {
        const hash = String(body.hash || "");
        if (!/^[0-9a-f]{16,64}$/.test(hash)) throw new HttpError(400, "Mã skill không hợp lệ.");
        if (Number(body.size) > 50 * 1024 * 1024) throw new HttpError(400, "Skill quá 50MB.");
        const path = `${hash}.zip`;
        const name = String(body.name || "Skill").trim().slice(0, 80) || "Skill";
        // Skill trùng tên: bản mới thay bản cũ (xoá tệp cũ khỏi kho).
        const { data: same } = await admin.from("ev_skill").select("hash")
          .ilike("name", name.replace(/[%_\\]/g, "\\$&")).eq("owner", me.id).neq("hash", hash);
        // Dọn skill không ai dùng hơn 60 ngày cho kho luôn gọn.
        const old = new Date(Date.now() - 60 * 86400e3).toISOString();
        const { data: stale } = await admin.from("ev_skill").select("hash").lt("last_used", old).neq("hash", hash);
        const drop = [...new Set([...(same || []), ...(stale || [])].map((x: any) => x.hash))];
        if (drop.length) {
          await admin.storage.from("ev-skills").remove(drop.map((h) => `${h}.zip`));
          await admin.from("ev_skill").delete().in("hash", drop);
        }
        await admin.from("ev_skill").upsert({ hash, name, owner: me.id, size: Number(body.size) || null,
          last_used: new Date().toISOString() });
        const ls = await admin.storage.from("ev-skills").list("", { search: hash, limit: 5 });
        if ((ls.data || []).some((f: any) => f.name === path)) return json({ exists: true, path, replaced: drop.length });
        const up = await admin.storage.from("ev-skills").createSignedUploadUrl(path, { upsert: true });
        if (up.error || !up.data) throw new HttpError(500, "Không tạo được chỗ tải skill: " + (up.error?.message || ""));
        return json({ exists: false, path, token: up.data.token, replaced: drop.length });
      }

      case "dispatch": {
        if (await conCho(me.id)) throw new HttpError(429, CHUA_MO);
        const ks = await khaoSat(me, nd.vai_tro);
        if (ks && !ks.du) throw new HttpError(429, ks.bao);
        const url = String(body.drive_url || "").trim();
        if (!DRIVE.test(url)) throw new HttpError(400, "Link Google Drive không hợp lệ.");
        if (toiDa) { const h = await hanMuc(me.id, toiDa); if (h.het) throw new HttpError(429, h.bao); }
        const builtin = (Array.isArray(body.builtin) ? body.builtin : []).map(String).slice(0, 8);
        const zips: { path?: string; url?: string; hash?: string; drive?: string; name: string }[] = [];
        for (const s of (Array.isArray(body.skills) ? body.skills : []).slice(0, 8)) {
          if (s.drive) {
            // Skill lấy từ link Google Drive: máy edit tự tải bản mới nhất.
            const d = String(s.drive).trim();
            if (!DRIVE.test(d) || /\/folders\//.test(d)) throw new HttpError(400, `Link Drive của skill "${s.name}" chưa đúng.`);
            zips.push({ drive: d, name: String(s.name || "Skill").slice(0, 80) });
            continue;
          }
          if (s.hash) {
            // Skill lớn: đã tải thẳng lên kho Supabase, đưa máy edit link tải tạm (2 giờ).
            const hash = String(s.hash);
            if (!/^[0-9a-f]{16,64}$/.test(hash)) throw new HttpError(400, "Mã skill không hợp lệ.");
            const sg = await admin.storage.from("ev-skills").createSignedUrl(`${hash}.zip`, 7200);
            if (sg.error || !sg.data?.signedUrl) throw new HttpError(400, `Skill "${s.name}" chưa tải lên xong, bạn bấm lại nha.`);
            await admin.from("ev_skill").update({ last_used: new Date().toISOString() }).eq("hash", hash);
            zips.push({ url: sg.data.signedUrl, hash, name: String(s.name || "Skill").slice(0, 80) });
            continue;
          }
          const b64 = String(s.b64 || "");
          if (b64.length > 28_000_000) throw new HttpError(400, `Skill "${s.name}" quá lớn.`);
          const raw = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
          const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", raw)))
            .map((x) => x.toString(16).padStart(2, "0")).join("").slice(0, 16);
          const path = `skills/${hash}.zip`;
          const ex = await gh(`/contents/${path}`);
          if (ex.status === 404) {
            const put = await gh(`/contents/${path}`, { method: "PUT",
              body: JSON.stringify({ message: `Thêm skill ${s.name}`, content: b64 }) });
            if (!put.ok) throw new HttpError(502, `Không lưu được skill "${s.name}" lên GitHub.`);
          }
          zips.push({ path, name: String(s.name || "Skill").slice(0, 80) });
        }
        const jobId = "edit-" + new Date().toISOString().replace(/[-:T]/g, "").slice(0, 12) + "-" +
          crypto.randomUUID().slice(0, 5);
        const luot = { id: jobId, user_id: me.id, drive_url: url, skills: [...builtin, ...zips.map((z) => z.name)], status: "queued" };
        const boLuot = () => admin.from("ev_luot").delete().eq("id", jobId);
        if (toiDa) {
          // Giữ chỗ trước khi gọi máy edit, để bấm 2 máy / 2 lần cùng lúc cũng không vượt số lượt
          const { error } = await admin.from("ev_luot").insert(luot);
          if (error) throw new HttpError(500, "Chưa tạo được lượt edit: " + error.message);
          if ((await luotKhach(me.id, toiDa)).findIndex((x: any) => x.id === jobId) >= toiDa) {
            await boLuot();
            throw new HttpError(429, DU_LUOT(toiDa));
          }
        }
        const r = await gh(`/actions/workflows/${WORKFLOW}/dispatches`, { method: "POST", body: JSON.stringify({
          ref: "main", return_run_details: true,
          inputs: { job_id: jobId, drive_url: url, builtin: JSON.stringify(builtin), skills: JSON.stringify(zips) },
        }) }).catch(async (e) => { if (toiDa) await boLuot(); throw e; });
        if (!r.ok && r.status !== 204) {
          if (toiDa) await boLuot();
          const j = await r.json().catch(() => ({}));
          throw new HttpError(502, "Không gọi được máy edit: " + (j.message || r.status));
        }
        const runId = r.status === 200 ? ((await r.json().catch(() => ({}))).workflow_run_id ?? null) : null;
        if (toiDa) await admin.from("ev_luot").update({ run_id: runId }).eq("id", jobId);
        else await admin.from("ev_luot").insert({ ...luot, run_id: runId });
        return json({ job_id: jobId, run_id: runId, han_muc: toiDa ? await hanMuc(me.id, toiDa) : null });
      }

      case "status": {
        const { data: job } = await admin.from("ev_luot").select("*").eq("id", String(body.job_id)).maybeSingle();
        if (!job || (job.user_id !== me.id && !isAdmin)) throw new HttpError(404, "Không tìm thấy lượt edit này.");
        let runId = job.run_id;
        if (!runId) {
          const lr = await (await gh(`/actions/workflows/${WORKFLOW}/runs?event=workflow_dispatch&per_page=30`)).json();
          const run = (lr.workflow_runs || []).find((x: any) => x.display_title === job.id);
          if (run) { runId = run.id; await admin.from("ev_luot").update({ run_id: runId }).eq("id", job.id); }
        }
        if (!runId) return json({ job, run: null, steps: [], error: "" });
        const run = await (await gh(`/actions/runs/${runId}`)).json();
        const jobs = await (await gh(`/actions/runs/${runId}/jobs`)).json();
        const j0 = jobs.jobs?.[0];
        const steps = mapSteps(j0?.steps || []);
        let error = "", video: string | null = job.video_url;
        let status = run.status === "completed" ? (run.conclusion === "success" ? "done" : "error") : "running";
        if (status === "error") {
          error = run.conclusion === "cancelled" ? "Đã huỷ." : "Edit bị lỗi.";
          try {
            const an = await (await gh(`${j0.check_run_url}/annotations`)).json();
            const m = (an || []).filter((a: any) => a.annotation_level === "failure" &&
              !/Process completed with exit code/.test(a.message)).map((a: any) => a.message);
            if (m.length) error = m.join("\n");
          } catch (_) { /* bỏ qua */ }
        }
        if (status === "done" && !video) video = await videoUrl(job.id);
        if (status !== job.status || video !== job.video_url) {
          await admin.from("ev_luot").update({ status, video_url: video }).eq("id", job.id);
        }
        return json({
          job: await moJob({ ...job, status, video_url: video }),
          run: { status: run.status, conclusion: run.conclusion, started: run.run_started_at,
            updated: run.updated_at, html_url: isAdmin ? run.html_url : null },
          steps, error, han_muc: toiDa && job.user_id === me.id && run.status === "completed" ? await hanMuc(me.id, toiDa) : null,
        });
      }

      case "my_jobs": {
        const { data } = await admin.from("ev_luot").select("id,status,video_url,skills,created_at")
          .eq("user_id", me.id).order("created_at", { ascending: false }).limit(10);
        return json({ jobs: await Promise.all((data || []).map(moJob)) });
      }

      // ---------- Admin ----------
      case "admin_users": {
        needAdmin();
        const { data: users } = await admin.from("ev_ho_so").select("*").order("created_at");
        const { data: js } = await admin.from("ev_luot").select("user_id");
        const { data: dd } = await admin.from("ev_cai_dat").select("key").like("key", "duoc_dang:%").eq("value", "1");
        const dang = new Set((dd || []).map((x: any) => String(x.key).slice(10)));
        const { data: kh } = await admin.from("nguoi_dung").select("id").eq("vai_tro", "khach");
        const laKhach = new Set((kh || []).map((x: any) => x.id));
        const count: Record<string, number> = {};
        (js || []).forEach((x: any) => { count[x.user_id] = (count[x.user_id] || 0) + 1; });
        return json({ users: (users || []).map((x: any) =>
          ({ ...x, approved: true, logged_in: false, jobs: count[x.id] || 0, khach: laKhach.has(x.id), duoc_dang: !laKhach.has(x.id) && (x.role === "admin" || dang.has(x.id)) })) });
      }
      case "admin_approve":
      case "admin_reset":
        needAdmin();
        return json({ ok: true });
      case "admin_add": {
        // Mở Edit video cho một anh em đã có tài khoản Hoa Vinh City (theo Gmail)
        needAdmin();
        const email = String(body.email || "").trim().toLowerCase();
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new HttpError(400, "Gmail không hợp lệ.");
        const { data: p } = await admin.from("nguoi_dung").select("id,ho_ten,gmail,trang_thai").ilike("gmail", email).maybeSingle();
        if (!p) throw new HttpError(404, "Gmail này chưa có tài khoản Hoa Vinh City.");
        const role = body.role === "admin" ? "admin" : "user";
        const { error } = await admin.from("ev_ho_so").upsert({ id: p.id, email, role, active: true,
          display_name: String(body.display_name || p.ho_ten || "").slice(0, 60) || null });
        if (error) throw new HttpError(500, error.message);
        return json({ ok: true, name: p.ho_ten });
      }
      case "admin_update": {
        needAdmin();
        const id = String(body.id);
        if (id === me.id && (body.role !== undefined || body.active !== undefined)) throw new HttpError(400, "Không tự đổi quyền hay khoá chính mình được.");
        const patch: Record<string, unknown> = {};
        if (body.role === "admin" || body.role === "user") patch.role = body.role;
        if (typeof body.active === "boolean") patch.active = body.active;
        if (typeof body.display_name === "string") patch.display_name = body.display_name.slice(0, 60);
        if (Object.keys(patch).length) {
          const { error } = await admin.from("ev_ho_so").update(patch).eq("id", id);
          if (error) throw new HttpError(500, error.message);
        }
        if (typeof body.duoc_dang === "boolean") {
          const { data: p } = await admin.from("ev_ho_so").select("id").eq("id", id).maybeSingle();
          if (!p) throw new HttpError(404, "Không tìm thấy người này.");
          const { error } = await admin.from("ev_cai_dat").upsert({ key: "duoc_dang:" + p.id, value: body.duoc_dang ? "1" : "0", updated_at: new Date().toISOString() });
          if (error) throw new HttpError(500, error.message);
        }
        return json({ ok: true });
      }
      case "admin_delete": {
        // Chỉ bỏ quyền Edit video, KHÔNG xoá tài khoản Hoa Vinh City
        needAdmin();
        const id = String(body.id);
        if (id === me.id) throw new HttpError(400, "Không tự xoá chính mình được.");
        const { error } = await admin.from("ev_ho_so").delete().eq("id", id);
        if (error) throw new HttpError(500, error.message);
        await admin.from("ev_cai_dat").delete().eq("key", "duoc_dang:" + id);
        return json({ ok: true });
      }
      case "admin_settings": {
        needAdmin();
        if (typeof body.github_token === "string" && body.github_token.trim()) {
          const token = body.github_token.trim();
          const repo = (await setting("github_repo")) || DEFAULT_REPO;
          const t = await fetch(`https://api.github.com/repos/${repo}`, { headers: {
            Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "User-Agent": "studio-edit-video" } });
          const tj = await t.json().catch(() => ({}));
          if (!t.ok || (tj.permissions && !tj.permissions.push)) throw new HttpError(400, "Mã GitHub không đúng hoặc thiếu quyền ghi vào kho.");
          await admin.from("ev_cai_dat").upsert({ key: "github_token", value: token, updated_at: new Date().toISOString() });
        }
        return json({ github_ready: !!(await setting("github_token")),
          repo: (await setting("github_repo")) || DEFAULT_REPO });
      }
      // ---------- Đăng lên mạng xã hội (dùng robot đăng bài sẵn có của Hoa Vinh City) ----------
      case "mxh_kenh": {
        if (!(await duocDang(me))) return json({ duoc_dang: false, kenh: [] });
        const { data } = await admin.from("kenh_mxh").select("id,nen_tang,ten_kenh,trang_thai")
          .eq("chu_so_huu_id", me.id).in("nen_tang", MXH).order("id");
        return json({ duoc_dang: true, kenh: data || [], gio_dang: await setting("gio_dang:" + me.id) });
      }

      case "dang_mxh": {
        if (!(await duocDang(me))) throw new HttpError(403, CHUA_DUOC_DANG);
        const { data: job } = await admin.from("ev_luot").select("*").eq("id", String(body.job_id)).maybeSingle();
        if (!job || job.user_id !== me.id) throw new HttpError(404, "Không tìm thấy video này.");
        if (job.status !== "done" || !job.video_url) throw new HttpError(400, "Video chưa edit xong.");
        if (laR2v(job.video_url) && !(await coR2(String(job.video_url).slice(3)))) throw new HttpError(400, "Video này đã đăng xong và được xoá khỏi kho tạm rồi, bạn edit lại video nếu muốn đăng thêm nha.");
        const noiDung = String(body.noi_dung || "").trim().slice(0, 4900);
        if (!noiDung) throw new HttpError(400, "Bạn viết vài dòng nội dung cho bài đăng nha.");
        const ids = (Array.isArray(body.kenh_ids) ? body.kenh_ids : []).map(Number).filter(Boolean);
        if (!ids.length) throw new HttpError(400, "Chọn ít nhất 1 kênh để đăng nha.");
        const { data: kenh } = await admin.from("kenh_mxh").select("id,nen_tang,trang_thai,chu_so_huu_id").in("id", ids);
        const ok = (kenh || []).filter((k: any) => k.chu_so_huu_id === me.id && MXH.includes(k.nen_tang));
        if (ok.length !== ids.length) throw new HttpError(403, "Có kênh không phải của bạn.");
        const hong = ok.find((k: any) => k.trang_thai !== "hoat_dong");
        if (hong) throw new HttpError(400, "Có kênh cần kết nối lại trong app Hoa Vinh City (Kết nối mạng xã hội).");
        let hen = body.hen_gio ? Date.parse(String(body.hen_gio)) : Date.now();
        if (!Number.isFinite(hen) || hen < Date.now()) hen = Date.now();
        const gioVN = (t: number) => new Date(t).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
        if (hen > Date.now() + (HEN_TOI_DA + 1) * 86400e3) throw new HttpError(400, `Chỉ hẹn được tối đa ${HEN_TOI_DA} ngày tới thôi nha.`);
        // kho tạm giữ video 3 ngày → hẹn xa hơn thì chép video sang chỗ giữ lâu (hen/)
        const han = Date.parse(job.created_at) + 3 * 86400e3 - 2 * 3600e3;
        let r2v = laR2v(job.video_url) ? String(job.video_url).slice(3) : "";
        if (hen > han) {
          if (!r2v) throw new HttpError(400, "Video cũ này chỉ giữ 3 ngày, bạn chọn giờ đăng sớm hơn " + gioVN(han) + " nha.");
          const xa = r2v.replace(/^ev\//, "hen/");
          if (!(await chepR2(r2v, xa))) throw new HttpError(502, "Chưa cất được video để hẹn ngày xa, bạn bấm lại lần nữa nha.");
          const biaCu = r2v.replace(/\.mp4$/, "-bia.jpg");
          if (body.bia === "tu_dong" && await coR2(biaCu)) await chepR2(biaCu, xa.replace(/\.mp4$/, "-bia.jpg"));
          r2v = xa;
        }
        const henIso = new Date(hen).toISOString();
        const { data: bai, error: be } = await admin.from("bai_dang").insert({ tac_gia_id: me.id, loai: "video", noi_dung: noiDung,
          nguon: "edit_video:" + job.id, trang_thai: "da_hen", hen_gio: henIso, nguoi_duyet_id: me.id }).select("id").single();
        if (be || !bai) throw new HttpError(500, "Không tạo được bài đăng: " + (be?.message || ""));
        await admin.from("media").insert({ bai_dang_id: bai.id, loai: "video", thu_tu: 0, noi_luu: r2v ? "storage" : "url", duong_dan: r2v ? r2v + "#r2" : job.video_url });
        // ảnh bìa: "tu_dong" = ảnh máy edit xuất sẵn (<job>-bia.jpg); hoặc ảnh anh em tải lên kho dang-bai
        let bia = "";
        if (body.bia === "tu_dong" && r2v) {
          const kb = r2v.replace(/\.mp4$/, "-bia.jpg");
          if (await coR2(kb)) bia = kb + "#r2";
        } else if (body.bia === "tu_dong") {
          const u = String(job.video_url).replace(/\.mp4$/i, "-bia.jpg");
          const h = await fetch(u, { method: "HEAD" }).catch(() => null);
          if (h?.ok) bia = u;
        } else if (typeof body.bia === "string" && body.bia.startsWith(me.id + "/ev-bia-")) bia = body.bia;
        if (bia) await admin.from("media").insert({ bai_dang_id: bai.id, loai: "bia", thu_tu: 1, noi_luu: bia.startsWith("https://") ? "url" : "storage", duong_dan: bia });
        const vt = body.vi_tri && /^\d{5,25}$/.test(String(body.vi_tri.id || "")) ? body.vi_tri : null;
        if (vt) await admin.from("media").insert({ bai_dang_id: bai.id, loai: "vi_tri", thu_tu: 2, noi_luu: "meta",
          duong_dan: String(vt.id) + "|" + String(vt.name || "").slice(0, 120) });
        await admin.from("dang_len_kenh").insert(ok.map((k: any) => ({ bai_dang_id: bai.id, kenh_id: k.id, hen_gio: henIso, trang_thai: "cho" })));
        if (typeof body.gio_dang === "string" && /^\d{2}:\d{2}$/.test(body.gio_dang)) {
          await admin.from("ev_cai_dat").upsert({ key: "gio_dang:" + me.id, value: body.gio_dang, updated_at: new Date().toISOString() });
        }
        // đăng ngay → gọi robot luôn (không chờ lượt 5 phút)
        if (hen <= Date.now() + 60e3) {
          const p = fetch(`${Deno.env.get("SUPABASE_URL")}/functions/v1/mxh-dang-bai`, { method: "POST",
            headers: { Authorization: "Bearer " + jwt, "Content-Type": "application/json" }, body: JSON.stringify({ bai_dang_id: bai.id }) }).catch(() => 0);
          // @ts-ignore EdgeRuntime có trên Supabase
          if (typeof EdgeRuntime !== "undefined") EdgeRuntime.waitUntil(p);
        }
        return json({ ok: true, bai_dang_id: bai.id, hen_gio: henIso });
      }

      case "dang_mxh_ds": {
        const { data: bais } = await admin.from("bai_dang").select("id,hen_gio,tao_luc")
          .eq("tac_gia_id", me.id).eq("nguon", "edit_video:" + String(body.job_id)).order("id", { ascending: false }).limit(5);
        const out: any[] = [];
        for (const b of bais || []) {
          const { data: l } = await admin.from("dang_len_kenh").select("id,trang_thai,link_bai,loi_gan_nhat,hen_gio,kenh_mxh(nen_tang,ten_kenh)")
            .eq("bai_dang_id", b.id).order("id");
          out.push({ ...b, kenh: l || [] });
        }
        return json({ bai: out });
      }

      case "huy_dang_mxh": {
        const { data: b } = await admin.from("bai_dang").select("id,tac_gia_id").eq("id", Number(body.bai_dang_id)).maybeSingle();
        if (!b || b.tac_gia_id !== me.id) throw new HttpError(404, "Không tìm thấy bài này.");
        await admin.from("dang_len_kenh").update({ trang_thai: "huy" }).eq("bai_dang_id", b.id).in("trang_thai", ["cho", "loi"]);
        await admin.from("bai_dang").update({ trang_thai: "huy" }).eq("id", b.id);
        // chưa kênh nào đăng → giữ video trong kho để hẹn lại ngày khác (R2 tự xoá theo hạn), robot không xoá liền
        const { data: con } = await admin.from("dang_len_kenh").select("id").eq("bai_dang_id", b.id).neq("trang_thai", "huy").limit(1);
        if (con && !con.length) await admin.from("media").update({ noi_luu: "da_huy" }).eq("bai_dang_id", b.id).in("loai", ["video", "bia"]).eq("noi_luu", "storage");
        return json({ ok: true });
      }

      case "bia_tai_len": {
        // chỗ tải ảnh bìa riêng (ảnh từ điện thoại) vào kho dang-bai của robot đăng bài
        const path = `${me.id}/ev-bia-${Date.now()}.jpg`;
        const up = await admin.storage.from("dang-bai").createSignedUploadUrl(path);
        if (up.error || !up.data) throw new HttpError(500, "Không tạo được chỗ tải ảnh bìa: " + (up.error?.message || ""));
        return json({ path, token: up.data.token });
      }

      case "tim_vi_tri": {
        // tìm địa điểm (Trang địa điểm của Facebook) bằng chìa của chính kênh Facebook / Instagram người dùng
        const q = String(body.q || "").trim().slice(0, 80);
        if (!q) throw new HttpError(400, "Gõ tên địa điểm cần tìm nha.");
        const { data: ks } = await admin.from("kenh_mxh").select("id,nen_tang").eq("chu_so_huu_id", me.id)
          .in("nen_tang", ["facebook_page", "instagram"]).eq("trang_thai", "hoat_dong");
        let loi = "Bạn cần kết nối Facebook hoặc Instagram trong app Hoa Vinh City trước nha.";
        for (const k of ks || []) {
          const { data: ck } = await admin.from("mxh_chia_khoa").select("access_token").eq("kenh_id", k.id).maybeSingle();
          if (!ck?.access_token) continue;
          const r = await fetch("https://graph.facebook.com/v21.0/pages/search?" + new URLSearchParams({
            q, fields: "id,name,location{city,street,country}", limit: "15", access_token: ck.access_token }));
          const j = await r.json().catch(() => ({}));
          if (Array.isArray(j.data)) {
            const ds = j.data.filter((x: any) => x.location).map((x: any) => ({ id: x.id, name: x.name,
              dia_chi: [x.location?.street, x.location?.city, x.location?.country].filter(Boolean).join(", ") }));
            return json({ ket_qua: ds });
          }
          loi = "Meta chưa cho tìm địa điểm: " + (j.error?.message || r.status);
        }
        throw new HttpError(400, loi);
      }

      case "da_dang_ds": {
        // khung "Đã đăng": mọi bài Edit Video của người dùng có giờ đăng trong khoảng ngày đang xem
        const tu = new Date(String(body.tu || "")), den = new Date(String(body.den || ""));
        if (isNaN(+tu) || isNaN(+den) || +den - +tu > 8 * 86400e3) throw new HttpError(400, "Ngày không hợp lệ.");
        const { data: bais } = await admin.from("bai_dang").select("id,hen_gio,noi_dung,nguon,trang_thai")
          .eq("tac_gia_id", me.id).like("nguon", "edit_video:%").gte("hen_gio", tu.toISOString()).lt("hen_gio", den.toISOString())
          .order("hen_gio", { ascending: false }).limit(60);
        const ids = (bais || []).map((b: any) => b.id);
        const [{ data: ls }, { data: md }] = ids.length ? await Promise.all([
          admin.from("dang_len_kenh").select("bai_dang_id,trang_thai,link_bai,loi_gan_nhat,dang_luc,kenh_mxh(nen_tang,ten_kenh)").in("bai_dang_id", ids).order("id"),
          admin.from("media").select("bai_dang_id,loai,noi_luu,duong_dan").in("bai_dang_id", ids).in("loai", ["video", "bia", "vi_tri"]),
        ]) : [{ data: [] }, { data: [] }];
        const out = [];
        for (const b of bais || []) {
          const m = (md || []).filter((x: any) => x.bai_dang_id === b.id);
          const bia = m.find((x: any) => x.loai === "bia");
          let anh = "";
          if (bia?.noi_luu === "url") anh = bia.duong_dan;
          else if (bia?.noi_luu === "storage" && String(bia.duong_dan).endsWith("#r2")) anh = await kyR2(String(bia.duong_dan).slice(0, -3), "GET", 3600);
          else if (bia?.noi_luu === "storage") anh = (await admin.storage.from("dang-bai").createSignedUrl(bia.duong_dan, 3600)).data?.signedUrl || "";
          out.push({ id: b.id, hen_gio: b.hen_gio, noi_dung: String(b.noi_dung || "").slice(0, 200), job_id: String(b.nguon).slice(11),
            video: await (async () => { const v = m.find((x: any) => x.loai === "video"); const d = String(v?.duong_dan || "");
              return d.endsWith("#r2") ? (v.noi_luu === "storage" ? await kyR2(d.slice(0, -3), "GET", 3600) : "") : d; })(), anh,
            vi_tri: String(m.find((x: any) => x.loai === "vi_tri")?.duong_dan || "").split("|")[1] || "",
            kenh: (ls || []).filter((x: any) => x.bai_dang_id === b.id).map(({ bai_dang_id, ...x }: any) => x) });
        }
        return json({ bai: out });
      }

      default:
        throw new HttpError(400, "Yêu cầu không hợp lệ.");
    }
  } catch (e) {
    const status = e instanceof HttpError ? e.status : 500;
    return json({ error: e instanceof Error ? e.message : String(e) }, status);
  }
});
