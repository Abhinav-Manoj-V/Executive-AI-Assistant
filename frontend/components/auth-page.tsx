import { ShieldCheck } from "lucide-react";
import Link from "next/link";

import { GoogleSignIn } from "@/components/google-sign-in";
import { LoginForm, RegisterForm } from "@/components/identity-forms";

export function AuthPage({ register = false }: { register?: boolean }) {
  return (
    <main className="grid min-h-screen px-5 py-5 sm:px-10 lg:grid-cols-2 lg:gap-10">
      <section className="flex flex-col justify-between rounded-2xl bg-[#142c28] p-7 text-white sm:p-10">
        <div className="flex items-center gap-3 text-sm font-semibold">
          <span className="rounded-lg bg-[#246658] p-2"><ShieldCheck size={22} aria-hidden /></span>
          Executive AI Assistant
        </div>
        <p className="mt-8 max-w-sm text-xl font-medium text-[#d3e8e3] sm:text-3xl lg:mt-28">
          {register ? "Create your personal executive workspace." : "Access your executive workspace."}
        </p>
        <Link href="/status" className="mt-8 text-sm text-[#b8ded3] underline decoration-[#588a7d] underline-offset-4">
          System status
        </Link>
      </section>
      <section className="flex items-center justify-center px-1 py-8 sm:px-6">
        <div className="w-full max-w-sm">
          <nav aria-label="Account options" className="mb-6 flex gap-1 rounded-lg border border-border p-1 text-sm">
            <Link href="/login" aria-current={register ? undefined : "page"}
              className="flex-1 rounded-md px-3 py-2 text-center font-medium aria-[current=page]:bg-[#e5f2ee] aria-[current=page]:text-accent">
              Login
            </Link>
            <Link href="/register" aria-current={register ? "page" : undefined}
              className="flex-1 rounded-md px-3 py-2 text-center font-medium aria-[current=page]:bg-[#e5f2ee] aria-[current=page]:text-accent">
              Sign up
            </Link>
          </nav>
          <h1 className="text-3xl font-semibold tracking-tight">
            {register ? "Create an account" : "Sign in"}
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {register ? "Use your personal or work email address." : "Use your Executive AI Assistant account."}
          </p>
          {register ? <RegisterForm /> : <>
            <LoginForm />
            <Link href="/forgot-password" className="mt-3 inline-block text-sm font-medium text-accent underline">Forgot password?</Link>
          </>}
          <GoogleSignIn register={register} />
        </div>
      </section>
    </main>
  );
}
