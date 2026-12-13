/** Width and padding for inner website pages (the home page is full-width). */
export function PageContainer({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col items-center px-6 py-8">{children}</div>;
}
