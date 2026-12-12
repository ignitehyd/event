export interface StaffNavigationItem {
  href: string;
  label: string;
  roles: string[];
}

const staffNavigation: StaffNavigationItem[] = [
  { href: "/admin", label: "Operations portal", roles: ["SUPER_ADMIN", "ADMIN", "EVENT_MANAGER"] },
  { href: "/offline/sales", label: "Offline sales", roles: ["SUPER_ADMIN", "ADMIN", "OFFLINE_COLLECTOR"] },
  { href: "/scanner/gate", label: "Gate entry", roles: ["SUPER_ADMIN", "ADMIN", "EVENT_MANAGER", "GATE_STAFF"] },
  { href: "/scanner/food", label: "Food redemption", roles: ["SUPER_ADMIN", "ADMIN", "EVENT_MANAGER", "FOOD_STAFF"] },
];

export function getStaffLandingPath(roles: string[]): string {
  if (roles.some((role) => ["SUPER_ADMIN", "ADMIN", "EVENT_MANAGER"].includes(role))) return "/admin";
  if (roles.includes("GATE_STAFF")) return "/scanner/gate";
  if (roles.includes("FOOD_STAFF")) return "/scanner/food";
  if (roles.includes("OFFLINE_COLLECTOR")) return "/offline/sales";
  return "/auth/login";
}

export function getStaffNavigation(roles: string[]): Omit<StaffNavigationItem, "roles">[] {
  return staffNavigation
    .filter((item) => roles.some((role) => item.roles.includes(role)))
    .map(({ href, label }) => ({ href, label }));
}
