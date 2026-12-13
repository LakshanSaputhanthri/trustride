import { Suspense } from "react";

import { Loading } from "@/components/admin/ui";
import { DriverApp } from "@/components/driver/driver-app";

export default function DriverLayout({ children }: LayoutProps<"/driver/[lang]">) {
  return (
    <Suspense fallback={<Loading />}>
      <DriverApp>{children}</DriverApp>
    </Suspense>
  );
}
