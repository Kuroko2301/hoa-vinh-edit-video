// LUẬT 22/12/2026 (Di): video edit xong giữ đủ 3 ngày như cũ, dù đã đăng hay chưa (ev/ do R2 tự xoá sau 3 ngày).
// Bài hẹn xa hơn 3 ngày dùng bản chép hen/: đăng xong là video đã quá 3 ngày → xoá bản chép liền.
// Cron gọi mỗi phút khi có bài vừa xong (kèm x-robot-key). Đánh dấu media để robot mxh-dang-bai KHÔNG xoá ev/ sau 30 phút.
import { createClient } from "npm:@supabase/supabase-js@2";
import { AwsClient } from "npm:aws4fetch@1.0.20";

const env = (k: string) => (Deno.env.get(k) || "").trim();
const FB = "https://graph.facebook.com/" + (env("FB_API_VER") || "v27.0"); // 23/12: v21.0 hết hạn 21/01/2027
const db = createClient(env("SUPABASE_URL"), env("SUPABASE_SERVICE_ROLE_KEY"), { auth: { persistSession: false } });
const GOC = `https://${env("R2_ACCOUNT_ID")}.r2.cloudflarestorage.com/${env("R2_BUCKET") || "hoavinhdangbai"}/`;
const r2 = new AwsClient({ accessKeyId: env("R2_ACCESS_KEY_ID") || "x", secretAccessKey: env("R2_SECRET_ACCESS_KEY") || "x", service: "s3", region: "auto" });
const json = (o: unknown, status = 200) => new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json" } });
const XONG = ["xong", "hong", "gui_thang", "huy"];

async function xoaR2(khoa: string) {
  const r = await r2.fetch(GOC + khoa.split("/").map(encodeURIComponent).join("/"), { method: "DELETE" });
  await r.body?.cancel();
  if (!r.ok && r.status !== 404) throw new Error(`R2 ${r.status} ${khoa}`);
}
// Facebook đã tải trọn video về chưa?
async function fbDaNhan(l: any) {
  const { data: k } = await db.from("mxh_chia_khoa").select("access_token").eq("kenh_id", l.kenh_id).maybeSingle();
  if (!k?.access_token || !l.ma_bai_tren_kenh) return false;
  const r = await fetch(`${FB}/${l.ma_bai_tren_kenh}?` + new URLSearchParams({ fields: "status", access_token: k.access_token }));
  const s = (await r.json().catch(() => ({})))?.status;
  return s?.video_status === "ready" || s?.processing_phase?.status === "complete";
}

Deno.serve(async (req) => {
  const { data: ch } = await db.from("mxh_cau_hinh").select("gia_tri").eq("khoa", "robot_key").maybeSingle();
  if (!ch?.gia_tri || req.headers.get("x-robot-key") !== ch.gia_tri) return json({ loi: "Sai khoá robot" }, 401);
  const { data: ds, error } = await db.from("media").select("bai_dang_id,duong_dan,bai_dang!inner(hen_gio)")
    .eq("loai", "video").eq("noi_luu", "storage").or("duong_dan.like.ev/%,duong_dan.like.hen/%")
    .lte("bai_dang.hen_gio", new Date().toISOString()).order("bai_dang_id").limit(200);
  if (error) return json({ loi: error.message }, 500);
  const { data: tt, error: et } = await db.from("dang_len_kenh").select("bai_dang_id,trang_thai,kenh_id,ma_bai_tren_kenh,kenh_mxh(nen_tang)")
    .in("bai_dang_id", (ds || []).map((v: any) => v.bai_dang_id)).limit(1000);
  if (et) return json({ loi: et.message }, 500);
  const kq: any[] = [];
  for (const v of ds || []) {
    const id = v.bai_dang_id, d = String(v.duong_dan);
    try {
      const ls = (tt || []).filter((x: any) => x.bai_dang_id === id) as any[];
      if (!ls.length || !ls.every((x) => XONG.includes(x.trang_thai))) continue; // còn kênh chờ
      const huyHet = ls.every((x) => x.trang_thai === "huy");
      const m = d.match(/^hen\/(.+)\.mp4#r2$/);
      if (m && !huyHet) {
        if (ls.some((x) => x.trang_thai === "hong")) continue; // có kênh hỏng: robot dọn bản chép sau 30 phút
        let nhan = true; // Facebook tải video chậm → chắc chắn nhận xong mới xoá
        for (const l of ls) if (l.trang_thai === "xong" && l.kenh_mxh?.nen_tang === "facebook_page" && !(await fbDaNhan(l))) nhan = false;
        if (!nhan) { kq.push({ id, cho: "facebook" }); continue; }
        const { data: cung, error: ec } = await db.from("media").select("bai_dang_id").eq("loai", "video").eq("noi_luu", "storage").eq("duong_dan", d).neq("bai_dang_id", id);
        if (ec) throw new Error(ec.message);
        if (!cung?.length) for (const duoi of [".mp4", "-bia.jpg"]) await xoaR2("hen/" + m[1] + duoi);
        kq.push({ id, xoa: !cung?.length });
      } else kq.push({ id, giu: true });
      // ev/: không đụng tệp, chỉ đánh dấu. Ảnh bìa tự chọn (kho Supabase) dọn sau ở dưới.
      const { error: eu } = await db.from("media").update({ noi_luu: huyHet ? "da_huy" : "da_xong" }).eq("bai_dang_id", id).in("loai", ["video", "bia"]).eq("noi_luu", "storage");
      if (eu) throw new Error(eu.message);
    } catch (e) { console.error("don", id, String(e)); kq.push({ id, loi: String(e) }); }
  }
  // ảnh bìa tự chọn trong kho Supabase: quá 3 ngày sau giờ đăng → xoá
  const { data: bia } = await db.from("media").select("id,duong_dan,bai_dang!inner(hen_gio)").eq("loai", "bia").in("noi_luu", ["da_xong", "da_huy"])
    .not("duong_dan", "like", "%#r2").lt("bai_dang.hen_gio", new Date(Date.now() - 3 * 86400e3).toISOString()).limit(50);
  for (const b of bia || []) {
    const { data: dung, error: ed } = await db.from("media").select("id").eq("duong_dan", b.duong_dan).eq("noi_luu", "storage").limit(1);
    if (ed || dung?.length) continue;
    const { error: ex } = await db.storage.from("dang-bai").remove([b.duong_dan]);
    if (!ex) await db.from("media").update({ noi_luu: "da_xoa" }).eq("id", b.id);
  }
  return json({ ok: true, kq });
});
