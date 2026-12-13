import Link from "next/link";
import { Suspense } from "react";

import { getDictionary } from "@/lib/i18n";

export default function SiteHome({ params }: PageProps<"/site/[tenant]/[lang]">) {
  return (
    <Suspense>
      <Home params={params} />
    </Suspense>
  );
}

async function Home({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const t = getDictionary(lang);
  return (
    <section className="flex flex-col items-center gap-6 text-center">
      <h1 className="max-w-xl text-3xl font-semibold">{t.site.hero}</h1>
      <div className="flex gap-3">
        <span className="rounded-lg bg-zinc-900 px-5 py-2.5 font-medium text-white opacity-60">
          {t.site.bookCta}
        </span>
        <Link href={`/${lang}/login`} className="rounded-lg border px-5 py-2.5 font-medium">
          {t.common.login}
        </Link>
      </div>
    </section>
  );
}
