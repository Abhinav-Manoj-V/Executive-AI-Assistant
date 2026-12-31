import { AccountMessagePage } from "@/components/account-message-page";
import { ForgotPasswordForm } from "@/components/identity-forms";

export default function ForgotPassword() {
  return (
    <AccountMessagePage title="Forgot password">
      <p className="mt-2 text-sm text-muted-foreground">Request a reset link for your verified local test inbox.</p>
      <ForgotPasswordForm />
    </AccountMessagePage>
  );
}
