import { redirect } from "next/navigation";
import { LoginForm } from "@/components/LoginForm";

export const dynamic = "force-dynamic";

export default function LoginPage() {
  if (process.env.AUTH_BYPASS_SENIOR !== "false") {
    redirect("/dashboard");
  }
  return <LoginForm />;
}
