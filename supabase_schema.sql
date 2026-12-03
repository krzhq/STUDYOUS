-- Studyous: complete schema for a NEW / EMPTY Supabase project.
-- Generated from Alembic head f124c6d73b05; contains no users, passwords or API keys.
-- Run the entire file in SQL Editor as postgres. Existing Studyous tables cause
-- an error and rollback: this is a fresh install, not an overwrite/migration.
-- Current application has 0 public functions and 0 custom triggers;
-- game logic and timestamps are managed by FastAPI, not database triggers.
-- Auth is Studyous JWT, not Supabase Auth. Browser Data API access is denied.
-- Backend DATABASE_URL must connect as the table owner (postgres), bypassing RLS.
-- Do not replace the deny policy with auth.uid() policies: IDs use custom auth.
BEGIN;
SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;

SET default_tablespace = '';

SET default_table_access_method = heap;

CREATE TABLE public.achievements (
    id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    key character varying(40) NOT NULL,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.ai_document_budgets (
    id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    document_hash character varying(64) NOT NULL,
    spent_microusd integer NOT NULL,
    results json NOT NULL,
    pending_key character varying(32),
    pending_since timestamp with time zone,
    last_usage json NOT NULL
);

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);

CREATE TABLE public.answers (
    id character varying(32) NOT NULL,
    room_id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    question_index integer NOT NULL,
    choice integer NOT NULL,
    points integer NOT NULL,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.credentials (
    id character varying(64) NOT NULL,
    user_id character varying(32) NOT NULL,
    kind character varying(10) NOT NULL,
    expires_at timestamp with time zone NOT NULL
);

CREATE TABLE public.feedback (
    id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    user_public_id character varying(12) NOT NULL,
    user_name character varying(60) NOT NULL,
    body text NOT NULL,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.friendships (
    id character varying(32) NOT NULL,
    low_id character varying(32) NOT NULL,
    high_id character varying(32) NOT NULL,
    sender_id character varying(32) NOT NULL,
    status character varying(10) NOT NULL
);

CREATE TABLE public.game_results (
    id character varying(32) NOT NULL,
    room_id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    mode character varying(20) NOT NULL,
    rank integer NOT NULL,
    health_units integer NOT NULL,
    correct_count integer NOT NULL,
    response_ms bigint NOT NULL,
    score integer NOT NULL,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.games (
    id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    presentation_id character varying(32),
    title character varying(120) NOT NULL,
    questions json NOT NULL,
    created_at timestamp with time zone NOT NULL,
    mode character varying(20) DEFAULT 'quiz'::character varying NOT NULL
);

CREATE TABLE public.invitations (
    id character varying(32) NOT NULL,
    room_id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    status character varying(10) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    sender_id character varying(32)
);

CREATE TABLE public.messages (
    id character varying(32) NOT NULL,
    room_id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    body character varying(500) NOT NULL,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.players (
    id character varying(32) NOT NULL,
    room_id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    score integer NOT NULL,
    slot integer DEFAULT 0 NOT NULL,
    alive boolean DEFAULT true NOT NULL,
    health_units integer DEFAULT 0 NOT NULL,
    correct_count integer DEFAULT 0 NOT NULL,
    response_ms bigint DEFAULT '0'::bigint NOT NULL,
    eliminated_round integer,
    motion json DEFAULT '{}'::json NOT NULL
);

CREATE TABLE public.presentations (
    id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    name character varying(200) NOT NULL,
    path character varying(200) NOT NULL,
    content text NOT NULL,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.rate_buckets (
    key character varying(200) NOT NULL,
    count integer NOT NULL,
    expires_at timestamp with time zone NOT NULL
);

CREATE TABLE public.rooms (
    id character varying(32) NOT NULL,
    code character varying(6) NOT NULL,
    host_id character varying(32) NOT NULL,
    game_id character varying(32) NOT NULL,
    questions json NOT NULL,
    status character varying(10) NOT NULL,
    question_index integer NOT NULL,
    question_started timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    mode character varying(20) DEFAULT 'quiz'::character varying NOT NULL,
    revision integer DEFAULT 0 NOT NULL,
    round_outcome json DEFAULT '{}'::json NOT NULL,
    resolved_at timestamp with time zone,
    finish_after_reveal boolean DEFAULT false NOT NULL,
    result_reason character varying(40) DEFAULT ''::character varying NOT NULL
);

CREATE TABLE public.study_segments (
    id character varying(32) NOT NULL,
    session_id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    subject_id character varying(32) NOT NULL,
    start timestamp with time zone NOT NULL,
    "end" timestamp with time zone NOT NULL
);

CREATE TABLE public.study_sessions (
    id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    subject_id character varying(32) NOT NULL,
    mode character varying(10) NOT NULL,
    status character varying(10) NOT NULL,
    duration integer,
    elapsed_ms bigint NOT NULL,
    started_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.subjects (
    id character varying(32) NOT NULL,
    user_id character varying(32) NOT NULL,
    name character varying(80) NOT NULL,
    archived boolean NOT NULL
);

CREATE TABLE public.users (
    id character varying(32) NOT NULL,
    public_id character varying(12) NOT NULL,
    email character varying(254) NOT NULL,
    password_hash text NOT NULL,
    name character varying(60) NOT NULL,
    role character varying(10) NOT NULL,
    avatar character varying(200) NOT NULL,
    timezone character varying(60) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    "character" json DEFAULT '{"version": 1, "body": "masculine", "hair": "hair-m-03", "eyes": "eyes-m-00", "brows": "brows-00", "mouth": "mouth-01", "top": "top-00", "bottom": "bottom-02", "shoes": "shoes-00", "glasses": null, "hat": null, "accessory": null, "colors": {"skin": "#EAC3A5", "hair": "#4B3732", "eyes": "#648F80", "top": "#AEBB9B", "bottom": "#53667B", "shoes": "#E4DFD4", "glasses": "#393B3B", "hat": "#8A7799", "accessory": "#C4A361", "accent": "#E4CB99"}}'::json NOT NULL,
    character_revision integer DEFAULT 1 NOT NULL
);

ALTER TABLE ONLY public.achievements
    ADD CONSTRAINT achievements_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.achievements
    ADD CONSTRAINT achievements_user_id_key_key UNIQUE (user_id, key);

ALTER TABLE ONLY public.ai_document_budgets
    ADD CONSTRAINT ai_document_budgets_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.ai_document_budgets
    ADD CONSTRAINT ai_document_budgets_user_id_document_hash_key UNIQUE (user_id, document_hash);

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT answers_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT answers_room_id_user_id_question_index_key UNIQUE (room_id, user_id, question_index);

ALTER TABLE ONLY public.credentials
    ADD CONSTRAINT credentials_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.feedback
    ADD CONSTRAINT feedback_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.friendships
    ADD CONSTRAINT friendships_low_id_high_id_key UNIQUE (low_id, high_id);

ALTER TABLE ONLY public.friendships
    ADD CONSTRAINT friendships_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.game_results
    ADD CONSTRAINT game_results_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.game_results
    ADD CONSTRAINT game_results_room_id_user_id_key UNIQUE (room_id, user_id);

ALTER TABLE ONLY public.games
    ADD CONSTRAINT games_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.invitations
    ADD CONSTRAINT invitations_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.invitations
    ADD CONSTRAINT invitations_room_id_user_id_key UNIQUE (room_id, user_id);

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.players
    ADD CONSTRAINT players_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.players
    ADD CONSTRAINT players_room_id_user_id_key UNIQUE (room_id, user_id);

ALTER TABLE ONLY public.presentations
    ADD CONSTRAINT presentations_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.rate_buckets
    ADD CONSTRAINT rate_buckets_pkey PRIMARY KEY (key);

ALTER TABLE ONLY public.rooms
    ADD CONSTRAINT rooms_code_key UNIQUE (code);

ALTER TABLE ONLY public.rooms
    ADD CONSTRAINT rooms_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.study_segments
    ADD CONSTRAINT study_segments_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.study_sessions
    ADD CONSTRAINT study_sessions_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.subjects
    ADD CONSTRAINT subjects_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_public_id_key UNIQUE (public_id);

CREATE INDEX ix_achievements_user_id ON public.achievements USING btree (user_id);

CREATE INDEX ix_ai_document_budgets_user_id ON public.ai_document_budgets USING btree (user_id);

CREATE INDEX ix_answers_room_id ON public.answers USING btree (room_id);

CREATE INDEX ix_credentials_user_id ON public.credentials USING btree (user_id);

CREATE INDEX ix_feedback_user_id ON public.feedback USING btree (user_id);

CREATE INDEX ix_game_results_room_id ON public.game_results USING btree (room_id);

CREATE INDEX ix_game_results_user_id ON public.game_results USING btree (user_id);

CREATE INDEX ix_games_user_id ON public.games USING btree (user_id);

CREATE INDEX ix_invitations_user_id ON public.invitations USING btree (user_id);

CREATE INDEX ix_messages_room_id ON public.messages USING btree (room_id);

CREATE INDEX ix_players_room_id ON public.players USING btree (room_id);

CREATE INDEX ix_rooms_host_id ON public.rooms USING btree (host_id);

CREATE INDEX ix_study_segments_session_id ON public.study_segments USING btree (session_id);

CREATE INDEX ix_study_segments_user_id ON public.study_segments USING btree (user_id);

CREATE INDEX ix_study_sessions_user_id ON public.study_sessions USING btree (user_id);

CREATE INDEX ix_subjects_user_id ON public.subjects USING btree (user_id);

CREATE UNIQUE INDEX one_open_session ON public.study_sessions USING btree (user_id) WHERE ((status)::text <> 'finished'::text);

ALTER TABLE ONLY public.achievements
    ADD CONSTRAINT achievements_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.ai_document_budgets
    ADD CONSTRAINT ai_document_budgets_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT answers_room_id_fkey FOREIGN KEY (room_id) REFERENCES public.rooms(id);

ALTER TABLE ONLY public.answers
    ADD CONSTRAINT answers_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.credentials
    ADD CONSTRAINT credentials_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.feedback
    ADD CONSTRAINT feedback_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.invitations
    ADD CONSTRAINT fk_invitations_sender FOREIGN KEY (sender_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.friendships
    ADD CONSTRAINT friendships_high_id_fkey FOREIGN KEY (high_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.friendships
    ADD CONSTRAINT friendships_low_id_fkey FOREIGN KEY (low_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.friendships
    ADD CONSTRAINT friendships_sender_id_fkey FOREIGN KEY (sender_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.game_results
    ADD CONSTRAINT game_results_room_id_fkey FOREIGN KEY (room_id) REFERENCES public.rooms(id);

ALTER TABLE ONLY public.game_results
    ADD CONSTRAINT game_results_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.games
    ADD CONSTRAINT games_presentation_id_fkey FOREIGN KEY (presentation_id) REFERENCES public.presentations(id);

ALTER TABLE ONLY public.games
    ADD CONSTRAINT games_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.invitations
    ADD CONSTRAINT invitations_room_id_fkey FOREIGN KEY (room_id) REFERENCES public.rooms(id);

ALTER TABLE ONLY public.invitations
    ADD CONSTRAINT invitations_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_room_id_fkey FOREIGN KEY (room_id) REFERENCES public.rooms(id);

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.players
    ADD CONSTRAINT players_room_id_fkey FOREIGN KEY (room_id) REFERENCES public.rooms(id);

ALTER TABLE ONLY public.players
    ADD CONSTRAINT players_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.presentations
    ADD CONSTRAINT presentations_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.rooms
    ADD CONSTRAINT rooms_game_id_fkey FOREIGN KEY (game_id) REFERENCES public.games(id);

ALTER TABLE ONLY public.rooms
    ADD CONSTRAINT rooms_host_id_fkey FOREIGN KEY (host_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.study_segments
    ADD CONSTRAINT study_segments_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.study_sessions(id);

ALTER TABLE ONLY public.study_segments
    ADD CONSTRAINT study_segments_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id);

ALTER TABLE ONLY public.study_segments
    ADD CONSTRAINT study_segments_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.study_sessions
    ADD CONSTRAINT study_sessions_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id);

ALTER TABLE ONLY public.study_sessions
    ADD CONSTRAINT study_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.subjects
    ADD CONSTRAINT subjects_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

ALTER TABLE public.achievements ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.ai_document_budgets ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.answers ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.credentials ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.feedback ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.friendships ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.game_results ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.games ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.invitations ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.players ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.presentations ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.rate_buckets ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.rooms ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.study_segments ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.study_sessions ENABLE ROW LEVEL SECURITY;

CREATE POLICY studyous_api_deny_all ON public.achievements AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.ai_document_budgets AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.alembic_version AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.answers AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.credentials AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.feedback AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.friendships AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.game_results AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.games AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.invitations AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.messages AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.players AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.presentations AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.rate_buckets AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.rooms AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.study_segments AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.study_sessions AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.subjects AS RESTRICTIVE USING (false) WITH CHECK (false);

CREATE POLICY studyous_api_deny_all ON public.users AS RESTRICTIVE USING (false) WITH CHECK (false);

ALTER TABLE public.subjects ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public."achievements" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'achievements', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."ai_document_budgets" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'ai_document_budgets', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."alembic_version" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'alembic_version', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."answers" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'answers', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."credentials" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'credentials', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."feedback" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'feedback', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."friendships" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'friendships', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."game_results" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'game_results', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."games" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'games', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."invitations" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'invitations', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."messages" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'messages', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."players" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'players', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."presentations" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'presentations', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."rate_buckets" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'rate_buckets', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."rooms" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'rooms', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."study_segments" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'study_segments', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."study_sessions" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'study_sessions', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."subjects" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'subjects', api_role);
    END IF;
  END LOOP;
END
$permissions$;

REVOKE ALL ON TABLE public."users" FROM PUBLIC;

DO $permissions$
DECLARE api_role text;
BEGIN
  FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = api_role) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', 'users', api_role);
    END IF;
  END LOOP;
END
$permissions$;

INSERT INTO public.alembic_version (version_num) VALUES ('f124c6d73b05');
COMMIT;
