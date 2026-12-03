import { cookies } from "next/headers";
import Image from "next/image";

import { DesktopSidebar } from "@/components/desktop-sidebar";
import { MobileMenu } from "@/components/mobile-menu";
import { NavLinks } from "@/components/nav-links";
import { PersonaSwitcher } from "@/components/persona-switcher";
import { getDraftCount, getReviewCount, getTeamCount, settle } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";
import { SIDEBAR_PREFERENCE } from "@/lib/sidebar-preference";
import pqpMark from "@/assets/pqp-mark.png";
import pqpWordmark from "@/assets/pqp-wordmark.png";

const ROLE = {
  qa_analyst: "Consultant",
  qa_manager: "QP reviewer",
  auditor: "Auditor · read-only",
  team_member: "Team member",
};

function Brand() {
  return (
    <div className="flex items-center">
      {/* the mark's blue dots need a white ground on a bright navigation */}
      <span className="inline-flex shrink-0 rounded-lg bg-card p-1">
        <Image src={pqpMark} alt="PQP Group" priority className="h-7 w-auto" />
      </span>
      <div className="workspace-brand-name flex w-max items-center gap-2.5">
        {/* the wordmark drawn in the navigation's text colour, whatever the theme */}
        <span aria-hidden="true" className="h-8 bg-nav-text" style={{
          aspectRatio: `${pqpWordmark.width} / ${pqpWordmark.height}`,
          maskImage: `url(${pqpWordmark.src})`, maskSize: "contain", maskRepeat: "no-repeat",
          WebkitMaskImage: `url(${pqpWordmark.src})`, WebkitMaskSize: "contain", WebkitMaskRepeat: "no-repeat",
        }} />
        <span aria-hidden="true" className="h-7 w-px bg-nav-line" />
        <p className="text-xs font-semibold leading-4 text-nav-text">Knowledge<br />Assistant</p>
      </div>
    </div>
  );
}

export async function Sidebar() {
  const [{ data, error }, cookieStore] = await Promise.all([settle(getCurrentPersona()), cookies()]);
  const collapsed = cookieStore.get(SIDEBAR_PREFERENCE)?.value === "collapsed";
  if (!data) {
    const message = <p className="rounded-lg bg-fail-bg p-3 text-sm text-fail-text">API unreachable: {error}</p>;
    return (
      <aside className="workspace-navigation bg-nav text-nav-text print:hidden lg:sticky lg:top-0 lg:self-start">
        <div className="space-y-3 p-4 lg:hidden"><Brand />{message}</div>
        <DesktopSidebar brand={<Brand />} initialCollapsed={collapsed}>{message}</DesktopSidebar>
      </aside>
    );
  }
  const { current, all } = data;
  const role = ROLE[current.role];
  const [count, teamCount, draftCount] = await Promise.all([
    current.can_sign ? settle(getReviewCount(current.id)) : null,
    current.teams.length ? settle(getTeamCount(current.id)) : null,
    current.can_sign ? settle(getDraftCount(current.id)) : null,
  ]);
  const waiting = count?.data?.waiting ?? 0;

  const account = <PersonaSwitcher key={current.id} current={current} personas={all} />;
  const nav = (
    <NavLinks role={current.role} waiting={waiting} teamWaiting={teamCount?.data?.waiting ?? 0}
      draftsWaiting={draftCount?.data?.waiting ?? 0} />
  );

  return (
    <aside className="workspace-navigation bg-nav text-nav-text print:hidden lg:sticky lg:top-0 lg:self-start">
      <MobileMenu key={current.id} brand={<Brand />} who={`${current.name} · ${role}`}>
        {nav}
        <div className="border-t border-nav-line pt-3">{account}</div>
        <p className="text-xs text-nav-muted">Demo · fictional clients and data</p>
      </MobileMenu>
      <DesktopSidebar brand={<Brand />} initialCollapsed={collapsed} footer={account}>
        <div className="flex min-h-full flex-col gap-5">
          {nav}
          <p className="mt-auto border-t border-nav-line pt-3 text-xs text-nav-muted">Demo · fictional clients and data</p>
        </div>
      </DesktopSidebar>
    </aside>
  );
}

export function SidebarFallback() {
  return <aside className="workspace-navigation h-16 bg-nav print:hidden lg:h-dvh lg:w-[248px] lg:shrink-0" />;
}
