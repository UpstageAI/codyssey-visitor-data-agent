-- 대화 기록 표. Supabase 대시보드 SQL Editor 에서 한 번 실행한다.
create table if not exists chat_messages (
  id bigint generated always as identity primary key,
  conversation_id text not null,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  tool_calls jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists chat_messages_conversation_idx
  on chat_messages (conversation_id, id);

-- 정책을 두지 않고 RLS 를 켜 공개 키(publishable)로는 읽고 쓸 수 없게 한다.
-- 서버는 비밀 키(secret)로 접근해 RLS 를 거치지 않는다.
alter table chat_messages enable row level security;

-- SQL 로 만든 표에는 API 역할 권한이 자동으로 붙지 않아 비밀 키로도 42501(권한 없음)이 났다.
-- 서버가 쓰는 비밀 키의 역할(service_role)에만 필요한 권한을 준다. 지우기는 내용을 비우는 update 다.
grant select, insert, update on chat_messages to service_role;
