import Link from "next/link";

import { AccountMessagePage } from "@/components/account-message-page";
import { AccountLinkForm } from "@/components/identity-forms";

export default function VerifyEmail() {
  return (
    <AccountMessagePage title="Verify local email">
      <p className="mt-2 text-sm text-muted-foreground">Confirm while signed in to the account that requested this link.</p>
      <AccountLinkForm verify />
      <Link href="/#settings" className="mt-4 block text-sm font-medium text-accent underline">Open personal settings</Link>
    </AccountMessagePage>
  );
}
