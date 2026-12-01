-- Enable pgvector before creating semantic index.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY,
  source TEXT NOT NULL CHECK (source IN ('youtube', 'vimeo', 'oer', 'watchmode')),
  source_id TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  creator TEXT NOT NULL DEFAULT '',
  thumbnail_url TEXT,
  external_url TEXT NOT NULL,
  embed_url TEXT,
  duration_seconds INTEGER,
  published_at TIMESTAMPTZ,
  language TEXT,
  tags TEXT[] NOT NULL DEFAULT '{}',
  is_embeddable BOOLEAN NOT NULL DEFAULT FALSE,
  metadata JSONB NOT NULL DEFAULT '{}',
  indexed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (source, source_id)
);

CREATE TABLE IF NOT EXISTS transcript_chunks (
  id BIGSERIAL PRIMARY KEY,
  video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
  start_seconds INTEGER NOT NULL CHECK (start_seconds >= 0),
  end_seconds INTEGER,
  content TEXT NOT NULL,
  embedding VECTOR(768),
  language TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS videos_source_idx ON videos(source);
CREATE INDEX IF NOT EXISTS videos_published_idx ON videos(published_at DESC);
CREATE INDEX IF NOT EXISTS transcript_video_time_idx ON transcript_chunks(video_id, start_seconds);
CREATE INDEX IF NOT EXISTS transcript_embedding_idx
  ON transcript_chunks USING hnsw (embedding vector_cosine_ops);