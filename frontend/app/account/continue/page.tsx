import { redirect } from "next/navigation";

import { getDashboard } from "@/lib/dashboard";

export default async function ContinueToAccount() {
  const { user } = await getDashboard();
  redirect(user.setup_pending ? "/setup" : "/");
}
