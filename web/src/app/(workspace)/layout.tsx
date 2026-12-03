import { Suspense } from "react";

import { Sidebar, SidebarFallback } from "@/components/sidebar";

// PQP's workspace: navigation and the person switcher (the demo notice sits at the foot of the
// navigation). Pages a client opens (an invitation to answer SOP questions, under /respond) are outside
// this group and show none of it.
export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <Suspense fallback={<SidebarFallback />}>
        <Sidebar />
      </Suspense>
      <div className="flex min-w-0 flex-1 flex-col">
        <main className="mx-auto flex w-full max-w-[1200px] flex-1 flex-col gap-6 px-4 py-6 sm:px-8 sm:py-10">
          {children}
        </main>
      </div>
    </div>
  );
}
