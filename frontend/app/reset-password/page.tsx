import Link from "next/link";

import { AccountMessagePage } from "@/components/account-message-page";
import { AccountLinkForm } from "@/components/identity-forms";

export default function ResetPassword() {
  return (
    <AccountMessagePage title="Reset password">
      <AccountLinkForm />
      <Link href="/forgot-password" className="mt-4 block text-sm font-medium text-accent underline">Request a new link</Link>
    </AccountMessagePage>
  );
}
