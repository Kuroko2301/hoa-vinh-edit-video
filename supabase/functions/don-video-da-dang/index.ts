// LUẬT 22/12/2026 (Di): video nào đã đăng xong thì xoá video gốc liền cho nhẹ kho.
// Cron gọi mỗi phút khi có video vừa đăng xong (kèm x-robot-key). Mọi kênh đã nhận xong video → xoá trên R2:
// bản gốc, bản xem nhanh, ảnh bìa, cả bản chép hẹn xa (ev/ và hen/). Facebook tải video chậm nên hỏi Facebook
// trước; chưa chắc chắn thì để phút sau (robot mxh-dang-bai vẫn dọn sau 30 phút).
import { createClient } from "npm:@supabase/supabase-js@2";
import { AwsClient } from "npm:aws4fetch@1.0.20";

const env = (k: string) => (Deno.env.get(k) || "").trim();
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
  const r = await fetch(`https://graph.facebook.com/v21.0/${l.ma_bai_tren_kenh}?` + new URLSearchParams({ fields: "status", access_token: k.access_token }));
  const s = (await r.json().catch(() => ({})))?.status;
  return s?.video_status === "ready" || s?.processing_phase?.status === "complete";
}

Deno.serve(async (req) => {
  const { data: ch } = await db.from("mxh_cau_hinh").select("gia_tri").eq("khoa", "robot_key").maybeSingle();
  if (!ch?.gia_tri || req.headers.get("x-robot-key") !== ch.gia_tri) return json({ loi: "Sai khoá robot" }, 401);
  const { data: ds, error } = await db.from("media").select("bai_dang_id,duong_dan,bai_dang!inner(hen_gio)")
    .eq("loai", "video").eq("noi_luu", "storage").or("duong_dan.like.ev/%,duong_dan.like.hen/%")
    .lte("bai_dang.hen_gio", new Date().toISOString()).order("bai_dang_id", { ascending: false }).limit(60);
  if (error) return json({ loi: error.message }, 500);
  const kq: any[] = [];
  for (const v of ds || []) {
    try {
      const id = v.bai_dang_id, ten = String(v.duong_dan).match(/^(?:ev|hen)\/(.+)\.mp4#r2$/)?.[1];
      if (!ten) continue;
      const { data: ls } = await db.from("dang_len_kenh").select("trang_thai,kenh_id,ma_bai_tren_kenh,kenh_mxh(nen_tang)").eq("bai_dang_id", id);
      // còn kênh chờ / lỗi / hỏng → chưa xoá ở đây
      if (!ls?.length || !ls.every((x: any) => XONG.includes(x.trang_thai)) || ls.some((x: any) => x.trang_thai === "hong")) continue;
      const da = ls.filter((x: any) => x.trang_thai === "xong");
      if (!da.length) continue;
      let nhan = true;
      for (const l of da as any[]) if (l.kenh_mxh?.nen_tang === "facebook_page" && !(await fbDaNhan(l))) nhan = false;
      if (!nhan) { kq.push({ id, cho: "facebook" }); continue; }
      // bài khác còn hẹn đăng cùng video → chỉ đánh dấu bài này, bài đăng sau cùng sẽ xoá tệp
      const { data: cung, error: ec } = await db.from("media").select("bai_dang_id").eq("loai", "video").eq("noi_luu", "storage")
        .in("duong_dan", [`ev/${ten}.mp4#r2`, `hen/${ten}.mp4#r2`]).neq("bai_dang_id", id);
      if (ec) throw new Error(ec.message);
      if (!cung?.length) for (const t of ["ev/", "hen/"]) for (const d of [".mp4", "-xem.mp4", "-bia.jpg"]) await xoaR2(t + ten + d);
      // ảnh bìa tự chọn nằm trong kho Supabase
      const { data: bia } = await db.from("media").select("duong_dan").eq("bai_dang_id", id).eq("loai", "bia").eq("noi_luu", "storage");
      const sb = (bia || []).map((b: any) => String(b.duong_dan)).filter((d) => !d.endsWith("#r2"));
      if (sb.length) {
        const { data: dung } = await db.from("media").select("duong_dan").in("duong_dan", sb).eq("noi_luu", "storage").neq("bai_dang_id", id);
        const xoa = sb.filter((d) => !(dung || []).some((x: any) => x.duong_dan === d));
        if (xoa.length) await db.storage.from("dang-bai").remove(xoa);
      }
      await db.from("media").update({ noi_luu: "da_xoa" }).eq("bai_dang_id", id).in("loai", ["video", "bia"]).eq("noi_luu", "storage");
      kq.push({ id, xoa: !cung?.length });
    } catch (e) { console.error("don", v.bai_dang_id, String(e)); kq.push({ id: v.bai_dang_id, loi: String(e) }); }
  }
  return json({ ok: true, kq });
});
