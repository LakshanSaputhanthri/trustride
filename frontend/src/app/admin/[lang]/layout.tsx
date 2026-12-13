import { Suspense } from "react";

import { AdminApp } from "@/components/admin/shell";
import { Loading } from "@/components/admin/ui";

export default function AdminLayout({ children }: LayoutProps<"/admin/[lang]">) {
  return (
    <Suspense fallback={<Loading />}>
      <AdminApp>{children}</AdminApp>
    </Suspense>
  );
}
