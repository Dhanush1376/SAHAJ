import type { StrKey } from "./i18n";

/**
 * Sample people for presentations: the eligibility check can "play" one of them, answering each question
 * on screen. Answers go through the same engine as a real person's — nothing about the result is scripted.
 * All values are invented; they describe no real person.
 */
export interface DemoPersona { id: string; label: StrKey; icon: string; answers: Record<string, unknown> }

export const DEMO_PERSONAS: DemoPersona[] = [
  {
    id: "senior", label: "demo_senior", icon: "person",
    answers: {
      age: 67, state: "Punjab", district: "Ludhiana", annual_income: 48000, receives_govt_pension: false, gender: "male",
      marital_status: "married", occupation: "other", has_bank_account: true, family_size: 2, category: "general",
      disability: false, is_student: false, land_holding_acres: 0,
    },
  },
  {
    id: "farmer", label: "demo_farmer", icon: "sprout",
    answers: {
      age: 42, state: "Haryana", district: "Karnal", occupation: "farmer", land_holding_acres: 2.5, annual_income: 110000,
      gender: "male", category: "obc", has_bank_account: true, family_size: 5, disability: false, is_student: false,
      receives_govt_pension: false, marital_status: "married",
    },
  },
  {
    id: "student", label: "demo_student", icon: "book",
    answers: {
      age: 16, gender: "female", state: "Haryana", district: "Hisar", is_student: true, education_level: "school",
      category: "sc", annual_income: 180000, occupation: "student", family_size: 4, has_bank_account: true,
      disability: false, marital_status: "unmarried", receives_govt_pension: false, land_holding_acres: 0,
    },
  },
  {
    id: "widow", label: "demo_widow", icon: "heart",
    answers: {
      age: 52, gender: "female", marital_status: "widowed", state: "Punjab", district: "Amritsar", annual_income: 60000,
      occupation: "homemaker", receives_govt_pension: false, has_bank_account: true, family_size: 3, category: "general",
      disability: false, is_student: false, land_holding_acres: 0,
    },
  },
];
