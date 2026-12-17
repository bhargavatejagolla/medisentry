import type { LucideIcon } from "lucide-react";
import {
  Activity,
  BarChart3,
  Brain,
  CheckSquare,
  LayoutDashboard,
  Layers,
  Pill,
  Settings,
  ShieldAlert,
  Users,
} from "lucide-react";

export interface NavItem {
  id: string;
  label: string;
  href: string;
  icon: LucideIcon;
  available: boolean;
  badge?: string;
  requiredAnyPermissions?: string[];
}

export interface NavSection {
  id: string;
  label: string;
  items: NavItem[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    id: "workspace",
    label: "Workspace",
    items: [
      {
        id: "overview",
        label: "Overview",
        href: "/",
        icon: LayoutDashboard,
        available: true,
        requiredAnyPermissions: ["dashboard.read"],
      },
      {
        id: "portal",
        label: "Patient Portal",
        href: "/portal",
        icon: Users,
        available: true,
        requiredAnyPermissions: ["patient.own.read"],
      },
      {
        id: "pharmacy",
        label: "Pharmacist Workspace",
        href: "/pharmacy",
        icon: Pill,
        available: true,
        requiredAnyPermissions: [
          "prescription.review",
          "prescription.verify",
          "prescription.reconcile",
          "alert.review",
        ],
      },
      {
        id: "clinical",
        label: "Clinician Workspace",
        href: "/clinical",
        icon: ShieldAlert,
        available: true,
        requiredAnyPermissions: ["assessment.run"],
      },
      {
        id: "patients",
        label: "Patients",
        href: "/patients",
        icon: Users,
        available: true,
        requiredAnyPermissions: ["patient.read"],
      },
      {
        id: "medications",
        label: "Medications",
        href: "/medications",
        icon: Pill,
        available: true,
        requiredAnyPermissions: ["patient.read"],
      },
      {
        id: "safety",
        label: "Safety Intelligence",
        href: "/safety",
        icon: ShieldAlert,
        available: true,
        requiredAnyPermissions: ["assessment.preview", "patient.read"],
      },
      {
        id: "reviews",
        label: "Review Queue",
        href: "/workqueue",
        icon: CheckSquare,
        available: true,
        requiredAnyPermissions: ["alert.read"],
      },
      {
        id: "monitoring",
        label: "Monitoring",
        href: "/monitoring",
        icon: Activity,
        available: true,
        requiredAnyPermissions: ["patient.read", "audit.read"],
      },
      {
        id: "intelligence",
        label: "Intelligence & Governance",
        href: "/intelligence",
        icon: Brain,
        available: true,
        requiredAnyPermissions: ["patient.read", "audit.read"],
      },
      {
        id: "analytics",
        label: "Analytics",
        href: "/analytics",
        icon: BarChart3,
        available: false,
        badge: "Planned",
      },
    ],
  },
  {
    id: "administration",
    label: "Administration",
    items: [
      {
        id: "settings",
        label: "Administration",
        href: "/settings",
        icon: Settings,
        available: true,
        requiredAnyPermissions: ["membership.read"],
      },
      {
        id: "components",
        label: "UI Showcase",
        href: "/components",
        icon: Layers,
        available: true,
      },
    ],
  },
];

export interface Breadcrumb {
  label: string;
  href?: string;
}

export function getRouteMeta(pathname: string): {
  title: string;
  breadcrumbs: Breadcrumb[];
} {
  if (pathname === "/") {
    return {
      title: "Overview",
      breadcrumbs: [{ label: "MediSentry", href: "/" }, { label: "Overview" }],
    };
  }
  if (pathname === "/clinical") {
    return {
      title: "Clinician Workspace",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Clinician Workspace" },
      ],
    };
  }
  if (pathname === "/settings") {
    return {
      title: "Organization Administration",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Administration" },
      ],
    };
  }
  if (pathname === "/medications") {
    return {
      title: "Medication Intelligence",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Medication Intelligence" },
      ],
    };
  }
  if (pathname === "/patients") {
    return {
      title: "Patients",
      breadcrumbs: [{ label: "MediSentry", href: "/" }, { label: "Patients" }],
    };
  }
  if (pathname.startsWith("/patients/")) {
    return {
      title: "Patient Record",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Patients", href: "/patients" },
        { label: "Record" },
      ],
    };
  }
  if (pathname.startsWith("/assessments/")) {
    return {
      title: "Safety Assessment",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Patients", href: "/patients" },
        { label: "Assessment" },
        { label: "Record" },
      ],
    };
  }
  if (pathname.startsWith("/monitoring")) {
    return {
      title: "Continuous Monitoring",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Monitoring" },
      ],
    };
  }
  if (pathname.startsWith("/workqueue")) {
    return {
      title: "Clinical Review Queue",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Review Queue" },
      ],
    };
  }
  if (pathname.startsWith("/alerts/")) {
    return {
      title: "Alert Investigation",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Alert Investigation" },
      ],
    };
  }
  if (pathname === "/components") {
    return {
      title: "UI Showcase",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "UI Showcase" },
      ],
    };
  }
  return {
    title: "MediSentry",
    breadcrumbs: [{ label: "MediSentry", href: "/" }],
  };
}

export function isNavActive(pathname: string, item: NavItem): boolean {
  if (!item.available) return false;
  if (item.href === "/") return pathname === "/";
  if (item.href === "/patients") {
    // Active on /patients and nested /patients/[id], but NOT contextual /assessments/[id]
    return pathname === "/patients" || pathname.startsWith("/patients/");
  }
  return pathname === item.href || pathname.startsWith(`${item.href}/`);
}
