import { z } from "zod";
import { apiRequest } from "../api";

export const RoleAudienceSchema = z.enum(["staff", "patient", "platform"]);
export const PermissionRiskLevelSchema = z.enum(["critical", "high", "medium", "low"]);

export const RoleCatalogueItemSchema = z.object({
  key: z.string(),
  name: z.string(),
  description: z.string(),
  category: z.string(),
  audience: RoleAudienceSchema,
  assignable: z.boolean(),
  reserved: z.boolean(),
});

export const PermissionIntelligenceItemSchema = z.object({
  key: z.string(),
  description: z.string(),
  category: z.string(),
  risk_level: PermissionRiskLevelSchema,
  protected: z.boolean(),
  intended_action: z.string(),
  api_areas: z.array(z.string()),
  granted: z.boolean(),
  active_in_registry: z.boolean(),
  classified: z.boolean(),
});

export const PermissionIntelligenceSummarySchema = z.object({
  total_registered_permissions: z.number(),
  effective_granted_permissions: z.number(),
  ungranted_permissions: z.number(),
  critical_risk_permission_count: z.number(),
  high_risk_permission_count: z.number(),
  sensitive_permission_count: z.number(),
  unclassified_permission_count: z.number(),
});

export const RolePermissionsDetailSchema = z.object({
  role: RoleCatalogueItemSchema,
  permissions: z.array(PermissionIntelligenceItemSchema),
  summary: PermissionIntelligenceSummarySchema,
  source_of_truth: z.literal("postgresql"),
  scope: z.literal("global_role_template"),
});

export type RoleCatalogueItem = z.infer<typeof RoleCatalogueItemSchema>;
export type PermissionIntelligenceItem = z.infer<typeof PermissionIntelligenceItemSchema>;
export type PermissionIntelligenceSummary = z.infer<typeof PermissionIntelligenceSummarySchema>;
export type RolePermissionsDetail = z.infer<typeof RolePermissionsDetailSchema>;

export const permissionIntelligenceApi = {
  listCatalogue: (includeReserved = false) =>
    apiRequest(
      `/roles/catalogue${includeReserved ? "?include_reserved=true" : ""}`,
      z.array(RoleCatalogueItemSchema),
    ),

  getRolePermissions: (roleKey: string) =>
    apiRequest(
      `/roles/catalogue/${encodeURIComponent(roleKey)}/permissions`,
      RolePermissionsDetailSchema,
    ),
};
