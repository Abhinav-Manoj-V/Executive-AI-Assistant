type Role = "administrator" | "executive";
export type Visibility = "private" | "workspace";
export type Workspace = { id: string; name: string; role: Role; is_owner: boolean };

export function roleLabel(role: Role) {
  return role === "administrator" ? "Administrator" : "Executive";
}
