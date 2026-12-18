// Máy chủ nhỏ của Hoa Vinh Edit Video: kiểm tra đăng nhập + vai trò,
// giữ kín mã GitHub, gọi máy edit (GitHub Actions) thay cho người dùng.
import { createClient } from "npm:@supabase/supabase-js@2";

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

// Vào thẳng từ app Hoa Vinh City (18/12, Di): web chạy trong khung của app, gửi kèm phiên đăng nhập
// Hoa Vinh City (x-hv-token). Máy chủ hỏi lại Supabase Hoa Vinh City xem phiên có thật không, rồi chỉ
// cho các tài khoản Hoa Vinh City được mở (HV_EDIT_MO) vào, không cần đăng nhập/đăng ký riêng nữa.
const HV_URL = "https://tvyitklexxtcbjyzjifp.supabase.co";
const HV_KEY = "sb_publishable_0sg-ypz1pOpBlouvkg-XqA_kB6WHKzv"; // khoá công khai của app Hoa Vinh City
const HV_EDIT_MO = new Set((Deno.env.get("HV_EDIT_MO") ||
  "8e13f2c3-23bf-41a1-bb4b-2a77fbe9e406,304e6d1f-0534-4613-9a90-a4e9ffe8508b") // Trợ lý Di, CTV Em Di
  .split(",").map((x) => x.trim()).filter(Boolean));

class HttpError extends Error {
  constructor(public status: number, msg: string) { super(msg); }
}
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { ...CORS, "Content-Type": "application/json" } });

async function setting(key: string): Promise<string | null> {
  const { data } = await admin.from("app_settings").select("value").eq("key", key).maybeSingle();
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

function sessionId(jwt: string): string {
  try {
    const b = jwt.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(b + "===".slice((b.length + 3) % 4))).session_id || "";
  } catch (_) { return ""; }
}

const DRIVE = /^https:\/\/(drive|docs)\.google\.com\/[\w\-/?=&.%]+$/;

async function videoUrl(jobId: string): Promise<string | null> {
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
    const jwt = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
    const hvTok = (req.headers.get("x-hv-token") || "").trim();
    let me: any = null;
    let u: any = null;
    if (hvTok) {
      const r = await fetch(HV_URL + "/auth/v1/user", { headers: { apikey: HV_KEY, Authorization: "Bearer " + hvTok } });
      const hv = r.ok ? await r.json().catch(() => null) : null;
      if (!hv?.id) throw new HttpError(401, "Phiên Hoa Vinh City đã hết, bạn mở lại app Hoa Vinh City nha.");
      if (!HV_EDIT_MO.has(String(hv.id))) throw new HttpError(403, "Edit video đang khoá, chưa được mở cho tài khoản này.");
      const email = String(hv.email || "").toLowerCase();
      if (!email) throw new HttpError(403, "Tài khoản Hoa Vinh City chưa có Gmail.");
      ({ data: me } = await admin.from("profiles").select("*").eq("email", email).maybeSingle());
      if (!me) {
        // Lần đầu vào từ Hoa Vinh City: tạo sẵn tài khoản Edit video (đã duyệt) theo Gmail Hoa Vinh City.
        let id: string | null = null;
        const c = await admin.auth.admin.createUser({ email, email_confirm: true });
        if (c.data?.user) id = c.data.user.id;
        else {
          for (let page = 1; page <= 20 && !id; page++) {
            const l = await admin.auth.admin.listUsers({ page, perPage: 200 });
            const f = l.data?.users?.find((x) => (x.email || "").toLowerCase() === email);
            if (f) id = f.id;
            if (!l.data?.users?.length || l.data.users.length < 200) break;
          }
        }
        if (!id) throw new HttpError(500, "Không tạo được tài khoản Edit video.");
        const name = String(hv.user_metadata?.ho_ten || hv.user_metadata?.name || hv.user_metadata?.display_name || "").trim().slice(0, 60) || null;
        const ins = await admin.from("profiles").upsert({ id, email, role: "user", active: true, approved: true, display_name: name })
          .select("*").single();
        if (ins.error) throw new HttpError(500, ins.error.message);
        me = ins.data;
      }
      if (!me.approved) { await admin.from("profiles").update({ approved: true }).eq("id", me.id); me.approved = true; }
    } else {
    ({ data: u } = await admin.auth.getUser(jwt).then((r) => (r.error ? { data: null } : r)));
    if (!u?.user) throw new HttpError(401, "Phiên đăng nhập đã hết, bạn đăng nhập lại nha.");
    ({ data: me } = await admin.from("profiles").select("*").eq("id", u.user.id).maybeSingle());
    if (!me) {
      // Anh em tự đăng ký bằng Gmail: lần đầu vào thì tạo hồ sơ "Người dùng".
      const email = (u.user.email || "").toLowerCase();
      if (!email.endsWith("@gmail.com")) throw new HttpError(403, "Chỉ đăng ký được bằng Gmail (@gmail.com).");
      const name = String(u.user.user_metadata?.display_name || "").trim().slice(0, 60) || null;
      const ins = await admin.from("profiles").upsert({ id: u.user.id, email, role: "user", active: true, approved: false, display_name: name })
        .select("*").single();
      if (ins.error) throw new HttpError(500, ins.error.message);
      me = ins.data;
    }
    }
    if (!me.approved) throw new HttpError(403, "Đăng ký thành công! Tài khoản đang chờ Admin duyệt, bạn quay lại đăng nhập sau nha.");
    if (!me.active) throw new HttpError(403, "Tài khoản đã bị khoá. Liên hệ Admin nha.");
    const isAdmin = me.role === "admin";
    const body = await req.json().catch(() => ({}));
    const action = body.action as string;
    // Vào từ Hoa Vinh City: app Hoa Vinh City đã giữ luật 1 tài khoản 1 thiết bị, ở đây không xét phiên riêng nữa.
    const sid = hvTok ? "hv" : sessionId(jwt);
    const otherDevice = !hvTok && !!me.session_id && me.session_id !== sid;
    // Cùng trình duyệt (mã máy lưu sẵn trên trình duyệt) thì không tính là thiết bị khác.
    const dkey = String(body.device_key || "").slice(0, 64);
    const sameBrowser = otherDevice && !!dkey && me.device_key === dkey;
    // Mỗi Gmail chỉ 1 thiết bị: chỉ máy đã "nhận" phiên mới được dùng web.
    if (!hvTok && !["me", "claim", "logout"].includes(action) && (!sid || me.session_id !== sid)) {
      throw new HttpError(409, "Phiên đăng nhập trên máy này không còn hiệu lực (Admin đã reset hoặc tài khoản đang dùng ở thiết bị khác).");
    }
    const needAdmin = () => { if (!isAdmin) throw new HttpError(403, "Chỉ Admin mới làm được việc này."); };

    switch (action) {
      case "me": {
        const { session_id: _s, device_key: _k, ...pub } = me;
        return json({ profile: pub, github_ready: !!(await setting("github_token")),
          session_claimed: hvTok ? true : !!me.session_id, hv: !!hvTok, other_device: otherDevice && !sameBrowser, same_browser: sameBrowser });
      }

      case "claim": {
        if (hvTok) return json({ ok: true });
        if (!sid) throw new HttpError(400, "Phiên đăng nhập không hợp lệ.");
        if (otherDevice && !sameBrowser && !isAdmin) throw new HttpError(423, `Gmail này đang đăng nhập trên thiết bị khác (${me.device_name || "không rõ"}). Đăng xuất ở máy đó, hoặc nhờ Admin bấm "Reset đăng nhập".`);
        await admin.from("profiles").update({ session_id: sid, device_key: dkey || null,
          device_name: String(body.device || "").slice(0, 60) || null, last_login: new Date().toISOString() }).eq("id", me.id);
        await admin.auth.admin.signOut(jwt, "others").catch(() => {});
        return json({ ok: true });
      }

      case "logout": {
        if (hvTok) return json({ ok: true });
        if (sid && me.session_id === sid) {
          await admin.from("profiles").update({ session_id: null, device_name: null }).eq("id", me.id);
        }
        await admin.auth.admin.signOut(jwt, "local").catch(() => {});
        return json({ ok: true });
      }

      case "skill_delete": {
        // Xoá skill ZIP khỏi kho Supabase khi người dùng bấm ✕ trên web.
        const hash = String(body.hash || "");
        const name = String(body.name || "").trim().slice(0, 80);
        const rows: any[] = [];
        if (/^[0-9a-f]{16,64}$/.test(hash)) {
          let q = admin.from("skill_files").select("hash").eq("hash", hash);
          if (me.role !== "admin") q = q.eq("owner", me.id);
          rows.push(...((await q).data || []));
        }
        if (name) {
          const { data } = await admin.from("skill_files").select("hash")
            .ilike("name", name.replace(/[%_\\]/g, "\\$&")).eq("owner", me.id);
          rows.push(...(data || []));
        }
        const drop = [...new Set(rows.map((x: any) => x.hash))];
        if (drop.length) {
          const rm = await admin.storage.from("skills").remove(drop.map((h) => `${h}.zip`));
          if (rm.error) throw new HttpError(500, "Không xoá được tệp skill: " + rm.error.message);
          await admin.from("skill_files").delete().in("hash", drop);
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
        const { data: same } = await admin.from("skill_files").select("hash")
          .ilike("name", name.replace(/[%_\\]/g, "\\$&")).eq("owner", me.id).neq("hash", hash);
        // Dọn skill không ai dùng hơn 60 ngày cho kho luôn gọn.
        const old = new Date(Date.now() - 60 * 86400e3).toISOString();
        const { data: stale } = await admin.from("skill_files").select("hash").lt("last_used", old).neq("hash", hash);
        const drop = [...new Set([...(same || []), ...(stale || [])].map((x: any) => x.hash))];
        if (drop.length) {
          await admin.storage.from("skills").remove(drop.map((h) => `${h}.zip`));
          await admin.from("skill_files").delete().in("hash", drop);
        }
        await admin.from("skill_files").upsert({ hash, name, owner: me.id, size: Number(body.size) || null,
          last_used: new Date().toISOString() });
        const ls = await admin.storage.from("skills").list("", { search: hash, limit: 5 });
        if ((ls.data || []).some((f: any) => f.name === path)) return json({ exists: true, path, replaced: drop.length });
        const up = await admin.storage.from("skills").createSignedUploadUrl(path, { upsert: true });
        if (up.error || !up.data) throw new HttpError(500, "Không tạo được chỗ tải skill: " + (up.error?.message || ""));
        return json({ exists: false, path, token: up.data.token, replaced: drop.length });
      }

      case "dispatch": {
        const url = String(body.drive_url || "").trim();
        if (!DRIVE.test(url)) throw new HttpError(400, "Link Google Drive không hợp lệ.");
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
            const sg = await admin.storage.from("skills").createSignedUrl(`${hash}.zip`, 7200);
            if (sg.error || !sg.data?.signedUrl) throw new HttpError(400, `Skill "${s.name}" chưa tải lên xong, bạn bấm lại nha.`);
            await admin.from("skill_files").update({ last_used: new Date().toISOString() }).eq("hash", hash);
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
        const r = await gh(`/actions/workflows/${WORKFLOW}/dispatches`, { method: "POST", body: JSON.stringify({
          ref: "main", return_run_details: true,
          inputs: { job_id: jobId, drive_url: url, builtin: JSON.stringify(builtin), skills: JSON.stringify(zips) },
        }) });
        if (!r.ok && r.status !== 204) {
          const j = await r.json().catch(() => ({}));
          throw new HttpError(502, "Không gọi được máy edit: " + (j.message || r.status));
        }
        const runId = r.status === 200 ? ((await r.json().catch(() => ({}))).workflow_run_id ?? null) : null;
        await admin.from("jobs").insert({ id: jobId, user_id: me.id, run_id: runId, drive_url: url,
          skills: [...builtin, ...zips.map((z) => z.name)], status: "queued" });
        return json({ job_id: jobId, run_id: runId });
      }

      case "status": {
        const { data: job } = await admin.from("jobs").select("*").eq("id", String(body.job_id)).maybeSingle();
        if (!job || (job.user_id !== me.id && !isAdmin)) throw new HttpError(404, "Không tìm thấy lượt edit này.");
        let runId = job.run_id;
        if (!runId) {
          const lr = await (await gh(`/actions/workflows/${WORKFLOW}/runs?event=workflow_dispatch&per_page=30`)).json();
          const run = (lr.workflow_runs || []).find((x: any) => x.display_title === job.id);
          if (run) { runId = run.id; await admin.from("jobs").update({ run_id: runId }).eq("id", job.id); }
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
          await admin.from("jobs").update({ status, video_url: video }).eq("id", job.id);
        }
        return json({
          job: { ...job, status, video_url: video },
          run: { status: run.status, conclusion: run.conclusion, started: run.run_started_at,
            updated: run.updated_at, html_url: isAdmin ? run.html_url : null },
          steps, error,
        });
      }

      case "my_jobs": {
        const { data } = await admin.from("jobs").select("id,status,video_url,skills,created_at")
          .eq("user_id", me.id).order("created_at", { ascending: false }).limit(10);
        return json({ jobs: data || [] });
      }

      // ---------- Admin ----------
      case "admin_users": {
        needAdmin();
        const { data: users } = await admin.from("profiles")
          .select("id,email,display_name,role,active,approved,created_at,device_name,last_login,session_id").order("created_at");
        const { data: js } = await admin.from("jobs").select("user_id");
        const count: Record<string, number> = {};
        (js || []).forEach((x: any) => { count[x.user_id] = (count[x.user_id] || 0) + 1; });
        return json({ users: (users || []).map(({ session_id, ...x }: any) =>
          ({ ...x, logged_in: !!session_id, jobs: count[x.id] || 0 })) });
      }
      case "admin_approve": {
        needAdmin();
        const id = String(body.id);
        if (body.approve === false) {
          const { data: p } = await admin.from("profiles").select("approved").eq("id", id).maybeSingle();
          if (!p || p.approved) throw new HttpError(400, "Chỉ từ chối được người đang chờ duyệt.");
          const { error } = await admin.auth.admin.deleteUser(id);
          if (error) throw new HttpError(500, error.message);
        } else {
          const { error } = await admin.from("profiles").update({ approved: true }).eq("id", id);
          if (error) throw new HttpError(500, error.message);
        }
        return json({ ok: true });
      }
      case "admin_reset": {
        needAdmin();
        const id = String(body.id);
        const { error } = await admin.from("profiles").update({ session_id: null, device_name: null, device_key: null }).eq("id", id);
        if (error) throw new HttpError(500, error.message);
        return json({ ok: true });
      }
      case "admin_add": {
        needAdmin();
        const email = String(body.email || "").trim().toLowerCase();
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new HttpError(400, "Email không hợp lệ.");
        const role = body.role === "admin" ? "admin" : "user";
        let id: string | undefined;
        const c = await admin.auth.admin.createUser({ email, email_confirm: true });
        if (c.data?.user) id = c.data.user.id;
        else {
          for (let page = 1; page <= 20 && !id; page++) {
            const l = await admin.auth.admin.listUsers({ page, perPage: 200 });
            id = l.data?.users.find((x) => x.email?.toLowerCase() === email)?.id;
            if (!l.data?.users.length) break;
          }
        }
        if (!id) throw new HttpError(500, "Không tạo được tài khoản: " + (c.error?.message || ""));
        const { error } = await admin.from("profiles").upsert({ id, email, role, active: true,
          display_name: String(body.display_name || "").slice(0, 60) || null });
        if (error) throw new HttpError(500, error.message);
        return json({ ok: true });
      }
      case "admin_update": {
        needAdmin();
        const id = String(body.id);
        if (id === me.id && (body.role !== undefined || body.active !== undefined)) throw new HttpError(400, "Không tự đổi quyền hay khoá chính mình được.");
        const patch: Record<string, unknown> = {};
        if (body.role === "admin" || body.role === "user") patch.role = body.role;
        if (typeof body.active === "boolean") { patch.active = body.active; if (!body.active) patch.session_id = null; }
        if (typeof body.display_name === "string") patch.display_name = body.display_name.slice(0, 60);
        const { error } = await admin.from("profiles").update(patch).eq("id", id);
        if (error) throw new HttpError(500, error.message);
        return json({ ok: true });
      }
      case "admin_delete": {
        needAdmin();
        const id = String(body.id);
        if (id === me.id) throw new HttpError(400, "Không tự xoá chính mình được.");
        const { error } = await admin.auth.admin.deleteUser(id);
        if (error) throw new HttpError(500, error.message);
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
          await admin.from("app_settings").upsert({ key: "github_token", value: token, updated_at: new Date().toISOString() });
        }
        return json({ github_ready: !!(await setting("github_token")),
          repo: (await setting("github_repo")) || DEFAULT_REPO });
      }
      default:
        throw new HttpError(400, "Yêu cầu không hợp lệ.");
    }
  } catch (e) {
    const status = e instanceof HttpError ? e.status : 500;
    return json({ error: e instanceof Error ? e.message : String(e) }, status);
  }
});
