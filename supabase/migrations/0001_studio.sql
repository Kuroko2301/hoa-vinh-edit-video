-- Studio Edit Video: tài khoản, lượt edit, cài đặt kín (mã GitHub)
create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text unique not null,
  display_name text,
  role text not null default 'user' check (role in ('admin','user')),
  active boolean not null default true,
  created_at timestamptz not null default now(),
  session_id text,
  device_name text,
  last_login timestamptz
);
create table public.jobs (
  id text primary key,
  user_id uuid not null references public.profiles(id) on delete cascade,
  run_id bigint,
  drive_url text,
  skills text[],
  status text not null default 'queued',
  video_url text,
  created_at timestamptz not null default now()
);
create index jobs_user_created on public.jobs(user_id, created_at desc);
create table public.app_settings (
  key text primary key,
  value text,
  updated_at timestamptz not null default now()
);
alter table public.profiles enable row level security;
alter table public.jobs enable row level security;
alter table public.app_settings enable row level security;
create policy "own profile" on public.profiles for select to authenticated using (id = (select auth.uid()));
create policy "own jobs" on public.jobs for select to authenticated using (user_id = (select auth.uid()));
-- app_settings: không có policy, chỉ máy chủ (service role) đọc được.
-- Admin duyệt người mới đăng ký (07/12)
alter table public.profiles add column if not exists approved boolean not null default true;
-- Kho skill lớn (07/12): bucket riêng tư, tối đa 50MB/tệp (giới hạn gói miễn phí)
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('skills', 'skills', false, 52428800, array['application/zip','application/x-zip-compressed','application/octet-stream'])
on conflict (id) do nothing;
-- Danh sách skill trong kho (07/12): trùng tên thì bản mới thay bản cũ; bỏ skill lâu không dùng
create table public.skill_files (
  hash text primary key,
  name text not null,
  owner uuid references public.profiles(id) on delete set null,
  size bigint,
  created_at timestamptz not null default now(),
  last_used timestamptz not null default now()
);
create index skill_files_name on public.skill_files(lower(name));
alter table public.skill_files enable row level security;

-- Mã trình duyệt: đăng nhập lại trên cùng trình duyệt không bị coi là thiết bị khác.
alter table public.profiles add column if not exists device_key text;
