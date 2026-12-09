export const demoRoles = [
  "student", "admin", "owner", "pilot", "parent", "teacher", "super_admin", "principal",
  "coordinator", "accountant", "canteen_vendor", "gate_operator", "nurse", "receptionist",
] as const;

export type DemoRole = typeof demoRoles[number];
export type StaffDemoRole = Exclude<DemoRole, "student" | "parent" | "pilot">;
