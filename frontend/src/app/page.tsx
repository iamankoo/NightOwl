import HealthStatusPanel from "@/components/HealthStatus";

export default function Home() {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-8 px-6 py-24">
      <div className="flex flex-col items-center gap-2 text-center">
        <h1 className="text-3xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
          NightOwl
        </h1>
        <p className="max-w-md text-zinc-600 dark:text-zinc-400">
          Local AI job automation platform. Phase 2: candidate profile and
          resume library — job discovery and browser automation arrive in
          later phases.
        </p>
      </div>
      <HealthStatusPanel />
    </div>
  );
}
