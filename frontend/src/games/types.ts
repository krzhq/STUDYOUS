export type GameMode = "quiz" | "spike" | "standing";
export interface ArenaPlayer {
  character: import("../characters/types").CharacterConfig;
  character_revision: number;
  id: string;
  name: string;
  avatar: string;
  skin: number;
  palette: number;
  slot: number;
  score: number;
  alive: boolean;
  health_units: number;
  health_max: number;
  hp: number;
  correct_count: number;
  response_ms: number;
  response_avg_ms?: number | null;
  eliminated_round: number | null;
  rank: number;
  connected: boolean;
  choice: number | null;
  movement_started: string | null;
  motion?: {
    airborne: boolean;
    height: number;
    falling: boolean;
    fall_progress: number;
    vx: number;
    vy: number;
  } | null;
  position: { x: number; y: number };
  spawn_position: { x: number; y: number };
}
export interface ArenaRoom {
  id: string;
  code: string;
  title: string;
  mode: GameMode;
  status: string;
  revision: number;
  host_id: string;
  host: {
    id: string;
    name: string;
    character: import("../characters/types").CharacterConfig;
    character_revision: number;
  };
  question_index: number;
  question_count: number;
  question: {
    text: string;
    options: string[];
    seconds: number;
    correct?: number;
    explanation?: string;
  } | null;
  question_started: string | null;
  resolved_at: string | null;
  server_now: string;
  received: number;
  players: ArenaPlayer[];
  own_answer: number | null;
  answered: number;
  eligible_count: number;
  round_outcome: {
    players?: Record<
      string,
      {
        correct: boolean;
        choice: number | null;
        hp_before_units: number;
        hp_after_units: number;
        eliminated: boolean;
        fall: boolean;
        blocked: boolean;
      }
    >;
    replay?: boolean;
    correct?: number;
    survivors?: number;
  };
  finish_after_reveal: boolean;
  animation_seconds: number;
  result_reason: string;
  winners: string[];
  messages: { id: string; name: string; body: string }[];
}
export function serverTime(room: ArenaRoom) {
  return (
    new Date(room.server_now).getTime() +
    Math.max(0, performance.now() - room.received)
  );
}
