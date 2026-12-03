"use client";

import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { SIDEBAR_PREFERENCE } from "@/lib/sidebar-preference";

export function DesktopSidebar({ initialCollapsed, brand, children, footer }: {
  initialCollapsed: boolean;
  brand: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const panel = useId();
  const PanelIcon = collapsed ? PanelLeftOpen : PanelLeftClose;

  function toggle() {
    const next = !collapsed;
    setCollapsed(next);
    document.cookie = `${SIDEBAR_PREFERENCE}=${next ? "collapsed" : "expanded"}; Max-Age=31536000; Path=/; SameSite=Lax`;
  }

  return (
    <div data-collapsed={collapsed} className="workspace-sidebar group/sidebar sticky top-0 hidden h-dvh shrink-0 flex-col overflow-hidden bg-nav lg:flex">
      <div className="relative min-h-[72px]">
        <div className="workspace-sidebar-brand px-4 py-4 pr-14">{brand}</div>
        <button type="button" aria-expanded={!collapsed} aria-controls={panel}
          aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
          title={collapsed ? "Expand navigation" : "Collapse navigation"}
          onClick={toggle}
          className="workspace-sidebar-toggle absolute right-4 top-4 grid size-9 place-items-center rounded-lg border border-nav-line text-nav-text">
          <PanelIcon aria-hidden="true" className="size-4" />
        </button>
      </div>
      <div id={panel} inert={collapsed} className="workspace-sidebar-content min-h-0 flex-1 overflow-y-auto px-4 pb-5">
        {children}
      </div>
      {footer && <div className="shrink-0 border-t border-nav-line px-3 pb-3 pt-2">{footer}</div>}
    </div>
  );
}
