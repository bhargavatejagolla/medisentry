import type { LucideIcon } from "lucide-react";
import {
  Activity,
  BarChart3,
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
}

export const WORKSPACE_NAV: NavItem[] = [
  {
    id: "overview",
    label: "Overview",
    href: "/",
    icon: LayoutDashboard,
    available: true,
  },
  {
    id: "patients",
    label: "Patients",
    href: "/patients",
    icon: Users,
    available: true,
  },
  {
    id: "medications",
    label: "Medications",
    href: "/medications",
    icon: Pill,
    available: false,
    badge: "Soon",
  },
  {
    id: "safety",
    label: "Safety Intelligence",
    href: "/safety",
    icon: ShieldAlert,
    available: false,
    badge: "Soon",
  },
  {
    id: "reviews",
    label: "Reviews",
    href: "/reviews",
    icon: CheckSquare,
    available: false,
    badge: "Soon",
  },
  {
    id: "monitoring",
    label: "Monitoring",
    href: "/monitoring",
    icon: Activity,
    available: false,
    badge: "Soon",
  },
  {
    id: "analytics",
    label: "Analytics",
    href: "/analytics",
    icon: BarChart3,
    available: false,
    badge: "Soon",
  },
  {
    id: "settings",
    label: "Administration",
    href: "/settings",
    icon: Settings,
    available: false,
    badge: "Soon",
  },
  {
    id: "components",
    label: "UI Showcase",
    href: "/components",
    icon: Layers,
    available: true,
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
      title: "Clinical Overview",
      breadcrumbs: [{ label: "MediSentry", href: "/" }, { label: "Overview" }],
    };
  }
  if (pathname === "/patients") {
    return {
      title: "Patients",
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Patients" },
      ],
    };
  }
  if (pathname.startsWith("/patients/")) {
    const id = pathname.split("/")[2] ?? "";
    return {
      title: `Patient ${id.slice(0, 8)}`,
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Patients", href: "/patients" },
        { label: id.slice(0, 8) || "Detail" },
      ],
    };
  }
  if (pathname.startsWith("/assessments/")) {
    const id = pathname.split("/")[2] ?? "";
    return {
      title: `Assessment ${id.slice(0, 8)}`,
      breadcrumbs: [
        { label: "MediSentry", href: "/" },
        { label: "Patients", href: "/patients" },
        { label: `Assessment ${id.slice(0, 8)}` },
      ],
    };
  }
  if (pathname === "/components") {
    return {
      title: "UI Component Showcase",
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
    return (
      pathname === "/patients" ||
      pathname.startsWith("/patients/") ||
      pathname.startsWith("/assessments/")
    );
  }
  return pathname === item.href || pathname.startsWith(`${item.href}/`);
}
