import { z } from "zod";
import { apiRequest } from "./api";

export const OrganizationSummarySchema = z.object({
  id: z.string(),
  name: z.string(),
  slug: z.string(),
  status: z.string(),
  effective_roles: z.array(z.string()),
});

export const OrganizationMembershipsSummarySchema = z.object({
  active: z.number(),
  suspended: z.number(),
  total: z.number(),
});

export const OrganizationAccessRequestsSummarySchema = z.object({
  pending: z.number(),
  approved: z.number(),
  rejected: z.number(),
});

export const OrganizationOperationsSummarySchema = z.object({
  active_escalations: z.number().nullable(),
  open_safety_findings: z.number().nullable(),
  high_severity_findings: z.number().nullable(),
  moderate_severity_findings: z.number().nullable(),
  unassigned_escalations: z.number().nullable(),
  pending_reconciliations: z.number().nullable(),
  recent_audit_events_24h: z.number().nullable(),
});

export const OrganizationActivityItemSchema = z.object({
  id: z.string(),
  actor_id: z.string().nullable(),
  actor_name: z.string().nullable(),
  action: z.string(),
  target_type: z.string(),
  target_id: z.string().nullable(),
  outcome: z.string(),
  occurred_at: z.string().nullable(),
});

export const OrganizationOverviewSchema = z.object({
  organization: OrganizationSummarySchema,
  memberships: OrganizationMembershipsSummarySchema,
  access_requests: OrganizationAccessRequestsSummarySchema,
  operations: OrganizationOperationsSummarySchema,
  recent_activity: z.array(OrganizationActivityItemSchema).nullable(),
  reporting_window_hours: z.number(),
  generated_at: z.string(),
});

export type OrganizationOverview = z.infer<typeof OrganizationOverviewSchema>;
export type OrganizationActivityItem = z.infer<typeof OrganizationActivityItemSchema>;

export const organizationApi = {
  getOverview: () => apiRequest("/organization/overview", OrganizationOverviewSchema),
};
