export type Game = 'match' | 'rush' | 'gap' | 'sequence' | 'fix' | 'probe' | 'baseline';
export const games: Record<Game, string> = {
  match: 'Memory Match', rush: 'Recall Rush', gap: 'Fill the Gap',
  sequence: 'Sequence Master', fix: 'Fix the Machine', probe: 'Recall Check', baseline: 'Baseline Check',
};

export const subjectNames = { python: 'Python fundamentals', dsa: 'Data Structures and Algorithms (DSA)' } as const;
export type Subject = keyof typeof subjectNames;

export interface Settings {
  subject: Subject; goal: string; theme?: string; budget: number; reduced_motion: boolean;
  show_timer: boolean; contrast: boolean; onboarded: boolean;
}
export interface User { id: string; name: string; email: string; synthetic: boolean; settings: Settings }
export interface Quest {
  item_id: string; concept: string; topic: string; game: Game; level: number;
  available_games: Game[]; reason: string; minutes: number; due: number | null; p_recall: number | null;
}
export interface Plan { budget: number; spent: number; quests: Quest[] }
export type Registers = Record<string, number | number[]>;
export interface Machine {
  theme: string; story: string; registers: string[]; steps: string[];
  trace: Registers[]; expected: Registers; options: string[];
}
export interface Prompt {
  concept: string | null; instruction: string | null; text: string;
  kind: 'text' | 'choice' | 'match' | 'sequence' | 'machine'; options: string[]; labels: string[]; machine?: Machine;
}
export interface Session { id: string; item_id: string; game: Game; level: number; prompt: Prompt; status: string }
export interface Feedback {
  correct: boolean; independent: boolean; xp: number; can_retry: boolean; explanation: string | null;
  answer: string[] | null; due: number; mastery: number; trace?: Registers[]; error?: string | null;
}
export interface Concept { id: string; name: string; mastery: number; readiness: number | null; due: number | null }
export interface Topic { id: string; name: string; summary: string; prerequisites: string[]; items: Concept[] }
export interface Analytics {
  xp: number; streak: number; reviewed: number; total: number; at_risk: number; mastered: number;
  practice_minutes: number; achievements: string[]; model_version: string;
  baseline_available: boolean;
  trend: { date: string; accuracy: number; count: number }[]; topics: Topic[];
}
export interface Curve {
  name: string; model_version: string; p_recall: number | null; half_life: number | null;
  uncertainty: number | null; due: number | null; mastery: number; reason: string | null;
  points: { day: number; recall: number; band: [number, number]; target: number }[];
  reviews: { at: number; correct: boolean; independent: boolean; game: Game }[];
}
export interface Research {
  benchmark: {
    source: string; split: { test: number }; personalized_gain_nll_ci95: number[];
    classification_threshold?: number;
    always_recall_accuracy?: number;
    models: Record<string, {
      nll: number; mae: number; accuracy?: number;
      confusion_matrix?: { true_positive: number; false_positive: number; false_negative: number; true_negative: number };
      calibration: { predicted: number; observed: number }[];
    }>;
  } | null;
  simulation: { source: string; rows: { policy: string; budget: number; forgetting_scale: number; retained: number; ci95: number[]; minutes: number }[] } | null;
}
export type View = 'today' | 'map' | 'lab' | 'progress' | 'settings';
