"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";

import { FullPageLoader } from "@/components/ui";
import { useAuth } from "@/lib/auth";

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!isLoading && !user) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [isLoading, user, router, pathname]);

  if (isLoading) {
    return <FullPageLoader />;
  }

  if (!user) {
    return null;
  }

  return <>{children}</>;
}
