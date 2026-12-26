"use client";

import { LogOut, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, buttonStyles } from "@/components/ui/button";
import { api, ApiError, type CurrentUser } from "@/services/api";

export function Account({
  user,
  onNavigate,
}: {
  user: CurrentUser;
  onNavigate?: () => void;
}) {
  const router = useRouter();
  const [failed, setFailed] = useState(false);

  async function signOut() {
    try {
      await api.logout();
    } catch (error) {
      // 401: a sessão já tinha terminado, então sair deu certo.
      if (!(error instanceof ApiError && error.status === 401)) {
        setFailed(true);
        return;
      }
    }
    router.replace("/login");
    router.refresh();
  }

  return (
    <div className="border-t border-control/25 pt-3">
      <div className="px-3">
        <p className="truncate text-[15px] font-medium">{user.display_name}</p>
        <p className="truncate text-sm text-muted">{user.organization_name}</p>
      </div>
      <Link
        href="/account"
        onClick={onNavigate}
        className={buttonStyles(
          "ghost",
          "mt-2 w-full justify-start gap-3 px-3",
        )}
      >
        <UserRound aria-hidden="true" className="size-4.5" />
        Minha conta
      </Link>
      <Button
        variant="ghost"
        onClick={signOut}
        className="w-full justify-start gap-3 px-3"
      >
        <LogOut aria-hidden="true" className="size-4.5" />
        Sair
      </Button>
      <p role="alert" className="px-3 text-sm text-danger empty:hidden">
        {failed ? "Sua sessão continua aberta. Tente de novo." : null}
      </p>
    </div>
  );
}
