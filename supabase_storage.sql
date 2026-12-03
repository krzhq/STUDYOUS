-- Run once in Supabase SQL Editor as postgres. Bucket name matches .env.example.
-- Public URLs are readable by anyone who has the link, including presentations.
-- Upload/update/delete use the server secret; no browser write policies needed.
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES ('studyous-media', 'studyous-media', true, 16777216, ARRAY[
  'image/jpeg', 'application/pdf', 'text/plain',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
])
ON CONFLICT (id) DO UPDATE SET
  public = EXCLUDED.public,
  file_size_limit = EXCLUDED.file_size_limit,
  allowed_mime_types = EXCLUDED.allowed_mime_types;
