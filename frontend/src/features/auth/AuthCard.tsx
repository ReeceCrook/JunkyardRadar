import type { ReactNode } from 'react';
import { PageHeading } from '@/components/PageHeading';

export function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen items-start justify-center bg-stone-100 px-4 pt-24">
      <div className="w-full max-w-sm rounded-lg bg-white p-6 shadow">
        <p className="text-sm font-bold tracking-tight text-amber-700">Junkyard Radar</p>
        <PageHeading className="mt-1 mb-6">{title}</PageHeading>
        {children}
      </div>
    </div>
  );
}
