create extension if not exists vector;

create table if not exists repos (
  id bigint primary key,
  owner text not null,
  name text not null,
  stars int not null default 0,
  topics text[] not null default '{}',
  fetched_at timestamptz not null default now(),
  unique (owner, name)
);

create table if not exists issues (
  id bigint primary key,
  repo_id bigint not null references repos(id) on delete cascade,
  number int not null,
  title text not null,
  body text not null default '',
  url text not null,
  labels text[] not null default '{}',
  state text not null,
  created_at timestamptz not null,
  updated_at timestamptz not null,
  embedding vector(1536),
  embedded_at timestamptz,
  unique (repo_id, number)
);

create index if not exists issues_embedding_idx
  on issues using ivfflat (embedding vector_cosine_ops) with (lists = 100);

create index if not exists issues_state_idx on issues (state);
