import { Navigate, Route, Routes } from 'react-router-dom'

import { AppShell } from '@/components/layout/AppShell'
import { BenchmarkPage } from '@/pages/BenchmarkPage'
import { ComparePage } from '@/pages/ComparePage'
import { HealthPage } from '@/pages/HealthPage'
import { MetricsPage } from '@/pages/MetricsPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { OptimizerPage } from '@/pages/OptimizerPage'
import { PlaygroundPage } from '@/pages/PlaygroundPage'
import { TracesPage } from '@/pages/TracesPage'

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/infer" replace />} />
        <Route path="infer" element={<PlaygroundPage />} />
        <Route path="compare" element={<ComparePage />} />
        <Route path="metrics" element={<MetricsPage />} />
        <Route path="health" element={<HealthPage />} />
        <Route path="traces" element={<TracesPage />} />
        <Route path="traces/:traceId" element={<TracesPage />} />
        <Route path="benchmark" element={<BenchmarkPage />} />
        <Route path="bechmark" element={<Navigate to="/benchmark" replace />} />
        <Route path="optimizer" element={<OptimizerPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
