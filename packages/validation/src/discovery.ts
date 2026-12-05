import { z } from 'zod';

export const smartTripPlanRequestSchema = z.object({
  destination: z.string().trim().min(2, 'Please enter a destination or region').max(120),
  start_date: z.string().optional().nullable(),
  end_date: z.string().optional().nullable(),
  duration_days: z.coerce.number().int().min(1).max(14).default(3),
  travelers_count: z.coerce.number().int().min(1).max(20).default(2),
  budget: z.coerce.number().nonnegative().optional().nullable(),
  currency: z.string().trim().min(3).max(6).default('BDT'),
  interests: z.array(z.string()).default(['culture', 'local food']),
  travel_style: z.string().default('balanced'),
  preferred_activities: z.array(z.string()).default([]),
  accommodation_preference: z.string().default('mid-range'),
  transportation_preference: z.string().default('mixed'),
  save_to_account: z.boolean().default(false),
});

export const budgetEstimateRequestSchema = z.object({
  travelers_count: z.coerce.number().int().min(1).max(50).default(2),
  currency: z.string().trim().min(3).max(6).default('BDT'),
  target_currency: z.string().trim().min(3).max(6).optional().nullable(),
  accommodation_estimate: z.coerce.number().nonnegative().default(0),
  transportation_estimate: z.coerce.number().nonnegative().default(0),
  food_estimate: z.coerce.number().nonnegative().default(0),
  activity_estimate: z.coerce.number().nonnegative().default(0),
  additional_expenses_estimate: z.coerce.number().nonnegative().default(0),
  tour_package_id: z.string().uuid().optional().nullable(),
});

export type SmartTripPlanInput = z.infer<typeof smartTripPlanRequestSchema>;
export type BudgetEstimateInput = z.infer<typeof budgetEstimateRequestSchema>;
