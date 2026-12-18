// Máy chủ Edit Video tự động, chạy TRONG dự án Supabase hoa-vinh-city (gộp 18/12/2026, Di).
// Đăng nhập = phiên app Hoa Vinh City. Chỉ người có dòng ev_ho_so (active) mới dùng được.
// Giữ kín mã GitHub, gọi máy edit (GitHub Actions) thay cho người dùng.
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
    const jwt = (req.headers.get("x-hv-token") || req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "").trim();
    const { data: u, error: ue } = await admin.auth.getUser(jwt);
    if (ue || !u?.user) throw new HttpError(401, "Phiên Hoa Vinh City đã hết, bạn mở lại app Hoa Vinh City nha.");
    const { data: nd } = await admin.from("nguoi_dung").select("ho_ten,trang_thai").eq("id", u.user.id).maybeSingle();
    if (!nd || nd.trang_thai !== "hoat_dong") throw new HttpError(403, "Tài khoản Hoa Vinh City chưa hoạt động.");
    const { data: me } = await admin.from("ev_ho_so").select("*").eq("id", u.user.id).maybeSingle();
    if (!me || !me.active) throw new HttpError(403, "Edit video đang khoá, chưa được mở cho tài khoản này.");
    const isAdmin = me.role === "admin";
    const body = await req.json().catch(() => ({}));
    const action = body.action as string;
    const needAdmin = () => { if (!isAdmin) throw new HttpError(403, "Chỉ Admin mới làm được việc này."); };

    switch (action) {
      case "me": {
        await admin.from("ev_ho_so").update({ last_login: new Date().toISOString() }).eq("id", me.id);
        return json({ profile: { ...me, approved: true }, github_ready: !!(await setting("github_token")),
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
        const r = await gh(`/actions/workflows/${WORKFLOW}/dispatches`, { method: "POST", body: JSON.stringify({
          ref: "main", return_run_details: true,
          inputs: { job_id: jobId, drive_url: url, builtin: JSON.stringify(builtin), skills: JSON.stringify(zips) },
        }) });
        if (!r.ok && r.status !== 204) {
          const j = await r.json().catch(() => ({}));
          throw new HttpError(502, "Không gọi được máy edit: " + (j.message || r.status));
        }
        const runId = r.status === 200 ? ((await r.json().catch(() => ({}))).workflow_run_id ?? null) : null;
        await admin.from("ev_luot").insert({ id: jobId, user_id: me.id, run_id: runId, drive_url: url,
          skills: [...builtin, ...zips.map((z) => z.name)], status: "queued" });
        return json({ job_id: jobId, run_id: runId });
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
          job: { ...job, status, video_url: video },
          run: { status: run.status, conclusion: run.conclusion, started: run.run_started_at,
            updated: run.updated_at, html_url: isAdmin ? run.html_url : null },
          steps, error,
        });
      }

      case "my_jobs": {
        const { data } = await admin.from("ev_luot").select("id,status,video_url,skills,created_at")
          .eq("user_id", me.id).order("created_at", { ascending: false }).limit(10);
        return json({ jobs: data || [] });
      }

      // ---------- Admin ----------
      case "admin_users": {
        needAdmin();
        const { data: users } = await admin.from("ev_ho_so").select("*").order("created_at");
        const { data: js } = await admin.from("ev_luot").select("user_id");
        const count: Record<string, number> = {};
        (js || []).forEach((x: any) => { count[x.user_id] = (count[x.user_id] || 0) + 1; });
        return json({ users: (users || []).map((x: any) =>
          ({ ...x, approved: true, logged_in: false, jobs: count[x.id] || 0 })) });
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
        const { error } = await admin.from("ev_ho_so").update(patch).eq("id", id);
        if (error) throw new HttpError(500, error.message);
        return json({ ok: true });
      }
      case "admin_delete": {
        // Chỉ bỏ quyền Edit video, KHÔNG xoá tài khoản Hoa Vinh City
        needAdmin();
        const id = String(body.id);
        if (id === me.id) throw new HttpError(400, "Không tự xoá chính mình được.");
        const { error } = await admin.from("ev_ho_so").delete().eq("id", id);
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
          await admin.from("ev_cai_dat").upsert({ key: "github_token", value: token, updated_at: new Date().toISOString() });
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
