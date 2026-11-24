import { AppShell } from "@/components/app-shell";

import { MetricsView } from "./metrics-view";

export default function MetricsPage() {
  return (
    <AppShell supervisorOnly>
      <MetricsView />
    </AppShell>
  );
}
